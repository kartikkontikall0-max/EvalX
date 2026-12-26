import os
import json
import hashlib
from typing import Dict, Any, List, Optional, Callable

from config import Config
from database import get_connection
from ocr import extract_document, segment_student_answers
from ocr.engine import OCRLine, OCRPageResult
from ocr.verifier import extract_domain_terms_from_texts, recheck_page_flags_with_exam_terms
from diagrams import detect_and_extract_diagrams, evaluate_diagram
from grading import evaluate_answer_semantically, compute_combined_score

EVALUATION_VERSION = "hybrid_v2.0"
APPROVED_STATUSES = ("Teacher Reviewed", "Teacher Approved")


def resolve_teacher_profile_id(cursor, user_id: int) -> Optional[int]:
    """Resolve users.id (from JWT) to teachers.id safely."""
    cursor.execute(
        "SELECT id FROM teachers WHERE user_id = %s LIMIT 1",
        (user_id,),
    )
    row = cursor.fetchone()
    if row:
        return int(row["id"])

    cursor.execute("SELECT email FROM users WHERE id = %s LIMIT 1", (user_id,))
    u = cursor.fetchone()
    if not u:
        return None
    cursor.execute("SELECT id FROM teachers WHERE email = %s LIMIT 1", (u["email"],))
    t = cursor.fetchone()
    if t:
        try:
            cursor.execute("UPDATE teachers SET user_id = %s WHERE id = %s AND user_id IS NULL", (user_id, t["id"]))
        except Exception:
            pass
        return int(t["id"])
    return None


def resolve_physical_path(stored_path: str) -> str:
    if not stored_path:
        return ""
    if os.path.isabs(stored_path):
        return os.path.normpath(stored_path)
    return os.path.normpath(os.path.join(Config.BASE_DIR, stored_path))


def to_relative_upload_path(abs_path: str) -> str:
    return os.path.relpath(abs_path, Config.BASE_DIR).replace("\\", "/")


