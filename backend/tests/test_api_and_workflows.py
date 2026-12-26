import io
import os
import math
import time
import uuid
import json
import cv2
import numpy as np

import app as backend_app
from database import get_connection
from ai_engine import calculate_similarity
from grading import evaluate_answer_semantically

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_security_and_validation_guards():
    client = backend_app.app.test_client()

    # 1. Public admin registration must be blocked
    resp = client.post(
        "/register",
        json={
            "full_name": "Evil Admin",
            "email": f"evil_{uuid.uuid4().hex[:8]}@example.com",
            "password": "password123",
            "role": "admin",
        },
    )
    assert resp.status_code == 403

    # 2. Health endpoint works
    h = client.get("/health")
    assert h.status_code == 200
    assert h.get_json()["database"] == "connected"


def test_full_end_to_end_evaluation_and_teacher_workflow():
    client = backend_app.app.test_client()
    tag = uuid.uuid4().hex[:6].upper()
    conn = get_connection()
    cur = conn.cursor(dictionary=True)

    created = {"files": []}
    try:
        import bcrypt, jwt, datetime

        # Create isolated test admin, teacher, student, department, subject, exam
        pw_hash = bcrypt.hashpw(b"TestPass123!", bcrypt.gensalt()).decode("utf-8")
        cur.execute("INSERT INTO departments (code, name, hod) VALUES (%s, %s, %s)", (f"D{tag}", f"Dept {tag}", "HOD Test"))
        dept_id = cur.lastrowid

        cur.execute(
            "INSERT INTO users (full_name, email, password, role, department_id, status) VALUES (%s, %s, %s, 'admin', %s, 'Active')",
            ("Test Admin", f"admin_{tag}@test.local", pw_hash, dept_id),
        )
        admin_id = cur.lastrowid

        t_email = f"teacher_{tag}@test.local"
        cur.execute(
            "INSERT INTO users (full_name, email, password, role, department_id, status) VALUES (%s, %s, %s, 'teacher', %s, 'Active')",
            ("Test Teacher", t_email, pw_hash, dept_id),
        )
        teacher_user_id = cur.lastrowid
        cur.execute(
            "INSERT INTO teachers (user_id, teacher_id, full_name, email, department_id, status) VALUES (%s, %s, %s, %s, %s, 'Active')",
            (teacher_user_id, f"T{tag}", "Test Teacher", t_email, dept_id),
        )
        teacher_prof_id = cur.lastrowid

        cur.execute(
            "INSERT INTO users (full_name, email, password, role, department_id, usn, semester, status) VALUES (%s, %s, %s, 'student', %s, %s, 5, 'Active')",
            ("Test Student", f"student_{tag}@test.local", pw_hash, dept_id, f"USN{tag}"),
        )
        student_id = cur.lastrowid

        cur.execute(
            "INSERT INTO subjects (subject_code, subject_name, semester, department_id, credits, teacher_id, status) VALUES (%s, %s, 5, %s, 4, %s, 'Active')",
            (f"SUB{tag}", "Distributed Systems Test", dept_id, teacher_prof_id),
        )
        subject_id = cur.lastrowid

        cur.execute(
            "INSERT INTO exams (exam_code, exam_name, exam_type, semester, department_id, total_marks, pass_marks, status, created_by) VALUES (%s, %s, 'Theory', 5, %s, 100, 40, 'Active', %s)",
            (f"EX{tag}", f"Test Exam {tag}", dept_id, admin_id),
        )
        exam_id = cur.lastrowid

        cur.execute(
            "INSERT INTO exam_subjects (exam_id, subject_id, teacher_id) VALUES (%s, %s, %s)",
            (exam_id, subject_id, teacher_prof_id),
        )
        conn.commit()

        def make_tok(uid, role):
            return jwt.encode(
                {"user_id": uid, "role": role, "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=2)},
                backend_app.app.config["SECRET_KEY"],
                algorithm="HS256",
            )

        admin_hdr = {"Authorization": f"Bearer {make_tok(admin_id, 'admin')}"}
        teacher_hdr = {"Authorization": f"Bearer {make_tok(teacher_user_id, 'teacher')}"}
        student_hdr = {"Authorization": f"Bearer {make_tok(student_id, 'student')}"}

        # 1. Upload synthetic Distributed Systems QP + Model Answer PDFs
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph
        from reportlab.lib.styles import getSampleStyleSheet
        styles = getSampleStyleSheet()

        qp_buf = io.BytesIO()
        SimpleDocTemplate(qp_buf, pagesize=A4).build([
            Paragraph("QUESTION PAPER - Distributed Systems", styles["Normal"]),
            Paragraph("Q10. Write a short note on Distributed Systems. Explain its key characteristics.", styles["Normal"]),
            Paragraph("Maximum Marks: 10", styles["Normal"]),
        ])
        ma_buf = io.BytesIO()
        SimpleDocTemplate(ma_buf, pagesize=A4).build([
            Paragraph("MODEL ANSWER PAPER - Distributed Systems", styles["Normal"]),
            Paragraph("Q10. Write a short note on Distributed Systems. Explain its key characteristics.", styles["Normal"]),
            Paragraph("Maximum Marks: 10", styles["Normal"]),
            Paragraph("1. Geographical Distribution: nodes across locations.", styles["Normal"]),
            Paragraph("2. Resource Sharing: share CPU, storage, data.", styles["Normal"]),
            Paragraph("3. Concurrency: parallel execution.", styles["Normal"]),
            Paragraph("4. Scalability: expand with more nodes.", styles["Normal"]),
            Paragraph("5. Fault Tolerance: tolerate node failures.", styles["Normal"]),
            Paragraph("6. Transparency: hide internal complexity from users.", styles["Normal"]),
        ])
        r_qp = client.post(
            "/question-papers",
            headers=admin_hdr,
            data={
                "exam_id": str(exam_id),
                "subject_id": str(subject_id),
                "question_paper": (io.BytesIO(qp_buf.getvalue()), "ds_qp.pdf"),
                "model_answer": (io.BytesIO(ma_buf.getvalue()), "ds_ma.pdf"),
            },
            content_type="multipart/form-data",
        )
        assert r_qp.status_code == 201, r_qp.get_json()
        assert r_qp.get_json()["questions_inserted"] == 1

        # Verify max_marks == 10.0 (not 2.0) and model answer kept all 6 points
        cur.execute("SELECT id, max_marks, model_answer FROM questions WHERE exam_id=%s AND subject_id=%s", (exam_id, subject_id))
        q_row = cur.fetchone()
        assert float(q_row["max_marks"]) == 10.0
        assert "transparency" in q_row["model_answer"].lower()

        # 2. Reject spoofed file extension (magic byte guard)
        r_bad = client.post(
            "/student-answer-sheets",
            headers=admin_hdr,
            data={
                "exam_id": str(exam_id),
                "subject_id": str(subject_id),
                "student_id": str(student_id),
                "file": (io.BytesIO(b"not a real pdf"), "fake.pdf"),
            },
            content_type="multipart/form-data",
        )
        assert r_bad.status_code == 400

        # 3. Upload synthetic answer sheet image
        sheet_img = np.full((700, 1000, 3), 252, dtype=np.uint8)
        cv2.putText(sheet_img, "Q10. Distributed Systems:", (40, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 40, 120), 2)
        cv2.putText(sheet_img, "Multiple computers work together over a network", (40, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 40, 120), 2)
        cv2.putText(sheet_img, "for resource sharing, concurrency and fault tolerance.", (40, 210), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 40, 120), 2)
        ok_enc, enc_buf = cv2.imencode(".jpeg", sheet_img)
        assert ok_enc
        r_up = client.post(
            "/student-answer-sheets",
            headers=admin_hdr,
            data={
                "exam_id": str(exam_id),
                "subject_id": str(subject_id),
                "student_id": str(student_id),
                "file": (io.BytesIO(enc_buf.tobytes()), "synthetic_sheet.jpeg"),
            },
            content_type="multipart/form-data",
        )
        assert r_up.status_code == 201, r_up.get_json()
        sheet_id = r_up.get_json()["id"]

        # Student must NOT be allowed to delete answer sheet
        r_del_stu = client.delete(f"/student-answer-sheets/{sheet_id}", headers=student_hdr)
        assert r_del_stu.status_code == 403

        # 4. Run OCR + Diagram detection
        r_ocr = client.post(f"/student-answer-sheets/{sheet_id}/ocr", headers=admin_hdr)
        assert r_ocr.status_code == 200, r_ocr.get_json()
        ocr_data = r_ocr.get_json()
        assert ocr_data["ocr_status"] == "Completed"
        assert ocr_data["answers_created"] == 1

        # 5. Run AI Evaluation
        r_eval = client.post(f"/evaluate-sheet/{sheet_id}", headers=teacher_hdr)
        assert r_eval.status_code == 200, r_eval.get_json()
        ev_data = r_eval.get_json()
        assert ev_data["evaluated_count"] == 1
        answer_id = ev_data["evaluated"][0]["answer_id"]
        assert ev_data["evaluated"][0]["explanation"]

        # 6. Teacher workspace returns pages, AI concepts, and image file serves cleanly
        r_ws = client.get("/teacher/evaluation-workspace", headers=teacher_hdr)
        assert r_ws.status_code == 200
        ws = r_ws.get_json()
        assert ws["summary"]["total_answers"] >= 1
        ws_ans = next(a for a in ws["answers"] if a["id"] == answer_id)
        assert len(ws_ans["pages"]) >= 1
        page_img_rel = ws_ans["pages"][0]["image_path"]
        r_img = client.get(f"/files/{page_img_rel}", headers=teacher_hdr)
        assert r_img.status_code == 200 and len(r_img.data) > 1000
        r_img.close()

        # 7. Teacher corrects OCR text and triggers AI re-evaluation
        r_corr = client.put(
            f"/teacher/answers/{answer_id}/ocr-correction",
            headers=teacher_hdr,
            json={
                "corrected_text": (
                    "Distributed systems are computing architectures where multiple independent nodes or computers "
                    "communicate and coordinate over a network to achieve a common goal. Key characteristics: "
                    "1. Geographical Distribution: nodes spread across locations communicating via LAN or internet. "
                    "2. Resource Sharing: nodes share CPU, storage, and data efficiently. "
                    "3. Concurrency: multiple nodes perform tasks simultaneously. "
                    "4. Scalability: easy to expand by adding more nodes. "
                    "5. Fault Tolerance: redundancy ensures operation even if nodes fail. "
                    "6. Transparency: internal complexity is hidden from users."
                ),
                "re_evaluate": True,
            },
        )
        assert r_corr.status_code == 200
        new_ai = r_corr.get_json()["evaluation"]["ai_marks"]
        assert new_ai >= 6.0

        # 8. Teacher approves/modifies marks -> protected from AI overwrite
        r_rev = client.put(
            f"/teacher_review/{answer_id}",
            headers=teacher_hdr,
            json={"action": "modify", "teacher_marks": 8.5, "feedback": "Well structured answer."},
        )
        assert r_rev.status_code == 200

        r_reeval = client.post(f"/evaluate-sheet/{sheet_id}", headers=teacher_hdr)
        assert r_reeval.status_code == 200
        assert r_reeval.get_json()["skipped_count"] == 1  # Approved marks preserved!

        # Verify audit trail recorded all events
        r_aud = client.get(f"/teacher/answers/{answer_id}/audit-log", headers=teacher_hdr)
        assert r_aud.status_code == 200
        assert len(r_aud.get_json()["audit_logs"]) >= 3

        # 9. Student dashboard, results, revaluation, admin reports & PDF/Excel export
        assert client.get("/student/dashboard", headers=student_hdr).status_code == 200
        r_sres = client.get("/student/results", headers=student_hdr)
        assert r_sres.status_code == 200 and len(r_sres.get_json()) >= 1

        r_reval_apply = client.post(
            "/revaluation/apply",
            headers=student_hdr,
            json={"exam_id": exam_id, "subject_id": subject_id, "answer_sheet_id": sheet_id, "reason": "Check Q10"},
        )
        assert r_reval_apply.status_code == 201
        req_id = r_reval_apply.get_json()["request_id"]
        assert client.get(f"/teacher/revaluation-requests/{req_id}", headers=teacher_hdr).status_code == 200
        assert client.put(
            f"/teacher/revaluation-requests/{req_id}/complete",
            headers=teacher_hdr,
            json={"revaluation_marks": 9.0, "teacher_feedback": "Updated +0.5"},
        ).status_code == 200

        assert client.post(f"/generate_result/{student_id}/{exam_id}", headers=admin_hdr).status_code == 200
        assert client.get("/admin/dashboard", headers=admin_hdr).status_code == 200
        assert client.get("/admin/evaluation-reports", headers=admin_hdr).status_code == 200
        assert client.get("/student_answers", headers=admin_hdr).status_code == 200
        r_pdf = client.get(f"/student_report_pdf/{student_id}/{exam_id}", headers=admin_hdr)
        assert r_pdf.status_code == 200 and r_pdf.data[:4] == b"%PDF"
        r_pdf.close()
        r_xlsx = client.get(f"/student_report_excel/{student_id}", headers=admin_hdr)
        assert r_xlsx.status_code == 200
        r_xlsx.close()

        # 10. Async background job with synthetic flowchart image (verifies Phase 3+5+7 async)
        flow = np.full((900, 800, 3), 252, dtype=np.uint8)
        cv2.putText(flow, "Q10. Architecture Diagram", (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (10, 10, 10), 2)
        cv2.rectangle(flow, (80, 180), (260, 310), (15, 15, 15), 3)
        cv2.arrowedLine(flow, (260, 245), (380, 245), (15, 15, 15), 3)
        cv2.rectangle(flow, (380, 180), (620, 310), (15, 15, 15), 3)
        ok, buf = cv2.imencode(".png", flow)
        assert ok
        r_up2 = client.post(
            "/student-answer-sheets",
            headers=admin_hdr,
            data={
                "exam_id": str(exam_id),
                "subject_id": str(subject_id),
                "student_id": str(student_id),
                "file": (io.BytesIO(buf.tobytes()), "flowchart.png"),
            },
            content_type="multipart/form-data",
        )
        assert r_up2.status_code == 201
        sheet2_id = r_up2.get_json()["id"]
        r_async = client.post(f"/student-answer-sheets/{sheet2_id}/process-async", headers=admin_hdr)
        assert r_async.status_code == 202
        job_uuid = r_async.get_json()["job_uuid"]
        final_job = None
        for _ in range(180):
            time.sleep(0.5)
            rj = client.get(f"/jobs/{job_uuid}", headers=admin_hdr).get_json()["job"]
            if rj["status"] in ("Completed", "Failed"):
                final_job = rj
                break
        assert final_job and final_job["status"] == "Completed", final_job
        assert final_job["result"]["ocr"]["diagrams_detected"] >= 1
    finally:
        # Clean up test records safely in child-to-parent FK order
        try:
            cur.execute("SELECT id FROM exams WHERE exam_code = %s", (f"EX{tag}",))
            ex_rows = cur.fetchall()
            for ex in ex_rows:
                eid = ex["id"]
                cur.execute(
                    "DELETE ej FROM evaluation_jobs ej INNER JOIN student_answer_sheets sas ON ej.answer_sheet_id = sas.id WHERE sas.exam_id = %s",
                    (eid,),
                )
                cur.execute(
                    "DELETE sa FROM student_answers sa INNER JOIN questions q ON sa.question_id = q.id WHERE q.exam_id = %s",
                    (eid,),
                )
                cur.execute("DELETE FROM revaluation_requests WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM question_papers WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM questions WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM student_answer_sheets WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM results WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM exam_subjects WHERE exam_id = %s", (eid,))
                cur.execute("DELETE FROM exams WHERE id = %s", (eid,))
            cur.execute("DELETE FROM subjects WHERE subject_code = %s", (f"SUB{tag}",))
            cur.execute("DELETE FROM teachers WHERE teacher_id = %s", (f"T{tag}",))
            cur.execute("DELETE FROM users WHERE email LIKE %s", (f"%_{tag}@test.local",))
            cur.execute("DELETE FROM departments WHERE code = %s", (f"D{tag}",))
            conn.commit()
        finally:
            cur.close()
            conn.close()


def test_curated_grading_accuracy_vs_baseline():
    """Compare Baseline cosine-only vs Upgraded Hybrid Grader on a 10-case teacher-scored benchmark."""
    ds_q = "Explain Distributed Systems and their key characteristics."
    ds_m = (
        "A distributed system connects multiple independent computers over a network to work together. "
        "1. Geographical Distribution: nodes at different locations. "
        "2. Resource Sharing: share CPU, storage, data. "
        "3. Concurrency: parallel task execution. "
        "4. Scalability: add nodes to grow. "
        "5. Fault Tolerance: stay operational on node failure. "
        "6. Transparency: hide internal complexity."
    )
    apps_q = "Explain applications of computers in different fields."
    apps_m = (
        "1. Education: e-learning and research. "
        "2. Business: accounting and ERP. "
        "3. Healthcare: diagnostics and patient records. "
        "4. Banking: online transactions and ATMs. "
        "5. Communication: email and video conferencing."
    )
    math_q = "What is the time and space complexity of binary search?"
    math_m = "Time complexity is O(log n) and space complexity is O(1)."

    benchmark = [
        # (name, q, model, student, max_marks, teacher_gold_marks)
        ("Exact DS", ds_q, ds_m, ds_m, 10.0, 10.0),
        ("Paraphrased DS", ds_q, ds_m, "Autonomous networked computers cooperate across locations, share compute and disk resources, run tasks concurrently, scale with extra machines, tolerate failures via replication, and hide system internals.", 10.0, 8.5),
        ("Partial Apps (3/5 + alt)", apps_q, apps_m, "Computers are used in education for online learning, in banking for digital payments, and in social media to connect people globally.", 5.0, 3.0),
        ("Very brief DS", ds_q, ds_m, "Multiple computers connected over a network.", 10.0, 2.5),
        ("Negated DS", ds_q, ds_m, "A distributed system runs on a single isolated computer with no network communication, no concurrency, and zero fault tolerance.", 10.0, 0.5),
        ("Keyword stuffing DS", ds_q, ds_m, "distributed systems nodes network concurrency scalability fault tolerance transparency resource sharing", 10.0, 1.5),
        ("Irrelevant DS", ds_q, ds_m, "Photosynthesis converts sunlight into glucose in plant chloroplasts.", 10.0, 0.0),
        ("Empty DS", ds_q, ds_m, "", 10.0, 0.0),
        ("Right Math", math_q, math_m, "Binary search has O(log n) time and O(1) space complexity.", 5.0, 5.0),
        ("Wrong Math", math_q, math_m, "Binary search has O(n^2) time and O(n) space complexity.", 5.0, 0.0),
    ]

    base_errs = []
    up_errs = []
    base_agree = 0
    up_agree = 0

    print("\n--- CURATED BENCHMARK: BASELINE COSINE VS UPGRADED HYBRID GRADER ---")
    for name, q, m, s, mm, gold in benchmark:
        sim = max(0.0, min(1.0, calculate_similarity(m, s))) if s else 0.0
        base_marks = round(sim * mm, 2)
        up_res = evaluate_answer_semantically(q, m, s, mm)
        up_marks = up_res["ai_suggested_marks"]

        # Normalize errors to 10-point scale for fair MAE/RMSE comparison
        scale = 10.0 / mm
        be = abs(base_marks - gold) * scale
        ue = abs(up_marks - gold) * scale
        base_errs.append(be)
        up_errs.append(ue)
        if be <= 1.5:
            base_agree += 1
        if ue <= 1.5:
            up_agree += 1
        print(f"  [{name:22s}] gold={gold:4.1f}/{mm:.0f} | baseline={base_marks:5.2f} | upgraded={up_marks:5.2f}")

    base_mae = sum(base_errs) / len(base_errs)
    up_mae = sum(up_errs) / len(up_errs)
    base_rmse = math.sqrt(sum(e * e for e in base_errs) / len(base_errs))
    up_rmse = math.sqrt(sum(e * e for e in up_errs) / len(up_errs))
    print(f"Normalized (0-10) MAE : baseline={base_mae:.2f} -> upgraded={up_mae:.2f}")
    print(f"Normalized (0-10) RMSE: baseline={base_rmse:.2f} -> upgraded={up_rmse:.2f}")
    print(f"Agreement (within 1.5/10): baseline={base_agree}/10 -> upgraded={up_agree}/10")

    assert up_mae < base_mae
    assert up_rmse < base_rmse
    assert up_mae <= 1.0
