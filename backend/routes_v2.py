import os
import json
from flask import Blueprint, request, jsonify, send_file

from config import Config
from database import get_connection
from validators import validate_marks
from jobs import job_manager
from pipeline import (
    APPROVED_STATUSES,
    resolve_teacher_profile_id,
    resolve_physical_path,
    log_mark_audit,
    run_sheet_ocr_and_diagrams,
    run_sheet_evaluation_pipeline,
    evaluate_single_answer_record,
)

v2_bp = Blueprint("v2", __name__)


def _get_auth_decorators():
    # Imported lazily from app at request time or bound when registering
    from app import token_required, role_required
    return token_required, role_required


def init_v2_routes(app, token_required, role_required):
    """Attach authenticated v2 endpoints cleanly to the Flask app."""

    @app.route("/health", methods=["GET"])
    def health_check():
        db_ok = False
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
            conn.close()
            db_ok = True
        except Exception:
            db_ok = False
        return jsonify(
            {
                "success": True,
                "status": "healthy" if db_ok else "degraded",
                "database": "connected" if db_ok else "unreachable",
            }
        ), (200 if db_ok else 503)

    @app.route("/files/<path:subpath>", methods=["GET"])
    @token_required
    @role_required("admin", "teacher", "student")
    def serve_protected_file(subpath):
        clean_sub = os.path.normpath(subpath).lstrip("\\/")
        if clean_sub.startswith(".."):
            return jsonify({"success": False, "message": "Invalid file path"}), 400
        # Allow serving only inside uploads/ or reports/
        full_path = os.path.normpath(os.path.join(Config.BASE_DIR, clean_sub))
        uploads_root = os.path.normpath(Config.UPLOAD_FOLDER)
        reports_root = os.path.normpath(Config.REPORT_FOLDER)
        if not (full_path.startswith(uploads_root) or full_path.startswith(reports_root)):
            return jsonify({"success": False, "message": "Access denied"}), 403
        if not os.path.isfile(full_path):
            return jsonify({"success": False, "message": "File not found"}), 404
        return send_file(full_path)

    @app.route("/student-answer-sheets/<int:id>/process-async", methods=["POST"])
    @token_required
    @role_required("admin", "teacher")
    def process_sheet_async(id):
        body = request.get_json(silent=True) or {}
        skip_auto_eval = bool(body.get("skip_auto_eval", False))
        force_rerun = bool(body.get("force_rerun", False))
        job_type = "ocr_only" if skip_auto_eval else "ocr_and_evaluate"

        def _worker(sheet_id, _job_uuid, progress_cb):
            ocr_res = run_sheet_ocr_and_diagrams(
                sheet_id,
                progress_cb=progress_cb,
                force_rerun=force_rerun,
            )
            if not ocr_res.get("success"):
                return ocr_res
            if skip_auto_eval:
                progress_cb(95, "OCR complete; ready for teacher verification before grading")
                return {
                    "ocr": ocr_res,
                    "evaluation": {
                        "success": True,
                        "evaluated_count": 0,
                        "held_for_ocr_review_count": ocr_res.get("answers_created", 0) + ocr_res.get("answers_updated", 0),
                        "skipped_count": 0,
                        "deferred_for_teacher_review": True,
                    },
                }
            progress_cb(75, "Running AI semantic & diagram evaluation")
            eval_res = run_sheet_evaluation_pipeline(
                sheet_id,
                user_id=None,
                role="system",
                progress_cb=progress_cb,
            )
            return {"ocr": ocr_res, "evaluation": eval_res}

        job_info = job_manager.submit_sheet_job(id, job_type, request.user_id, _worker)
        return jsonify({"success": True, **job_info}), 202

    @app.route("/jobs/<job_uuid>", methods=["GET"])
    @token_required
    @role_required("admin", "teacher")
    def get_job_status(job_uuid):
        job = job_manager.get_job(job_uuid)
        if not job:
            return jsonify({"success": False, "message": "Job not found"}), 404
        return jsonify({"success": True, "job": job}), 200

    @app.route("/teacher/evaluation-workspace", methods=["GET"])
    @token_required
    @role_required("teacher", "admin")
    def teacher_evaluation_workspace():
        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)

            params = []
            where_clause = ""
            if request.role == "teacher":
                teacher_prof_id = resolve_teacher_profile_id(cursor, request.user_id)
                if not teacher_prof_id:
                    return jsonify(
                        {
                            "success": True,
                            "answers": [],
                            "summary": {
                                "total_answers": 0,
                                "evaluated_answers": 0,
                                "approved_answers": 0,
                                "pending_reviews": 0,
                                "modified_marks": 0,
                                "diagrams_count": 0,
                                "progress_percent": 0,
                            },
                        }
                    ), 200
                where_clause = "WHERE es.teacher_id = %s"
                params.append(teacher_prof_id)

            cursor.execute(
                f"""
                SELECT
                    sa.id, sa.student_id, sa.question_id, sa.answer_sheet_id,
                    sa.answer_text, sa.ocr_corrected_text, sa.ocr_confidence,
                    sa.ocr_flagged_regions_json, sa.page_number,
                    sa.ai_marks, sa.diagram_marks, sa.teacher_marks, sa.final_marks,
                    sa.feedback, sa.ai_explanation, sa.ai_confidence,
                    sa.correct_concepts_json, sa.incorrect_concepts_json,
                    sa.missing_concepts_json, sa.alternative_answers_json,
                    sa.needs_review, sa.status, sa.reviewed_by, sa.reviewed_at,
                    u.full_name AS student_name, u.usn,
                    q.section, q.question_number, q.question_text, q.model_answer, q.max_marks,
                    q.diagram_expected, q.diagram_marks AS max_diagram_marks,
                    e.id AS exam_id, e.exam_code, e.exam_name,
                    s.id AS subject_id, s.subject_code, s.subject_name,
                    sas.file_path AS answer_sheet_file_path, sas.file_name AS answer_sheet_file_name,
                    sas.page_count
                FROM student_answers sa
                INNER JOIN users u ON sa.student_id = u.id
                INNER JOIN questions q ON sa.question_id = q.id
                INNER JOIN exams e ON q.exam_id = e.id
                INNER JOIN subjects s ON q.subject_id = s.id
                LEFT JOIN exam_subjects es ON es.exam_id = q.exam_id AND es.subject_id = q.subject_id
                LEFT JOIN student_answer_sheets sas ON sas.id = sa.answer_sheet_id
                {where_clause}
                ORDER BY e.id DESC, s.subject_name, u.full_name, q.section, q.question_number
                """,
                tuple(params),
            )
            rows = cursor.fetchall()

            # Attach pages & diagrams per answer sheet / student_answer
            sheet_ids = sorted({r["answer_sheet_id"] for r in rows if r.get("answer_sheet_id")})
            pages_by_sheet = {}
            if sheet_ids:
                placeholders = ",".join(["%s"] * len(sheet_ids))
                cursor.execute(
                    f"""
                    SELECT answer_sheet_id, page_number, image_path, ocr_confidence, ocr_method,
                           blocks_json, rotation_applied, width, height
                    FROM answer_sheet_pages
                    WHERE answer_sheet_id IN ({placeholders})
                    ORDER BY page_number ASC
                    """,
                    tuple(sheet_ids),
                )
                for p in cursor.fetchall():
                    if p.get("rotation_applied") is not None:
                        p["rotation_applied"] = float(p["rotation_applied"])
                    if p.get("ocr_confidence") is not None:
                        p["ocr_confidence"] = float(p["ocr_confidence"])
                    raw_blk = p.pop("blocks_json", None)
                    p["reader_evidence"] = None
                    if raw_blk:
                        try:
                            parsed_blk = json.loads(raw_blk)
                            if isinstance(parsed_blk, dict):
                                p["reader_evidence"] = parsed_blk.get("reader_evidence") or {
                                    "source_page_number": parsed_blk.get("source_page_number"),
                                    "region_label": parsed_blk.get("region_label"),
                                    "was_split": parsed_blk.get("was_split"),
                                    "incomplete_ocr": parsed_blk.get("incomplete_ocr"),
                                    "fallback_used": parsed_blk.get("fallback_used"),
                                    "abort_reason": parsed_blk.get("abort_reason"),
                                }
                        except Exception:
                            pass
                    pages_by_sheet.setdefault(p["answer_sheet_id"], []).append(p)

            sa_ids = [r["id"] for r in rows]
            diags_by_sa = {}
            if sa_ids:
                placeholders = ",".join(["%s"] * len(sa_ids))
                cursor.execute(
                    f"""
                    SELECT id, answer_sheet_id, student_answer_id, question_id, page_number,
                           image_path, bbox_json, detection_confidence, diagram_type,
                           detected_labels_json, ai_evaluation_json, ai_suggested_marks,
                           max_diagram_marks, teacher_marks, teacher_notes, is_relevant
                    FROM answer_diagrams
                    WHERE student_answer_id IN ({placeholders})
                    ORDER BY id ASC
                    """,
                    tuple(sa_ids),
                )
                for d in cursor.fetchall():
                    for jf in ("bbox_json", "detected_labels_json", "ai_evaluation_json"):
                        if d.get(jf):
                            try:
                                d[jf.replace("_json", "")] = json.loads(d[jf])
                            except Exception:
                                d[jf.replace("_json", "")] = None
                        d.pop(jf, None)
                    for nf in ("detection_confidence", "ai_suggested_marks", "max_diagram_marks", "teacher_marks"):
                        if d.get(nf) is not None:
                            d[nf] = float(d[nf])
                    diags_by_sa.setdefault(d["student_answer_id"], []).append(d)

            total_answers = len(rows)
            evaluated_answers = 0
            approved_answers = 0
            pending_reviews = 0
            modified_marks = 0
            diagrams_count = 0

            for r in rows:
                for dec_f in ("ocr_confidence", "ai_marks", "diagram_marks", "teacher_marks", "final_marks", "ai_confidence", "max_marks", "max_diagram_marks"):
                    if r.get(dec_f) is not None:
                        r[dec_f] = float(r[dec_f])
                if r.get("reviewed_at") is not None:
                    r["reviewed_at"] = r["reviewed_at"].isoformat()

                for jf, out_k in (
                    ("ocr_flagged_regions_json", "ocr_flagged_regions"),
                    ("correct_concepts_json", "correct_concepts"),
                    ("incorrect_concepts_json", "incorrect_concepts"),
                    ("missing_concepts_json", "missing_concepts"),
                    ("alternative_answers_json", "valid_alternative_explanations"),
                ):
                    if r.get(jf):
                        try:
                            r[out_k] = json.loads(r[jf])
                        except Exception:
                            r[out_k] = []
                    else:
                        r[out_k] = []
                    r.pop(jf, None)

                r["pages"] = pages_by_sheet.get(r.get("answer_sheet_id"), [])
                r["diagrams"] = diags_by_sa.get(r["id"], [])
                diagrams_count += len(r["diagrams"])

                st = r.get("status") or "Pending"
                if st in ("AI Evaluated", "Teacher Reviewed", "Teacher Approved"):
                    evaluated_answers += 1
                if st in APPROVED_STATUSES:
                    approved_answers += 1
                else:
                    pending_reviews += 1
                if r.get("teacher_marks") is not None and r.get("ai_marks") is not None:
                    if abs(float(r["teacher_marks"]) - float(r["ai_marks"])) > 0.01:
                        modified_marks += 1

            # Ensure EVERY question in a student's (exam_id, subject_id) appears in the
            # Teacher Evaluation Studio — even if no student_answers row was detected for Q2/Q3!
            sub_meta = {}
            present_q_ids = set()
            for r in rows:
                skey = (r["student_id"], r["exam_id"], r["subject_id"])
                present_q_ids.add((skey, r["question_id"]))
                if skey not in sub_meta:
                    sub_meta[skey] = {
                        "student_id": r["student_id"],
                        "student_name": r["student_name"],
                        "usn": r["usn"],
                        "exam_id": r["exam_id"],
                        "exam_code": r["exam_code"],
                        "exam_name": r["exam_name"],
                        "subject_id": r["subject_id"],
                        "subject_code": r["subject_code"],
                        "subject_name": r["subject_name"],
                        "answer_sheet_id": r.get("answer_sheet_id"),
                        "answer_sheet_file_path": r.get("answer_sheet_file_path"),
                        "answer_sheet_file_name": r.get("answer_sheet_file_name"),
                        "page_count": r.get("page_count"),
                        "pages": r.get("pages") or [],
                    }

            if sub_meta:
                exam_subj_pairs = sorted({(k[1], k[2]) for k in sub_meta.keys()})
                pair_conds = " OR ".join(["(exam_id = %s AND subject_id = %s)"] * len(exam_subj_pairs))
                pair_params = []
                for eid, sid in exam_subj_pairs:
                    pair_params.extend([eid, sid])
                cursor.execute(
                    f"""
                    SELECT id, exam_id, subject_id, section, question_number, question_text,
                           model_answer, max_marks, diagram_expected, diagram_marks AS max_diagram_marks
                    FROM questions
                    WHERE {pair_conds}
                    ORDER BY exam_id, subject_id, section, question_number
                    """,
                    tuple(pair_params),
                )
                all_qs_by_es = {}
                for qrow in cursor.fetchall():
                    all_qs_by_es.setdefault((qrow["exam_id"], qrow["subject_id"]), []).append(qrow)

                for skey, meta in sub_meta.items():
                    for qrow in all_qs_by_es.get((skey[1], skey[2]), []):
                        if (skey, qrow["id"]) in present_q_ids:
                            continue
                        rows.append(
                            {
                                "id": f"missing-{meta['student_id']}-{qrow['id']}",
                                "answer_id": None,
                                "is_missing_answer": True,
                                "student_id": meta["student_id"],
                                "question_id": qrow["id"],
                                "answer_sheet_id": meta["answer_sheet_id"],
                                "answer_text": "",
                                "ocr_corrected_text": None,
                                "ocr_confidence": None,
                                "ocr_flagged_regions": [
                                    {
                                        "page": 1,
                                        "text": "",
                                        "confidence": 0.0,
                                        "reason": f"No student answer detected for Q{qrow['question_number']}.",
                                        "kind": "missing_student_answer",
                                    }
                                ],
                                "page_number": None,
                                "ai_marks": None,
                                "diagram_marks": None,
                                "teacher_marks": None,
                                "final_marks": None,
                                "feedback": f"No student answer detected for Q{qrow['question_number']}.",
                                "ai_explanation": f"No student answer detected for Q{qrow['question_number']}.",
                                "ai_confidence": None,
                                "correct_concepts": [],
                                "incorrect_concepts": [],
                                "missing_concepts": [],
                                "valid_alternative_explanations": [],
                                "needs_review": 1,
                                "status": "Unanswered",
                                "reviewed_by": None,
                                "reviewed_at": None,
                                "student_name": meta["student_name"],
                                "usn": meta["usn"],
                                "section": qrow["section"],
                                "question_number": qrow["question_number"],
                                "question_text": qrow["question_text"],
                                "model_answer": qrow["model_answer"],
                                "max_marks": float(qrow["max_marks"]) if qrow.get("max_marks") is not None else 0.0,
                                "diagram_expected": qrow.get("diagram_expected"),
                                "max_diagram_marks": float(qrow["max_diagram_marks"]) if qrow.get("max_diagram_marks") is not None else 0.0,
                                "exam_id": meta["exam_id"],
                                "exam_code": meta["exam_code"],
                                "exam_name": meta["exam_name"],
                                "subject_id": meta["subject_id"],
                                "subject_code": meta["subject_code"],
                                "subject_name": meta["subject_name"],
                                "answer_sheet_file_path": meta["answer_sheet_file_path"],
                                "answer_sheet_file_name": meta["answer_sheet_file_name"],
                                "page_count": meta["page_count"],
                                "pages": meta["pages"],
                                "diagrams": [],
                            }
                        )

                # Keep question order clean per student submission
                rows.sort(
                    key=lambda r: (
                        -(r.get("exam_id") or 0),
                        r.get("subject_name") or "",
                        r.get("student_name") or "",
                        r.get("section") or "A",
                        r.get("question_number") or 0,
                    )
                )

            progress_pct = round((approved_answers / total_answers) * 100, 1) if total_answers else 0.0
            return jsonify(
                {
                    "success": True,
                    "answers": rows,
                    "summary": {
                        "total_answers": total_answers,
                        "evaluated_answers": evaluated_answers,
                        "approved_answers": approved_answers,
                        "pending_reviews": pending_reviews,
                        "modified_marks": modified_marks,
                        "diagrams_count": diagrams_count,
                        "progress_percent": progress_pct,
                    },
                }
            ), 200
        except Exception as exc:
            return jsonify({"success": False, "message": "Unable to load evaluation workspace", "error": str(exc)}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @app.route("/teacher/answers/<int:answer_id>/ocr-correction", methods=["PUT"])
    @token_required
    @role_required("teacher", "admin")
    def correct_ocr_text(answer_id):
        conn = None
        cursor = None
        try:
            data = request.get_json(silent=True) or {}
            corrected = (data.get("corrected_text") or "").strip()
            re_evaluate = bool(data.get("re_evaluate", True))
            if not corrected:
                return jsonify({"success": False, "message": "Corrected text is required"}), 400

            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT
                    sa.*, q.question_text, q.model_answer, q.max_marks, q.question_number,
                    q.marking_criteria_json, q.diagram_expected, q.diagram_marks AS diagram_marks_cfg,
                    q.academic_level, s.subject_name
                FROM student_answers sa
                INNER JOIN questions q ON sa.question_id = q.id
                LEFT JOIN subjects s ON q.subject_id = s.id
                WHERE sa.id = %s
                """,
                (answer_id,),
            )
            row = cursor.fetchone()
            if not row:
                return jsonify({"success": False, "message": "Answer not found"}), 404

            cursor.execute(
                """
                UPDATE student_answers
                SET ocr_corrected_text = %s,
                    status = CASE WHEN status = 'OCR Review Required' THEN 'Pending' ELSE status END
                WHERE id = %s
                """,
                (corrected, answer_id),
            )
            row["ocr_corrected_text"] = corrected
            if row.get("status") == "OCR Review Required":
                row["status"] = "Pending"
            log_mark_audit(
                cursor,
                student_answer_id=answer_id,
                user_id=request.user_id,
                role=request.role,
                action="ocr_corrected",
                old_row=row,
                new_ai=row.get("ai_marks"),
                new_teacher=row.get("teacher_marks"),
                new_final=row.get("final_marks"),
                new_status=row.get("status") or "Pending",
                comment="Teacher corrected OCR text",
            )

            eval_out = None
            if re_evaluate and row.get("status") not in APPROVED_STATUSES:
                eval_out = evaluate_single_answer_record(cursor, row, user_id=request.user_id, role=request.role)

            # Promote sheet from Partial OCR Review / OCR Review Required if no incomplete answers remain
            sheet_id_ref = row.get("answer_sheet_id")
            if sheet_id_ref:
                cursor.execute(
                    """
                    SELECT COUNT(*) AS remaining
                    FROM student_answers
                    WHERE answer_sheet_id = %s AND status = 'OCR Review Required'
                    """,
                    (sheet_id_ref,),
                )
                rem = int((cursor.fetchone() or {}).get("remaining") or 0)
                if rem == 0:
                    cursor.execute(
                        """
                        UPDATE student_answer_sheets
                        SET status = CASE WHEN status IN ('Partial OCR Review', 'OCR Review Required') THEN 'Evaluated' ELSE status END,
                            processing_error = NULL
                        WHERE id = %s
                        """,
                        (sheet_id_ref,),
                    )

            conn.commit()
            return jsonify({"success": True, "message": "OCR text updated", "evaluation": eval_out}), 200
        except Exception as exc:
            if conn:
                conn.rollback()
            return jsonify({"success": False, "message": "Unable to update OCR text", "error": str(exc)}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @app.route("/teacher/diagrams/<int:diagram_id>/review", methods=["PUT"])
    @token_required
    @role_required("teacher", "admin")
    def review_diagram(diagram_id):
        conn = None
        cursor = None
        try:
            data = request.get_json(silent=True) or {}
            teacher_marks = data.get("teacher_marks")
            teacher_notes = (data.get("teacher_notes") or "").strip()

            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT * FROM answer_diagrams WHERE id = %s", (diagram_id,))
            diag = cursor.fetchone()
            if not diag:
                return jsonify({"success": False, "message": "Diagram not found"}), 404

            max_d = float(diag.get("max_diagram_marks") or 10.0)
            if teacher_marks is not None:
                if not validate_marks(teacher_marks, max_d):
                    return jsonify({"success": False, "message": f"Diagram marks must be between 0 and {max_d}"}), 400
                teacher_marks = float(teacher_marks)

            cursor.execute(
                """
                UPDATE answer_diagrams
                SET teacher_marks = %s, teacher_notes = %s
                WHERE id = %s
                """,
                (teacher_marks, teacher_notes, diagram_id),
            )
            conn.commit()
            return jsonify({"success": True, "message": "Diagram review saved"}), 200
        except Exception as exc:
            if conn:
                conn.rollback()
            return jsonify({"success": False, "message": "Unable to save diagram review", "error": str(exc)}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @app.route("/teacher/answers/<int:answer_id>/audit-log", methods=["GET"])
    @token_required
    @role_required("teacher", "admin")
    def get_answer_audit_log(answer_id):
        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT mal.*, u.full_name AS actor_name
                FROM mark_audit_logs mal
                LEFT JOIN users u ON mal.changed_by_user_id = u.id
                WHERE mal.student_answer_id = %s
                ORDER BY mal.created_at DESC, mal.id DESC
                """,
                (answer_id,),
            )
            logs = cursor.fetchall()
            for item in logs:
                for k in ("old_ai_marks", "new_ai_marks", "old_teacher_marks", "new_teacher_marks", "old_final_marks", "new_final_marks"):
                    if item.get(k) is not None:
                        item[k] = float(item[k])
                if item.get("created_at") is not None:
                    item["created_at"] = item["created_at"].isoformat()
            return jsonify({"success": True, "audit_logs": logs}), 200
        except Exception as exc:
            return jsonify({"success": False, "message": "Unable to load audit log", "error": str(exc)}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @app.route("/admin/evaluation-reports", methods=["GET"])
    @token_required
    @role_required("admin", "teacher")
    def admin_evaluation_reports():
        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT
                    sas.id AS answer_sheet_id, sas.student_id, sas.exam_id, sas.subject_id,
                    sas.ocr_status, sas.ocr_confidence, sas.status AS sheet_status,
                    u.full_name AS student_name, u.usn,
                    e.exam_code, e.exam_name, e.pass_marks,
                    s.subject_code, s.subject_name,
                    COALESCE(SUM(COALESCE(sa.ai_marks, 0)), 0) AS total_ai_marks,
                    COALESCE(SUM(COALESCE(sa.teacher_marks, 0)), 0) AS total_teacher_marks,
                    COALESCE(SUM(COALESCE(sa.final_marks, sa.teacher_marks, sa.ai_marks, 0)), 0) AS total_final_marks,
                    COALESCE(SUM(q.max_marks), 0) AS total_max_marks,
                    COUNT(DISTINCT q.id) AS total_questions,
                    SUM(CASE WHEN sa.status IN ('Teacher Reviewed', 'Teacher Approved') THEN 1 ELSE 0 END) AS approved_count
                FROM student_answer_sheets sas
                INNER JOIN users u ON sas.student_id = u.id
                INNER JOIN exams e ON sas.exam_id = e.id
                INNER JOIN subjects s ON sas.subject_id = s.id
                LEFT JOIN questions q ON q.exam_id = sas.exam_id AND q.subject_id = sas.subject_id
                LEFT JOIN student_answers sa ON sa.student_id = sas.student_id AND sa.question_id = q.id
                GROUP BY sas.id, sas.student_id, sas.exam_id, sas.subject_id, sas.ocr_status,
                         sas.ocr_confidence, sas.status, u.full_name, u.usn,
                         e.exam_code, e.exam_name, e.pass_marks, s.subject_code, s.subject_name
                ORDER BY sas.id DESC
                """
            )
            reports = cursor.fetchall()
            for r in reports:
                for k in ("ocr_confidence", "total_ai_marks", "total_teacher_marks", "total_final_marks", "total_max_marks", "pass_marks"):
                    if r.get(k) is not None:
                        r[k] = float(r[k])
                r["approved_count"] = int(r.get("approved_count") or 0)
                max_m = r["total_max_marks"] or 0.0
                fin_m = r["total_final_marks"] or 0.0
                pct = round((fin_m / max_m) * 100, 2) if max_m > 0 else 0.0
                r["percentage"] = pct
                pass_pct = r.get("pass_marks") or 40.0
                r["result_status"] = "PASS" if (max_m > 0 and pct >= pass_pct) else "FAIL"
            return jsonify({"success": True, "reports": reports}), 200
        except Exception as exc:
            return jsonify({"success": False, "message": "Unable to load evaluation reports", "error": str(exc)}), 500
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