def log_mark_audit(
    cursor,
    student_answer_id: int,
    user_id: Optional[int],
    role: str,
    action: str,
    old_row: Dict[str, Any],
    new_ai: Optional[float],
    new_teacher: Optional[float],
    new_final: Optional[float],
    new_status: str,
    comment: str = "",
):
    cursor.execute(
        """
        INSERT INTO mark_audit_logs
        (
            student_answer_id, changed_by_user_id, changed_by_role, action,
            old_ai_marks, new_ai_marks, old_teacher_marks, new_teacher_marks,
            old_final_marks, new_final_marks, old_status, new_status, comment
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            student_answer_id,
            user_id,
            role,
            action,
            old_row.get("ai_marks"),
            new_ai,
            old_row.get("teacher_marks"),
            new_teacher,
            old_row.get("final_marks"),
            new_final,
            old_row.get("status"),
            new_status,
            (comment or "")[:1000],
        ),
    )


def _load_valid_cached_pages_for_sheet(cursor, answer_sheet_id: int) -> tuple[Dict[str, OCRPageResult], int, int]:
    """Rehydrate previously completed, non-incomplete pages keyed by `region_sha256`."""
    cursor.execute(
        """
        SELECT page_number, ocr_text, ocr_confidence, ocr_method, blocks_json,
               rotation_applied, width, height
        FROM answer_sheet_pages
        WHERE answer_sheet_id = %s
        ORDER BY page_number ASC
        """,
        (answer_sheet_id,),
    )
    rows = cursor.fetchall()
    cache: Dict[str, OCRPageResult] = {}
    valid_count = 0
    incomplete_count = 0
    for row in rows:
        raw_blk = row.get("blocks_json")
        if not raw_blk:
            continue
        try:
            blk = json.loads(raw_blk)
        except Exception:
            continue
        if not isinstance(blk, dict):
            continue
        if blk.get("incomplete_ocr") or blk.get("fallback_used"):
            incomplete_count += 1
            continue
        ev = blk.get("reader_evidence") or {}
        sha = ev.get("region_sha256")
        if not sha or not (row.get("ocr_text") or "").strip():
            continue
        lines = [
            OCRLine(
                text=ln.get("text") or "",
                confidence=float(ln.get("confidence") or 0.0),
                bbox=ln.get("bbox") or [0, 0, 0, 0],
                uncertain=bool(ln.get("uncertain")),
                source=ln.get("source") or (row.get("ocr_method") or "cached"),
            )
            for ln in (blk.get("lines") or [])
        ]
        cache[sha] = OCRPageResult(
            page_number=int(row["page_number"]),
            text=row.get("ocr_text") or "",
            confidence=float(row.get("ocr_confidence") or 0.0),
            method=row.get("ocr_method") or "cached",
            width=int(row.get("width") or 0),
            height=int(row.get("height") or 0),
            rotation_applied=float(row.get("rotation_applied") or 0.0),
            lines=lines,
            source_page_number=int(blk.get("source_page_number") or row["page_number"]),
            region_label=blk.get("region_label") or "full",
            was_split=bool(blk.get("was_split")),
            incomplete_ocr=False,
            fallback_used=False,
            reader_evidence=ev,
        )
        valid_count += 1
    return cache, valid_count, incomplete_count


def run_sheet_ocr_and_diagrams(
    answer_sheet_id: int,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    force_rerun: bool = False,
) -> Dict[str, Any]:
    """
    Execute progressive OCR + diagram extraction for an uploaded student answer sheet:
    - Fast-first PP-OCRv6 -> selective Qwen3-VL-2B -> selective line-crop PP-OCRv5
    - Reuses valid cached page results when resuming or avoiding redundant inference
    - Persists each completed page progressively in `answer_sheet_pages` and frees image RAM
    - Distinguishes page-specific OCR review (`Partial OCR Review`) from full-sheet failure
    """
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, student_id, exam_id, subject_id, file_name, file_path, ocr_status, status, file_hash, ocr_text, ocr_confidence, ocr_method, page_count
            FROM student_answer_sheets
            WHERE id = %s
            """,
            (answer_sheet_id,),
        )
        sheet = cursor.fetchone()
        if not sheet:
            raise ValueError("Student answer sheet not found")

        if not sheet.get("subject_id"):
            raise ValueError("Subject is not assigned to this answer sheet")

        physical_path = resolve_physical_path(sheet["file_path"])
        if not physical_path or not os.path.exists(physical_path):
            raise FileNotFoundError(f"Answer sheet file not found: {physical_path}")

        cached_by_hash, valid_cached_cnt, prev_incomplete_cnt = (
            _load_valid_cached_pages_for_sheet(cursor, answer_sheet_id)
            if not force_rerun
            else ({}, 0, 0)
        )

        # Avoid repeating full inference if a valid completed result already exists & rerun wasn't forced
        if (
            not force_rerun
            and sheet.get("ocr_status") == "Completed"
            and sheet.get("status") not in ("Partial OCR Review", "OCR Review Required", "OCR Failed")
            and prev_incomplete_cnt == 0
            and valid_cached_cnt > 0
            and (sheet.get("ocr_text") or "").strip()
        ):
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM student_answers WHERE answer_sheet_id = %s",
                (answer_sheet_id,),
            )
            ans_cnt = int((cursor.fetchone() or {}).get("cnt") or 0)
            if ans_cnt > 0:
                if progress_cb:
                    progress_cb(72, "Reused existing completed OCR results without repeating inference")
                return {
                    "success": True,
                    "reused_existing": True,
                    "message": "Reused existing valid OCR results",
                    "answer_sheet_id": answer_sheet_id,
                    "student_id": sheet["student_id"],
                    "exam_id": sheet["exam_id"],
                    "subject_id": sheet["subject_id"],
                    "ocr_status": "Completed",
                    "ocr_confidence": float(sheet.get("ocr_confidence") or 0.0),
                    "ocr_methods": [m for m in (sheet.get("ocr_method") or "").split(",") if m],
                    "page_count": int(sheet.get("page_count") or valid_cached_cnt),
                    "diagrams_detected": 0,
                    "flagged_regions_count": 0,
                    "answers_created": 0,
                    "answers_updated": 0,
                    "has_incomplete_ocr": False,
                    "incomplete_pages": [],
                    "ocr_text": sheet["ocr_text"],
                }

        cursor.execute(
            "UPDATE student_answer_sheets SET ocr_status = 'Processing', processing_error = NULL WHERE id = %s",
            (answer_sheet_id,),
        )
        conn.commit()

        # Fetch questions upfront so we can supply dynamic exam terminology + map diagrams progressively
        cursor.execute(
            """
            SELECT id, subject_id, section, question_number, question_text,
                   model_answer, max_marks, marking_criteria_json,
                   diagram_expected, diagram_marks, academic_level
            FROM questions
            WHERE exam_id = %s AND subject_id = %s
            ORDER BY
                CASE UPPER(section) WHEN 'A' THEN 1 WHEN 'B' THEN 2 WHEN 'C' THEN 3 WHEN 'D' THEN 4 ELSE 99 END,
                question_number
            """,
            (sheet["exam_id"], sheet["subject_id"]),
        )
        questions = cursor.fetchall()
        exam_texts = []
        for q in questions:
            if q.get("question_text"):
                exam_texts.append(q["question_text"])
            if q.get("model_answer"):
                exam_texts.append(q["model_answer"])
        extra_terms = extract_domain_terms_from_texts(exam_texts) if exam_texts else []

        q_by_num = {int(q["question_number"]): q for q in questions}
        default_qnum = int(questions[0]["question_number"]) if len(questions) == 1 else None

        page_dir = os.path.join(Config.PAGE_IMAGES_FOLDER, f"sheet_{answer_sheet_id}")
        diagram_dir = os.path.join(Config.DIAGRAMS_FOLDER, f"sheet_{answer_sheet_id}")
        from layout import detect_image_tables, link_diagrams_to_questions

        # Clear old diagram rows cleanly; pages will commit progressively as each completes
        cursor.execute("DELETE FROM answer_diagrams WHERE answer_sheet_id = %s", (answer_sheet_id,))
        conn.commit()

        diagrams_by_page = {}
        lines_by_page = {}
        page_heights = {}
        persisted_page_nums = set()

        def _on_page_done(page_obj: OCRPageResult, cur_idx: int, total_est: int):
            p_num = page_obj.page_number
            p_img_path = os.path.join(page_dir, f"page_{p_num}.png")
            p_orig_path = os.path.join(page_dir, f"page_{p_num}_original.png")
            rel_p_proc = to_relative_upload_path(p_img_path) if os.path.exists(p_img_path) else ""
            rel_p_orig = to_relative_upload_path(p_orig_path) if os.path.exists(p_orig_path) else rel_p_proc

            known_tables = list(getattr(page_obj, "tables", None) or [])
            if not known_tables and page_obj.preprocessed_image is not None and page_obj.method not in ("pdf_embedded", "blank_skip"):
                known_tables = detect_image_tables(page_obj.preprocessed_image, page_number=p_num)

            lines_payload = [
                {
                    "text": ln.text,
                    "confidence": ln.confidence,
                    "bbox": ln.bbox,
                    "uncertain": ln.uncertain,
                    "source": ln.source,
                }
                for ln in page_obj.lines
            ]
            blocks_payload = {
                "lines": lines_payload,
                "reader_evidence": getattr(page_obj, "reader_evidence", {}) or {},
                "source_page_number": getattr(page_obj, "source_page_number", p_num),
                "region_label": getattr(page_obj, "region_label", "full"),
                "was_split": bool(getattr(page_obj, "was_split", False)),
                "incomplete_ocr": bool(getattr(page_obj, "incomplete_ocr", False)),
                "fallback_used": bool(getattr(page_obj, "fallback_used", False)),
                "abort_reason": getattr(page_obj, "abort_reason", None),
            }
            cursor.execute(
                "DELETE FROM answer_sheet_pages WHERE answer_sheet_id = %s AND page_number = %s",
                (answer_sheet_id, p_num),
            )
            cursor.execute(
                """
                INSERT INTO answer_sheet_pages
                (answer_sheet_id, page_number, image_path, preprocessed_image_path,
                 ocr_text, ocr_confidence, ocr_method, blocks_json, rotation_applied, width, height)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    answer_sheet_id,
                    p_num,
                    rel_p_orig,
                    rel_p_proc,
                    page_obj.text,
                    page_obj.confidence,
                    page_obj.method,
                    json.dumps(blocks_payload),
                    page_obj.rotation_applied,
                    page_obj.width,
                    page_obj.height,
                ),
            )

            lines_by_page[p_num] = page_obj.lines
            page_heights[p_num] = page_obj.height
            persisted_page_nums.add(p_num)

            if page_obj.preprocessed_image is not None and page_obj.method != "blank_skip":
                diags = detect_and_extract_diagrams(
                    page_obj.preprocessed_image,
                    page_number=p_num,
                    ocr_lines=page_obj.lines,
                    output_dir=diagram_dir,
                    sheet_id=answer_sheet_id,
                    default_question_number=default_qnum,
                    known_tables=known_tables,
                )
                diagrams_by_page[p_num] = diags

            conn.commit()
            if progress_cb:
                pct = 15 + int((cur_idx / max(total_est, 1)) * 52)
                progress_cb(pct, f"Saved page {p_num} ({cur_idx}/{max(total_est, 1)})")

        if progress_cb:
            progress_cb(12, "Running fast-first OCR and layout preparation")

        ocr_result = extract_document(
            physical_path,
            page_output_dir=page_dir,
            extra_terms=extra_terms,
            enable_hybrid_handwriting=Config.ENABLE_HYBRID_HANDWRITING_OCR,
            progress_cb=progress_cb,
            cached_pages_by_hash=cached_by_hash,
            on_page_completed=_on_page_done,
        )

        # Remove any stale trailing pages from a prior larger version of this sheet
        if persisted_page_nums:
            max_p = max(persisted_page_nums)
            cursor.execute(
                "DELETE FROM answer_sheet_pages WHERE answer_sheet_id = %s AND page_number > %s",
                (answer_sheet_id, max_p),
            )

        full_text = ocr_result["full_text"]
        if not full_text.strip():
            cursor.execute(
                """
                UPDATE student_answer_sheets
                SET ocr_status = 'Failed', status = 'OCR Failed',
                    processing_error = 'OCR could not extract readable text'
                WHERE id = %s
                """,
                (answer_sheet_id,),
            )
            conn.commit()
            return {
                "success": False,
                "message": "OCR could not extract any text",
                "answer_sheet_id": answer_sheet_id,
            }

        if progress_cb:
            progress_cb(68, "Verifying exam terms and linking diagrams")

        # Dynamically verify OCR flags against THIS exam's own question & model-answer vocabulary
        try:
            if exam_texts:
                ocr_result["flagged_regions"] = recheck_page_flags_with_exam_terms(
                    ocr_result["pages"], exam_texts
                )
        except Exception:
            pass

        # Cross-page multi-signal diagram-to-question linking (linked | ambiguous | unlinked)
        all_diagrams = []
        link_summary = link_diagrams_to_questions(
            diagrams_by_page=diagrams_by_page,
            lines_by_page=lines_by_page,
            questions=questions,
            page_heights=page_heights,
        )
        for d in link_summary["diagrams"]:
            q_match = q_by_num.get(d.question_number) if (d.association_status == "linked" and d.question_number is not None) else None
            rel_d_path = to_relative_upload_path(d.image_path)
            all_diagrams.append((d, q_match, rel_d_path))

        # Distinguish partial page-level review from full-sheet failure
        incomplete_list = ocr_result.get("incomplete_pages") or []
        incomplete_count = len(incomplete_list)
        total_pages_out = max(int(ocr_result.get("page_count") or 0), 1)
        if incomplete_count == 0:
            sheet_status_val = "OCR Completed"
            sheet_warning = None
        elif incomplete_count < total_pages_out:
            sheet_status_val = "Partial OCR Review"
            detail = "; ".join(
                f"Page {p['page_number']} ({p.get('region') or 'full'}): {p.get('reason') or 'incomplete'}"
                for p in incomplete_list[:4]
            )
            sheet_warning = f"Partial OCR review needed ({incomplete_count}/{total_pages_out} pages): {detail}"
        else:
            sheet_status_val = "OCR Review Required"
            detail = "; ".join(
                f"Page {p['page_number']} ({p.get('region') or 'full'}): {p.get('reason') or 'incomplete'}"
                for p in incomplete_list[:4]
            )
            sheet_warning = f"OCR verification required: {detail}"

        cursor.execute(
            """
            UPDATE student_answer_sheets
            SET ocr_text = %s,
                ocr_status = 'Completed',
                status = %s,
                ocr_confidence = %s,
                ocr_method = %s,
                page_count = %s,
                processing_error = %s
            WHERE id = %s
            """,
            (
                full_text,
                sheet_status_val,
                ocr_result["average_confidence"],
                ",".join(ocr_result["methods"])[:64],
                ocr_result["page_count"],
                sheet_warning[:1000] if sheet_warning else None,
                answer_sheet_id,
            ),
        )

        if progress_cb:
            progress_cb(72, "Mapping extracted answers and diagrams to questions")

        # Cross-document contamination check: detect if the student answer sheet
        # is identical to the uploaded model answer or question paper file!
        cross_doc_warning = None
        cursor.execute(
            """
            SELECT file_path, model_answer_file_path
            FROM question_papers
            WHERE exam_id = %s AND subject_id = %s
            ORDER BY id DESC LIMIT 1
            """,
            (sheet["exam_id"], sheet["subject_id"]),
        )
        qp_row = cursor.fetchone()
        if qp_row:
            def _sha256_file(path):
                h_obj = hashlib.sha256()
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        h_obj.update(chunk)
                return h_obj.hexdigest()

            stu_sha = _sha256_file(physical_path)
            for label, ref_rel in (("model answer", qp_row.get("model_answer_file_path")), ("question paper", qp_row.get("file_path"))):
                ref_abs = resolve_physical_path(ref_rel or "")
                if ref_abs and os.path.exists(ref_abs) and _sha256_file(ref_abs) == stu_sha:
                    cross_doc_warning = (
                        f"Cross-document contamination warning: uploaded student answer sheet is "
                        f"byte-identical to the {label} document."
                    )
                    break

        mapped_answers = segment_student_answers(ocr_result["pages"], questions)
        answers_created = 0
        answers_updated = 0
        q_to_sa_id: Dict[int, int] = {}

        for item in mapped_answers:
            q = item["question"]
            q_id = q["id"]
            ans_txt = item["answer_text"]
            item_flags = list(item["flagged_regions"])
            if cross_doc_warning:
                item_flags.append(
                    {
                        "page": item["page_number"],
                        "text": ans_txt[:120],
                        "confidence": 0.0,
                        "reason": cross_doc_warning,
                        "kind": "cross_document_contamination",
                    }
                )
            has_incomplete_ans = bool(
                item.get("ocr_incomplete")
                or any(f.get("kind") in ("ocr_loop_fallback", "ocr_incomplete_or_looped") for f in item_flags)
            )
            init_ans_status = "OCR Review Required" if has_incomplete_ans else "Pending"
            init_needs_review = 1 if (has_incomplete_ans or float(item.get("ocr_confidence") or 0) < 65.0) else 0
            flags_json = json.dumps(item_flags)

            cursor.execute(
                """
                SELECT id, status, ai_marks, teacher_marks, final_marks
                FROM student_answers
                WHERE student_id = %s AND question_id = %s
                LIMIT 1
                """,
                (sheet["student_id"], q_id),
            )
            existing = cursor.fetchone()
            if existing:
                sa_id = existing["id"]
                q_to_sa_id[q_id] = sa_id
                # Never overwrite teacher-approved marks!
                if existing["status"] in APPROVED_STATUSES:
                    cursor.execute(
                        """
                        UPDATE student_answers
                        SET answer_sheet_id = %s, page_number = %s,
                            ocr_confidence = %s, ocr_flagged_regions_json = %s
                        WHERE id = %s
                        """,
                        (answer_sheet_id, item["page_number"], item["ocr_confidence"], flags_json, sa_id),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE student_answers
                        SET answer_sheet_id = %s,
                            answer_text = %s,
                            ocr_corrected_text = NULL,
                            ocr_confidence = %s,
                            ocr_flagged_regions_json = %s,
                            page_number = %s,
                            ai_marks = NULL,
                            diagram_marks = NULL,
                            final_marks = NULL,
                            feedback = NULL,
                            needs_review = %s,
                            status = %s
                        WHERE id = %s
                        """,
                        (
                            answer_sheet_id,
                            ans_txt,
                            item["ocr_confidence"],
                            flags_json,
                            item["page_number"],
                            init_needs_review,
                            init_ans_status,
                            sa_id,
                        ),
                    )
                answers_updated += 1
            else:
                cursor.execute(
                    """
                    INSERT INTO student_answers
                    (student_id, question_id, answer_sheet_id, answer_text,
                     ocr_confidence, ocr_flagged_regions_json, page_number, needs_review, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        sheet["student_id"],
                        q_id,
                        answer_sheet_id,
                        ans_txt,
                        item["ocr_confidence"],
                        flags_json,
                        item["page_number"],
                        init_needs_review,
                        init_ans_status,
                    ),
                )
                q_to_sa_id[q_id] = cursor.lastrowid
                answers_created += 1

        # Save extracted diagrams with student_answer_id + question_id links
        for d, q_match, rel_d_path in all_diagrams:
            q_id = q_match["id"] if q_match else None
            sa_id = q_to_sa_id.get(q_id) if q_id else None
            max_diag_marks = float(q_match.get("diagram_marks") or 0.0) if q_match else 0.0
            if max_diag_marks <= 0 and q_match and float(q_match.get("max_marks") or 0) >= 5:
                max_diag_marks = round(float(q_match["max_marks"]) * 0.30, 2)
            cursor.execute(
                """
                INSERT INTO answer_diagrams
                (answer_sheet_id, student_answer_id, question_id, page_number,
                 image_path, bbox_json, detection_confidence, diagram_type,
                 detected_labels_json, max_diagram_marks)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    answer_sheet_id,
                    sa_id,
                    q_id,
                    d.page_number,
                    rel_d_path,
                    json.dumps(d.bbox),
                    d.confidence,
                    d.diagram_type,
                    json.dumps({
                        "labels": d.labels,
                        "caption": getattr(d, "caption", ""),
                        "association_status": getattr(d, "association_status", "unlinked"),
                        "association_confidence": getattr(d, "association_confidence", 0.0),
                        "association_reason": getattr(d, "association_reason", ""),
                        "is_ambiguous": bool(getattr(d, "is_ambiguous", False)),
                        "structural_features": d.structural_features,
                    }),
                    max_diag_marks,
                ),
            )

        conn.commit()
        return {
            "success": True,
            "message": "OCR and diagram extraction completed successfully",
            "answer_sheet_id": answer_sheet_id,
            "student_id": sheet["student_id"],
            "exam_id": sheet["exam_id"],
            "subject_id": sheet["subject_id"],
            "ocr_status": "Completed",
            "ocr_confidence": ocr_result["average_confidence"],
            "ocr_methods": ocr_result["methods"],
            "page_count": ocr_result["page_count"],
            "diagrams_detected": len(all_diagrams),
            "flagged_regions_count": len(ocr_result["flagged_regions"]),
            "answers_created": answers_created,
            "answers_updated": answers_updated,
            "ocr_blocks_detected": len(mapped_answers),
            "questions_available": len(questions),
            "cross_document_warning": cross_doc_warning,
            "has_incomplete_ocr": incomplete_count > 0,
            "incomplete_pages": incomplete_list,
            "metrics": ocr_result.get("metrics") or {},
            "ocr_text": full_text,
        }
    except Exception as exc:
        if conn:
            conn.rollback()
            try:
                cursor.execute(
                    """
                    UPDATE student_answer_sheets
                    SET ocr_status = 'Failed', status = 'OCR Failed', processing_error = %s
                    WHERE id = %s
                    """,
                    (str(exc)[:1000], answer_sheet_id),
                )
                conn.commit()
            except Exception:
                pass
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def _has_incomplete_ocr_hold(answer_row: Dict[str, Any]) -> tuple[bool, str]:
    """
    Prevent sending incomplete or loop-fallback OCR output to semantic grading as complete.
    Once a teacher inspects/saves `ocr_corrected_text`, the verified text clears this hold.
    """
    if (answer_row.get("ocr_corrected_text") or "").strip():
        return False, ""
    if answer_row.get("status") == "OCR Review Required":
        return (
            True,
            "OCR was flagged incomplete or stopped due to a repetition loop fallback; "
            "teacher inspection and verification required before AI semantic grading.",
        )
    raw_flags = answer_row.get("ocr_flagged_regions_json")
    if raw_flags:
        try:
            flags = json.loads(raw_flags) if isinstance(raw_flags, str) else raw_flags
            for fl in flags or []:
                if fl.get("kind") in ("ocr_loop_fallback", "ocr_incomplete_or_looped"):
                    return (
                        True,
                        fl.get("reason")
                        or "OCR stopped/flagged incomplete; teacher verification required before grading.",
                    )
        except Exception:
            pass
    return False, ""


def evaluate_single_answer_record(
    cursor,
    answer_row: Dict[str, Any],
    user_id: Optional[int] = None,
    role: str = "system",
    force: bool = False,
) -> Dict[str, Any]:
    """Evaluate one student_answers row (written + diagrams), persisting full AI breakdown."""
    answer_id = answer_row["id"]
    if answer_row.get("status") in APPROVED_STATUSES and not force:
        return {"skipped": True, "reason": "Already teacher reviewed/approved", "answer_id": answer_id}

    if not force:
        ocr_held, hold_reason = _has_incomplete_ocr_hold(answer_row)
        if ocr_held:
            cursor.execute(
                """
                UPDATE student_answers
                SET status = 'OCR Review Required',
                    needs_review = 1,
                    ai_marks = NULL,
                    final_marks = NULL,
                    feedback = COALESCE(NULLIF(feedback, ''), %s)
                WHERE id = %s
                """,
                (hold_reason[:1000], answer_id),
            )
            return {
                "skipped": True,
                "ocr_review_required": True,
                "reason": hold_reason,
                "answer_id": answer_id,
            }

    stu_text = (answer_row.get("ocr_corrected_text") or answer_row.get("answer_text") or "").strip()
    mod_text = (answer_row.get("model_answer") or "").strip()
    q_text = (answer_row.get("question_text") or "").strip()
    max_marks = float(answer_row.get("max_marks") or 0.0)

    if not mod_text:
        return {"skipped": True, "reason": "Model answer is missing", "answer_id": answer_id}

    criteria = {}
    if answer_row.get("marking_criteria_json"):
        try:
            criteria = json.loads(answer_row["marking_criteria_json"])
        except Exception:
            criteria = {}

    diagram_expected = bool(answer_row.get("diagram_expected") or criteria.get("diagram_expected"))
    diagram_max_marks = float(answer_row.get("diagram_marks_cfg") or criteria.get("diagram_marks") or 0.0)

    # Fetch associated diagrams
    cursor.execute(
        """
        SELECT id, image_path, bbox_json, diagram_type, detected_labels_json, max_diagram_marks
        FROM answer_diagrams
        WHERE student_answer_id = %s
        ORDER BY id ASC
        """,
        (answer_id,),
    )
    diagrams = cursor.fetchall()

    if not stu_text and not diagrams:
        return {"skipped": True, "reason": "Student answer is empty", "answer_id": answer_id}

    # Evaluate written text semantically
    written_eval = evaluate_answer_semantically(
        question_text=q_text,
        model_answer=mod_text,
        student_answer=stu_text,
        max_marks=max_marks,
        marking_criteria=criteria,
        subject_name=answer_row.get("subject_name") or "",
        academic_level=answer_row.get("academic_level") or "Undergraduate",
    )

    # Evaluate associated diagrams visually/structurally
    diagram_evals = []
    for diag in diagrams:
        meta = {}
        if diag.get("detected_labels_json"):
            try:
                meta = json.loads(diag["detected_labels_json"])
            except Exception:
                meta = {}
        d_max = float(diag.get("max_diagram_marks") or diagram_max_marks or (max_marks * 0.30 if max_marks >= 5 else 0.0))
        d_eval = evaluate_diagram(
            {
                "image_path": resolve_physical_path(diag["image_path"]),
                "diagram_type": diag["diagram_type"],
                "labels": meta.get("labels", []),
                "structural_features": meta.get("structural_features", {}),
            },
            question_text=q_text,
            model_answer=mod_text,
            max_diagram_marks=d_max,
        )
        d_eval["max_diagram_marks"] = d_max
        diagram_evals.append(d_eval)

        cursor.execute(
            """
            UPDATE answer_diagrams
            SET ai_evaluation_json = %s,
                ai_suggested_marks = %s,
                is_relevant = %s
            WHERE id = %s
            """,
            (
                json.dumps(d_eval),
                d_eval["suggested_marks"],
                1 if d_eval.get("is_relevant") else 0,
                diag["id"],
            ),
        )

    combined = compute_combined_score(
        written_eval,
        diagram_evals,
        max_marks=max_marks,
        diagram_expected=diagram_expected,
        diagram_max_marks=diagram_max_marks,
    )

    ai_marks = combined["combined_marks"]
    diag_marks = combined["diagram_marks"] if diagram_evals else None
    ans_hash = hashlib.sha256(f"{mod_text}||{stu_text}||{max_marks}".encode("utf-8", errors="ignore")).hexdigest()

    needs_review = 1 if (
        written_eval.get("needs_review")
        or (answer_row.get("ocr_confidence") is not None and float(answer_row["ocr_confidence"]) < 65.0)
        or any(de.get("needs_review") for de in diagram_evals)
    ) else 0

    explanation = written_eval["explanation"]
    if diagram_evals:
        diag_summary = " | ".join(de.get("explanation", "") for de in diagram_evals)
        explanation = f"{explanation} [Diagram: {combined['diagram_marks']:.2f}/{combined['diagram_max_marks']:.2f}] {diag_summary}"

    new_status = "AI Evaluated"
    final_marks_val = ai_marks if answer_row.get("status") not in APPROVED_STATUSES else answer_row.get("final_marks")

    cursor.execute(
        """
        UPDATE student_answers
        SET ai_marks = %s,
            diagram_marks = %s,
            final_marks = %s,
            feedback = COALESCE(NULLIF(feedback, ''), %s),
            ai_explanation = %s,
            ai_confidence = %s,
            correct_concepts_json = %s,
            incorrect_concepts_json = %s,
            missing_concepts_json = %s,
            alternative_answers_json = %s,
            needs_review = %s,
            evaluation_version = %s,
            answer_hash = %s,
            status = %s
        WHERE id = %s
        """,
        (
            ai_marks,
            diag_marks,
            final_marks_val,
            explanation,
            explanation,
            written_eval["confidence"],
            json.dumps(written_eval["correct_concepts"]),
            json.dumps(written_eval["incorrect_concepts"]),
            json.dumps(written_eval["missing_concepts"]),
            json.dumps(written_eval["valid_alternative_explanations"]),
            needs_review,
            EVALUATION_VERSION,
            ans_hash,
            new_status if answer_row.get("status") not in APPROVED_STATUSES else answer_row["status"],
            answer_id,
        ),
    )

    log_mark_audit(
        cursor,
        student_answer_id=answer_id,
        user_id=user_id,
        role=role,
        action="ai_evaluated",
        old_row=answer_row,
        new_ai=ai_marks,
        new_teacher=answer_row.get("teacher_marks"),
        new_final=final_marks_val,
        new_status=new_status,
        comment=f"Confidence={written_eval['confidence']}",
    )

    return {
        "skipped": False,
        "answer_id": answer_id,
        "question_number": answer_row.get("question_number"),
        "similarity": written_eval.get("similarity", 0.0),
        "max_marks": max_marks,
        "ai_marks": ai_marks,
        "diagram_marks": diag_marks,
        "final_marks": final_marks_val,
        "confidence": written_eval["confidence"],
        "needs_review": bool(needs_review),
        "explanation": explanation,
        "correct_concepts": written_eval["correct_concepts"],
        "incorrect_concepts": written_eval["incorrect_concepts"],
        "missing_concepts": written_eval["missing_concepts"],
        "valid_alternative_explanations": written_eval["valid_alternative_explanations"],
    }


def run_sheet_evaluation_pipeline(
    answer_sheet_id: int,
    user_id: Optional[int] = None,
    role: str = "system",
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT student_id, exam_id, subject_id, ocr_status FROM student_answer_sheets WHERE id = %s",
            (answer_sheet_id,),
        )
        sheet = cursor.fetchone()
        if not sheet:
            raise ValueError("Answer sheet not found")
        if sheet["ocr_status"] != "Completed":
            raise ValueError("OCR must be completed before AI evaluation")
        if not sheet["subject_id"]:
            raise ValueError("Subject is not assigned to this answer sheet")

        cursor.execute(
            """
            SELECT
                sa.id, sa.answer_text, sa.ocr_corrected_text, sa.ocr_confidence,
                sa.ocr_flagged_regions_json, sa.status, sa.ai_marks, sa.teacher_marks,
                sa.final_marks, sa.feedback,
                q.id AS question_id, q.exam_id, q.subject_id, q.question_text,
                q.model_answer, q.max_marks, q.question_number,
                q.marking_criteria_json, q.diagram_expected,
                q.diagram_marks AS diagram_marks_cfg, q.academic_level,
                s.subject_name
            FROM student_answers sa
            INNER JOIN questions q ON sa.question_id = q.id
            LEFT JOIN subjects s ON q.subject_id = s.id
            WHERE sa.student_id = %s AND q.exam_id = %s AND q.subject_id = %s
            ORDER BY q.question_number
            """,
            (sheet["student_id"], sheet["exam_id"], sheet["subject_id"]),
        )
        answers = cursor.fetchall()
        if not answers:
            raise ValueError("No student answers found for this exam and subject")

        evaluated = []
        skipped = []
        held_for_ocr_review = []
        total = len(answers)
        for idx, ans in enumerate(answers, start=1):
            if progress_cb:
                pct = 75 + int((idx / max(total, 1)) * 22)
                progress_cb(pct, f"Evaluating question {ans['question_number']} ({idx}/{total})")
            res = evaluate_single_answer_record(cursor, ans, user_id=user_id, role=role)
            if res.get("skipped"):
                skip_entry = {
                    "answer_id": ans["id"],
                    "question_number": ans["question_number"],
                    "reason": res["reason"],
                    "ocr_review_required": bool(res.get("ocr_review_required")),
                }
                skipped.append(skip_entry)
                if res.get("ocr_review_required"):
                    held_for_ocr_review.append(skip_entry)
            else:
                evaluated.append(res)

        if evaluated and held_for_ocr_review:
            sheet_final_status = "Partial OCR Review"
        elif not evaluated and held_for_ocr_review:
            sheet_final_status = "OCR Review Required"
        else:
            sheet_final_status = "Evaluated"
        cursor.execute(
            "UPDATE student_answer_sheets SET status = %s WHERE id = %s AND status != 'Failed'",
            (sheet_final_status, answer_sheet_id),
        )
        conn.commit()
        return {
            "success": True,
            "message": (
                "AI evaluation held for teacher OCR verification"
                if (not evaluated and held_for_ocr_review)
                else f"Evaluated {len(evaluated)} answer(s); {len(held_for_ocr_review)} held for page OCR review"
                if held_for_ocr_review
                else "AI evaluation completed"
            ),
            "answer_sheet_id": answer_sheet_id,
            "student_id": sheet["student_id"],
            "exam_id": sheet["exam_id"],
            "subject_id": sheet["subject_id"],
            "evaluated_count": len(evaluated),
            "skipped_count": len(skipped),
            "held_for_ocr_review_count": len(held_for_ocr_review),
            "held_for_ocr_review": held_for_ocr_review,
            "evaluated": evaluated,
            "skipped": skipped,
        }
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
