import os
import json
import uuid
import hashlib
import datetime
from functools import wraps
from werkzeug.utils import secure_filename
import bcrypt
import re
import jwt
import pytesseract
import pymupdf as fitz
from PIL import Image, ImageOps, ImageEnhance, ImageFilter
import cv2
import numpy as np
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

from config import Config
from database import get_connection
from ai_engine import calculate_similarity
from validators import (
    validate_name,
    validate_email,
    validate_password,
    validate_code,
    validate_marks,
    validate_id,
    validate_file_signature,
)
from ocr import (
    extract_document,
    extract_numbered_items as _ocr_extract_numbered_items,
    extract_max_marks_and_criteria,
)
from grading import evaluate_answer_semantically
from pipeline import (
    APPROVED_STATUSES,
    resolve_teacher_profile_id,
    log_mark_audit,
    run_sheet_ocr_and_diagrams,
    run_sheet_evaluation_pipeline,
    evaluate_single_answer_record,
)
from routes_v2 import init_v2_routes

REPORT_FOLDER = Config.REPORT_FOLDER
os.makedirs(REPORT_FOLDER, exist_ok=True)
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from openpyxl import Workbook


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get("Authorization")
        if not token:
            return jsonify({"success": False, "message": "Token is missing"}), 401
        try:
            if token.startswith("Bearer "):
                token = token.split(" ")[1]
            data = jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
            request.user_id = data["user_id"]
            request.role = data["role"]
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "message": "Token expired"}), 401
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 401
        return f(*args, **kwargs)
    return decorated


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if request.role not in allowed_roles:
                return jsonify({"success": False, "message": "Access Denied"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


def ai_evaluate_answer(student_answer, model_answer, max_marks, question_text=""):
    """
    Evaluate a student answer using the hybrid semantic + rubric evaluator.
    Returns: (similarity_score, ai_marks)
    """
    res = evaluate_answer_semantically(
        question_text=question_text,
        model_answer=str(model_answer or ""),
        student_answer=str(student_answer or ""),
        max_marks=float(max_marks or 0),
    )
    return float(res.get("similarity", 0.0)), float(res.get("ai_suggested_marks", 0.0))


# Initialize Flask app
app = Flask(__name__)
BASE_DIR = Config.BASE_DIR

app.config["QUESTION_PAPER_UPLOAD_FOLDER"] = Config.QUESTION_PAPER_UPLOAD_FOLDER
os.makedirs(app.config["QUESTION_PAPER_UPLOAD_FOLDER"], exist_ok=True)
ALLOWED_QUESTION_PAPER_EXTENSIONS = {"pdf", "doc", "docx"}

app.config["SECRET_KEY"] = Config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH
CORS(
    app,
    resources={r"/*": {"origins": Config.CORS_ORIGINS}},
    supports_credentials=True,
)

UPLOAD_FOLDER = Config.UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

init_v2_routes(app, token_required, role_required)

@app.route("/register", methods=["POST"])
def register():

    conn = None
    cursor = None

    try:
        data = request.get_json(silent=True) or {}

        # =====================================================
        # BASIC DATA
        # =====================================================

        full_name = str(data.get("full_name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        role = str(data.get("role", "")).strip().lower()

        # =====================================================
        # BASIC VALIDATION
        # =====================================================

        if not full_name:
            return jsonify({
                "success": False,
                "message": "Full name is required"
            }), 400

        if not validate_name(full_name):
            return jsonify({
                "success": False,
                "message": "Invalid name"
            }), 400

        if not email or not validate_email(email):
            return jsonify({
                "success": False,
                "message": "Invalid email"
            }), 400

        if not validate_password(password):
            return jsonify({
                "success": False,
                "message": "Password must contain at least 6 characters"
            }), 400

        # Public registration only allows student or teacher; admin requires an existing admin token
        if role not in ("student", "teacher", "admin"):
            return jsonify({
                "success": False,
                "message": "Invalid registration role"
            }), 400
        if role == "admin":
            auth_hdr = request.headers.get("Authorization", "")
            is_admin = False
            if auth_hdr:
                try:
                    tok = auth_hdr.split(" ", 1)[1] if auth_hdr.startswith("Bearer ") else auth_hdr
                    decoded = jwt.decode(tok, app.config["SECRET_KEY"], algorithms=["HS256"])
                    is_admin = decoded.get("role") == "admin"
                except Exception:
                    is_admin = False
            if not is_admin:
                return jsonify({
                    "success": False,
                    "message": "Admin self-registration is disabled"
                }), 403

        # =====================================================
        # ROLE-SPECIFIC DATA
        # =====================================================

        department_id = data.get("department_id")
        phone = data.get("phone")

        # Student fields
        usn = str(data.get("usn", "")).strip() or None
        semester = data.get("semester")
        section = str(data.get("section", "")).strip() or None
        admission_year = data.get("admission_year")
        parent_name = str(data.get("parent_name", "")).strip() or None
        parent_phone = str(data.get("parent_phone", "")).strip() or None

        # Teacher fields
        teacher_id = str(data.get("teacher_id", "")).strip() or None
        designation = str(data.get("designation", "")).strip() or None
        experience = data.get("experience")

        # =====================================================
        # CONNECTION
        # =====================================================

        conn = get_connection()
        cursor = conn.cursor()

        # =====================================================
        # CHECK EMAIL IN USERS
        # =====================================================

        cursor.execute("""
            SELECT id
            FROM users
            WHERE email = %s
            LIMIT 1
        """, (email,))

        if cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Email already registered"
            }), 409

        # =====================================================
        # CHECK DEPARTMENT
        # =====================================================

        if role in ("student", "teacher"):

            if not department_id:
                return jsonify({
                    "success": False,
                    "message": "Department is required"
                }), 400

            cursor.execute("""
                SELECT id
                FROM departments
                WHERE id = %s
                LIMIT 1
            """, (department_id,))

            if not cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "Department not found"
                }), 404

        # =====================================================
        # STUDENT VALIDATION
        # =====================================================

        if role == "student":

            if not usn:
                return jsonify({
                    "success": False,
                    "message": "USN is required"
                }), 400

            cursor.execute("""
                SELECT id
                FROM users
                WHERE usn = %s
                LIMIT 1
            """, (usn,))

            if cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "USN already registered"
                }), 409

        # =====================================================
        # TEACHER VALIDATION
        # =====================================================

        if role == "teacher":

            if not teacher_id:
                return jsonify({
                    "success": False,
                    "message": "Teacher ID is required"
                }), 400

            cursor.execute("""
                SELECT id
                FROM teachers
                WHERE teacher_id = %s
                LIMIT 1
            """, (teacher_id,))

            if cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "Teacher ID already exists"
                }), 409

            cursor.execute("""
                SELECT id
                FROM teachers
                WHERE email = %s
                LIMIT 1
            """, (email,))

            if cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "Teacher email already exists"
                }), 409

        # =====================================================
        # HASH PASSWORD
        # =====================================================

        hashed_password = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        # =====================================================
        # CREATE USERS RECORD
        # =====================================================

        cursor.execute("""
            INSERT INTO users
            (
                full_name,
                email,
                password,
                role,
                department_id,
                phone,
                usn,
                semester,
                section,
                admission_year,
                parent_name,
                parent_phone,
                status
            )
            VALUES
            (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s
            )
        """, (
            full_name,
            email,
            hashed_password,
            role,
            department_id if role in ("student", "teacher") else None,
            phone,
            usn if role == "student" else None,
            semester if role == "student" else None,
            section if role == "student" else None,
            admission_year if role == "student" else None,
            parent_name if role == "student" else None,
            parent_phone if role == "student" else None,
            "Active"
        ))

        user_id = cursor.lastrowid

        # =====================================================
        # CREATE TEACHER PROFILE
        # =====================================================

        if role == "teacher":

            cursor.execute("""
                INSERT INTO teachers
                (
                    teacher_id,
                    full_name,
                    email,
                    phone,
                    department_id,
                    designation,
                    experience,
                    status
                )
                VALUES
                (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
            """, (
                teacher_id,
                full_name,
                email,
                phone,
                department_id,
                designation,
                experience,
                "Active"
            ))

            teacher_profile_id = cursor.lastrowid

        else:
            teacher_profile_id = None

        # =====================================================
        # COMMIT EVERYTHING
        # =====================================================

        conn.commit()

        # =====================================================
        # RESPONSE
        # =====================================================

        response = {
            "success": True,
            "message": f"{role.capitalize()} registered successfully",
            "user_id": user_id,
            "role": role
        }

        if role == "teacher":
            response["teacher_id"] = teacher_id
            response["teacher_profile_id"] = teacher_profile_id

        return jsonify(response), 201

    except Exception as e:

        if conn:
            conn.rollback()

        print("REGISTER ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Registration failed",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/login", methods=["POST"])
def login():

    try:
        data = request.get_json()

        email = data["email"].strip().lower()
        password = data["password"]

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM users WHERE email=%s",
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if not user:
            return jsonify({
                "success": False,
                "message": "Invalid Email or Password"
            }), 401

        if not bcrypt.checkpw(
            password.encode("utf-8"),
            user["password"].encode("utf-8")
        ):
            return jsonify({
                "success": False,
                "message": "Invalid Email or Password"
            }), 401

        token = jwt.encode(
            {
            "user_id": user["id"],
            "role": user["role"],
            "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=8)
            },
            app.config["SECRET_KEY"],
            algorithm="HS256"
            )

        return jsonify({
            "success": True,
            "message": "Login Successful",
            "token":    token,
            "user": {
                 "id": user["id"],
                 "full_name": user["full_name"],
                 "email": user["email"],
                 "role": user["role"],
                 "department_id": user["department_id"]
                    }
            })
    except Exception as e:
        print("LOGIN ERROR:", repr(e))
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route('/forgot-password', methods=['POST', 'OPTIONS'])
def forgot_password():
    return jsonify({
        "success": True,
        "message": "Forgot password route is working"
    }), 200

@app.route("/departments", methods=["GET"])
@token_required
@role_required("admin")
def get_departments():

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM departments")

    departments = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify(departments)

@app.route("/departments", methods=["POST"])
@token_required
@role_required("admin")
def add_department():

    try:
        data = request.get_json()

        if not validate_name(data["name"]):
            return jsonify({
        "success": False,
        "message": "Invalid Department Name"
         }), 400

        if not validate_code(data["code"]):
            return jsonify({
        "success": False,
        "message": "Invalid Department Code"
        }), 400

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO departments(code,name,hod,description)
            VALUES(%s,%s,%s,%s)
        """,(
            data["code"],
            data["name"],
            data["hod"],
            data["description"]
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success":True,
            "message":"Department Added Successfully"
        })

    except Exception as e:
        return jsonify({
            "success":False,
            "error":str(e)
        }),500

@app.route("/departments/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_department(id):

    try:

        data = request.get_json()

        if not validate_name(data["name"]):
            return jsonify({
                "success": False,
                "message": "Invalid Department Name"
            }), 400

        if not validate_code(data["code"]):
            return jsonify({
                "success": False,
                "message": "Invalid Department Code"
            }), 400

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE departments
            SET
                code=%s,
                name=%s,
                hod=%s,
                description=%s
            WHERE id=%s
        """, (
            data["code"],
            data["name"],
            data["hod"],
            data["description"],
            id
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Department Updated Successfully"
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/departments/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_department(id):

    try:

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM departments WHERE id=%s",
            (id,)
        )

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Department Deleted Successfully"
        })

    except Exception as e:

        if "1451" in str(e):
            return jsonify({
                "success": False,
                "message": "Department cannot be deleted because it is assigned to one or more subjects."
            }), 400

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/teachers", methods=["GET"])
@token_required
@role_required("admin")
def get_teachers():

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                t.id,
                t.teacher_id,
                t.full_name,
                t.email,
                t.phone,
                t.department_id,
                d.name AS department,
                t.designation,
                t.experience,
                t.status,

                GROUP_CONCAT(
                    s.subject_name
                    ORDER BY s.subject_name
                    SEPARATOR ', '
                ) AS subject_name

            FROM teachers t

            LEFT JOIN departments d
                ON t.department_id = d.id

            LEFT JOIN subjects s
                ON s.teacher_id = t.id

            GROUP BY
                t.id,
                t.teacher_id,
                t.full_name,
                t.email,
                t.phone,
                t.department_id,
                d.name,
                t.designation,
                t.experience,
                t.status

            ORDER BY t.full_name
        """)

        teachers = cursor.fetchall()

        cursor.close()
        conn.close()

        return jsonify(teachers)

    except Exception as e:

        print("GET TEACHERS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load teachers",
            "error": str(e)
        }), 500


@app.route("/teachers", methods=["POST"])
@token_required
@role_required("admin")
def add_teacher():

    try:

        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "message": "No data received"
            }), 400

        full_name = data.get("full_name", "").strip()
        email = data.get("email", "").strip().lower()

        if not full_name:
            return jsonify({
                "success": False,
                "message": "Teacher name is required"
            }), 400

        if not email:
            return jsonify({
                "success": False,
                "message": "Email is required"
            }), 400

        conn = get_connection()
        cursor = conn.cursor()

        # Check department
        cursor.execute(
            "SELECT id FROM departments WHERE id=%s",
            (data.get("department_id"),)
        )

        if not cursor.fetchone():
            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Department not found"
            }), 404

        # Check email
        cursor.execute(
            "SELECT id FROM teachers WHERE email=%s",
            (email,)
        )

        if cursor.fetchone():
            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Email already exists"
            }), 409

        # Check teacher ID
        teacher_id = data.get("teacher_id")

        if teacher_id:

            cursor.execute(
                "SELECT id FROM teachers WHERE teacher_id=%s",
                (teacher_id,)
            )

            if cursor.fetchone():

                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Teacher ID already exists"
                }), 409

        cursor.execute("""
            INSERT INTO teachers
            (
                teacher_id,
                full_name,
                email,
                phone,
                department_id,
                designation,
                experience,
                status
            )
            VALUES
            (
                %s,%s,%s,%s,%s,%s,%s,%s
            )
        """, (
            teacher_id,
            full_name,
            email,
            data.get("phone"),
            data.get("department_id"),
            data.get("designation"),
            data.get("experience"),
            data.get("status", "Active")
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Teacher Added Successfully"
        })

    except Exception as e:

        print("ADD TEACHER ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to add teacher",
            "error": str(e)
        }), 500


@app.route("/teachers/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_teacher(id):

    try:

        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor()

        # Check teacher exists
        cursor.execute(
            "SELECT id FROM teachers WHERE id=%s",
            (id,)
        )

        if not cursor.fetchone():

            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Teacher not found"
            }), 404

        # Check duplicate teacher ID
        if data.get("teacher_id"):

            cursor.execute("""
                SELECT id
                FROM teachers
                WHERE teacher_id=%s
                AND id<>%s
            """, (
                data.get("teacher_id"),
                id
            ))

            if cursor.fetchone():

                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Teacher ID already exists"
                }), 409

        # Check duplicate email
        if data.get("email"):

            cursor.execute("""
                SELECT id
                FROM teachers
                WHERE email=%s
                AND id<>%s
            """, (
                data.get("email").strip().lower(),
                id
            ))

            if cursor.fetchone():

                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Email already exists"
                }), 409

        cursor.execute("""
            UPDATE teachers
            SET
                teacher_id=%s,
                full_name=%s,
                email=%s,
                phone=%s,
                department_id=%s,
                designation=%s,
                experience=%s,
                status=%s

            WHERE id=%s
        """, (
            data.get("teacher_id"),
            data.get("full_name"),
            data.get("email", "").strip().lower(),
            data.get("phone"),
            data.get("department_id"),
            data.get("designation"),
            data.get("experience"),
            data.get("status", "Active"),
            id
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Teacher Updated Successfully"
        })

    except Exception as e:

        print("UPDATE TEACHER ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to update teacher",
            "error": str(e)
        }), 500


@app.route("/teachers/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_teacher(id):

    try:
        conn = get_connection()
        cursor = conn.cursor()

        # Delete teacher profile first
        cursor.execute(
            "DELETE FROM teachers WHERE id=%s",
            (id,)
        )

        # Delete login user
        cursor.execute("""
            DELETE FROM users
            WHERE id=%s
            AND role='teacher'
        """, (id,))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Teacher Deleted Successfully"
        })

    except Exception as e:

        if "1451" in str(e):
            return jsonify({
                "success": False,
                "message": "Teacher cannot be deleted because records are linked to this teacher."
            }), 400

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/students", methods=["GET"])
@token_required
@role_required("admin")
def get_students():

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                u.id,
                u.usn,
                u.full_name,
                u.email,
                u.phone,
                u.department_id,
                d.name AS department,
                u.semester,
                u.section,
                u.admission_year,
                u.parent_name,
                u.parent_phone,
                u.status
            FROM users u
            LEFT JOIN departments d
                ON u.department_id = d.id
            WHERE u.role = 'student'
            ORDER BY u.full_name
        """)

        students = cursor.fetchall()

        cursor.close()
        conn.close()

        return jsonify(students)

    except Exception as e:

        print("GET STUDENTS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500
    
@app.route("/students", methods=["POST"])
@token_required
@role_required("admin")
def add_student():

    try:
        data = request.get_json()

        if not validate_name(data["full_name"]):
            return jsonify({
                "success": False,
                "message": "Invalid Student Name"
            }), 400

        if not validate_email(data["email"]):
            return jsonify({
                "success": False,
                "message": "Invalid Email"
            }), 400

        conn = get_connection()
        cursor = conn.cursor()

        # Check department
        cursor.execute(
            "SELECT id FROM departments WHERE id=%s",
            (data["department_id"],)
        )

        if not cursor.fetchone():
            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Department not found"
            }), 404

        # Check email
        cursor.execute(
            "SELECT id FROM users WHERE email=%s",
            (data["email"].strip().lower(),)
        )

        if cursor.fetchone():
            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Email already exists"
            }), 409

        # Check USN
        if data.get("usn"):
            cursor.execute(
                "SELECT id FROM users WHERE usn=%s",
                (data["usn"].strip(),)
            )

            if cursor.fetchone():
                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "USN already exists"
                }), 409

        # Hash password
        hashed_password = bcrypt.hashpw(
            data["password"].encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        # Insert student
        cursor.execute("""
            INSERT INTO users
            (
                usn,
                full_name,
                email,
                phone,
                password,
                role,
                department_id,
                semester,
                section,
                admission_year,
                parent_name,
                parent_phone,
                status
            )
            VALUES
            (
                %s,%s,%s,%s,%s,'student',%s,
                %s,%s,%s,%s,%s,%s
            )
        """, (
            data.get("usn"),
            data["full_name"].strip(),
            data["email"].strip().lower(),
            data.get("phone"),
            hashed_password,
            data["department_id"],
            data.get("semester"),
            data.get("section"),
            data.get("admission_year"),
            data.get("parent_name"),
            data.get("parent_phone"),
            data.get("status", "Active")
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Student Added Successfully"
        })

    except Exception as e:

        print("ADD STUDENT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/students/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_student(id):

    try:
        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE users
            SET
                usn=%s,
                full_name=%s,
                email=%s,
                phone=%s,
                department_id=%s,
                semester=%s,
                section=%s,
                admission_year=%s,
                parent_name=%s,
                parent_phone=%s,
                status=%s
            WHERE
                id=%s
                AND role='student'
        """, (
            data.get("usn"),
            data["full_name"],
            data["email"].strip().lower(),
            data.get("phone"),
            data["department_id"],
            data.get("semester"),
            data.get("section"),
            data.get("admission_year"),
            data.get("parent_name"),
            data.get("parent_phone"),
            data.get("status", "Active"),
            id
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Student Updated Successfully"
        })

    except Exception as e:

        print("UPDATE STUDENT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500
    
@app.route("/students/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_student(id):

    try:

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM users
            WHERE
                id=%s
                AND role='student'
        """, (id,))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Student Deleted Successfully"
        })

    except Exception as e:

        if "1451" in str(e):
            return jsonify({
                "success": False,
                "message": "Student cannot be deleted because records are linked to this student."
            }), 400

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500    

@app.route("/subjects", methods=["GET"])
@token_required
@role_required("admin")
def get_subjects():

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                s.id,
                s.subject_code,
                s.subject_name,
                s.semester,
                s.credits,
                s.teacher_id,
                t.full_name AS teacher_name,
                s.type,
                s.status,
                s.department_id,
                d.name AS department
            FROM subjects s
            LEFT JOIN departments d
                ON s.department_id = d.id
            LEFT JOIN teachers t
                ON s.teacher_id = t.id
            ORDER BY s.subject_name
        """)

        subjects = cursor.fetchall()

        cursor.close()
        conn.close()

        return jsonify(subjects)

    except Exception as e:

        print("GET SUBJECTS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route("/subjects", methods=["POST"])
@token_required
@role_required("admin")
def add_subject():

    try:
        data = request.get_json()

        print("ADD SUBJECT DATA:", data)

        conn = get_connection()
        cursor = conn.cursor()

        # Check department
        cursor.execute(
            "SELECT id FROM departments WHERE id=%s",
            (data["department_id"],)
        )

        if not cursor.fetchone():
            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Department not found"
            }), 404

        # Check teacher
        teacher_id = data.get("teacher_id")

        if teacher_id not in [None, ""]:
            teacher_id = int(teacher_id)

            cursor.execute(
                "SELECT id FROM teachers WHERE id=%s",
                (teacher_id,)
            )

            teacher = cursor.fetchone()

            if not teacher:
                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Teacher not found"
                }), 404
        else:
            teacher_id = None

        # Insert subject
        cursor.execute("""
            INSERT INTO subjects
            (
                subject_code,
                subject_name,
                semester,
                department_id,
                credits,
                teacher_id,
                type,
                status
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """, (
            data["subject_code"].strip(),
            data["subject_name"].strip(),
            data.get("semester"),
            data["department_id"],
            data.get("credits"),
            teacher_id,
            data.get("type", "Theory"),
            data.get("status", "Active")
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Subject Added Successfully"
        })

    except Exception as e:

        print("ADD SUBJECT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": str(e)
        }), 500


@app.route("/subjects/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_subject(id):

    try:
        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor()

        # Check department
        cursor.execute(
            "SELECT id FROM departments WHERE id=%s",
            (data["department_id"],)
        )

        if not cursor.fetchone():

            cursor.close()
            conn.close()

            return jsonify({
                "success": False,
                "message": "Department not found"
            }), 404

        # Check teacher
        teacher_id = data.get("teacher_id")

        if teacher_id not in [None, ""]:
            teacher_id = int(teacher_id)

            cursor.execute(
                "SELECT id FROM teachers WHERE id=%s",
                (teacher_id,)
            )

            if not cursor.fetchone():
                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Teacher not found"
                }), 404
        else:
            teacher_id = None

            if not cursor.fetchone():

                cursor.close()
                conn.close()

                return jsonify({
                    "success": False,
                    "message": "Teacher not found"
                }), 404

        # Update subject
        cursor.execute("""
            UPDATE subjects
            SET
                subject_code=%s,
                subject_name=%s,
                semester=%s,
                credits=%s,
                teacher_id=%s,
                type=%s,
                status=%s,
                department_id=%s
            WHERE id=%s
        """, (
            data["subject_code"].strip(),
            data["subject_name"].strip(),
            data.get("semester"),
            data.get("credits"),
            data.get("teacher_id"),
            data.get("type", "Theory"),
            data.get("status", "Active"),
            data["department_id"],
            id
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Subject Updated Successfully"
        })

    except Exception as e:

        print("UPDATE SUBJECT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route("/subjects/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_subject(id):

    try:

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM subjects WHERE id=%s",
            (id,)
        )

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Subject Deleted Successfully"
        })

    except Exception as e:

        if "1451" in str(e):
            return jsonify({
                "success": False,
                "message": "Subject cannot be deleted because it is linked to exams."
            }), 400

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route("/exams", methods=["GET"])
@token_required
@role_required("admin")
def get_exams():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                e.id,
                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,

                e.department_id,
                d.name AS department,

                e.total_marks AS totalMarks,
                e.pass_marks AS passMarks,

                e.status,
                e.created_by,
                e.created_at

            FROM exams e

            LEFT JOIN departments d
                ON e.department_id = d.id

            ORDER BY e.id DESC
        """)

        exams = cursor.fetchall()

        return jsonify(exams), 200

    except Exception as e:

        print("GET /exams ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load exams",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams/<int:exam_id>/subjects", methods=["GET"])
@token_required
@role_required("admin")
def get_exam_subjects(exam_id):

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                es.id,
                es.exam_id,
                es.subject_id,

                s.subject_code,
                s.subject_name,
                s.semester,
                s.credits,

                es.teacher_id,
                t.full_name AS teacher,

                DATE_FORMAT(es.exam_date, '%Y-%m-%d') AS date,

                TIME_FORMAT(es.start_time, '%H:%i') AS startTime,

                TIME_FORMAT(es.end_time, '%H:%i') AS endTime,

                qp.id AS question_paper_id,

                CASE
                    WHEN qp.id IS NOT NULL
                    THEN 'Added'
                    ELSE 'Not Added'
                END AS question_paper_status

            FROM exam_subjects es

            INNER JOIN subjects s
                ON es.subject_id = s.id

            LEFT JOIN teachers t
                ON es.teacher_id = t.id

            LEFT JOIN question_papers qp
                ON qp.exam_id = es.exam_id
                AND qp.subject_id = es.subject_id

            WHERE es.exam_id = %s

            ORDER BY s.subject_name
        """, (exam_id,))

        subjects = cursor.fetchall()

        # Make absolutely sure all values are JSON serializable
        for subject in subjects:

            if subject.get("date"):
                subject["date"] = str(subject["date"])

            if subject.get("startTime"):
                subject["startTime"] = str(subject["startTime"])

            if subject.get("endTime"):
                subject["endTime"] = str(subject["endTime"])

        return jsonify(subjects), 200

    except Exception as e:

        print("GET EXAM SUBJECTS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load exam subjects",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams/<int:exam_id>/subjects", methods=["POST"])
@token_required
@role_required("admin")
def add_exam_subject(exam_id):

    conn = None
    cursor = None

    try:

        data = request.get_json()

        subject_id = data.get("subject_id")
        teacher_id = data.get("teacher_id")
        exam_date = data.get("exam_date")
        start_time = data.get("start_time")
        end_time = data.get("end_time")

        if not subject_id:
            return jsonify({
                "success": False,
                "message": "Subject is required"
            }), 400

        if not teacher_id:
            return jsonify({
                "success": False,
                "message": "Teacher is required"
            }), 400

        if not exam_date:
            return jsonify({
                "success": False,
                "message": "Exam date is required"
            }), 400

        if not start_time:
            return jsonify({
                "success": False,
                "message": "Start time is required"
            }), 400

        if not end_time:
            return jsonify({
                "success": False,
                "message": "End time is required"
            }), 400

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ==========================================
        # CHECK EXAM
        # ==========================================

        cursor.execute("""
            SELECT id
            FROM exams
            WHERE id=%s
        """, (exam_id,))

        exam = cursor.fetchone()

        if not exam:

            return jsonify({
                "success": False,
                "message": "Exam not found"
            }), 404

        # ==========================================
        # CHECK SUBJECT
        # ==========================================

        cursor.execute("""
            SELECT
                id,
                subject_code,
                subject_name,
                semester,
                department_id
            FROM subjects
            WHERE id=%s
        """, (subject_id,))

        subject = cursor.fetchone()

        if not subject:

            return jsonify({
                "success": False,
                "message": "Subject not found"
            }), 404

        # ==========================================
        # CHECK TEACHER
        # ==========================================

        cursor.execute("""
            SELECT id, full_name
            FROM teachers
            WHERE id=%s
        """, (teacher_id,))

        teacher = cursor.fetchone()

        if not teacher:

            return jsonify({
                "success": False,
                "message": "Teacher not found"
            }), 404

        # ==========================================
        # CHECK DUPLICATE
        # ==========================================

        cursor.execute("""
            SELECT id
            FROM exam_subjects
            WHERE exam_id=%s
              AND subject_id=%s
        """, (
            exam_id,
            subject_id
        ))

        existing = cursor.fetchone()

        if existing:

            return jsonify({
                "success": False,
                "message": "Subject is already added to this exam"
            }), 409

        # ==========================================
        # ADD SUBJECT
        # ==========================================

        cursor.execute("""
            INSERT INTO exam_subjects
            (
                exam_id,
                subject_id,
                teacher_id,
                exam_date,
                start_time,
                end_time
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """, (
            exam_id,
            subject_id,
            teacher_id,
            exam_date,
            start_time,
            end_time
        ))

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Subject added to exam successfully",
            "exam_id": exam_id,
            "subject_id": subject_id,
            "teacher_id": teacher_id,
            "exam_date": exam_date,
            "start_time": start_time,
            "end_time": end_time
        }), 201

    except Exception as e:

        if conn:
            conn.rollback()

        print("ADD EXAM SUBJECT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to add subject to exam",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams/<int:exam_id>/subjects/<int:subject_id>", methods=["DELETE"])
@token_required
@role_required("admin")
def remove_exam_subject(exam_id, subject_id):

    conn = None
    cursor = None

    try:

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM exam_subjects
            WHERE exam_id=%s
              AND subject_id=%s
        """, (
            exam_id,
            subject_id
        ))

        deleted = cursor.rowcount

        conn.commit()

        if deleted == 0:

            return jsonify({
                "success": False,
                "message": "Subject is not assigned to this exam"
            }), 404

        return jsonify({
            "success": True,
            "message": "Subject removed from exam successfully"
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print("REMOVE EXAM SUBJECT ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to remove subject from exam",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams", methods=["POST"])
@token_required
@role_required("admin")
def add_exam():

    conn = None
    cursor = None

    try:

        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO exams
            (
                exam_code,
                exam_name,
                exam_type,
                semester,
                department_id,
                total_marks,
                pass_marks,
                status,
                created_by
            )
            VALUES
            (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )
        """, (
            data["exam_code"],
            data["exam_name"],
            data.get("exam_type", "Theory"),
            data["semester"],
            data.get("department_id"),
            data["total_marks"],
            data.get("pass_marks"),
            data.get("status", "Upcoming"),
            request.user_id
        ))

        conn.commit()

        exam_id = cursor.lastrowid

        return jsonify({
            "success": True,
            "message": "Exam Added Successfully",
            "exam_id": exam_id
        }), 201

    except Exception as e:

        if conn:
            conn.rollback()

        print("POST /exams ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to add exam",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_exam(id):

    conn = None
    cursor = None

    try:

        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE exams
            SET
                exam_code=%s,
                exam_name=%s,
                exam_type=%s,
                semester=%s,
                department_id=%s,
                total_marks=%s,
                pass_marks=%s,
                status=%s
            WHERE id=%s
        """, (
            data["exam_code"],
            data["exam_name"],
            data.get("exam_type", "Theory"),
            data["semester"],
            data.get("department_id"),
            data["total_marks"],
            data.get("pass_marks"),
            data.get("status", "Upcoming"),
            id
        ))

        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({
                "success": False,
                "message": "Exam not found"
            }), 404

        return jsonify({
            "success": True,
            "message": "Exam Updated Successfully"
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print("PUT /exams ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to update exam",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/exams/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_exam(id):

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor()

        # =====================================================
        # CHECK EXAM EXISTS
        # =====================================================

        cursor.execute(
            "SELECT id FROM exams WHERE id=%s",
            (id,)
        )

        exam = cursor.fetchone()

        if not exam:
            return jsonify({
                "success": False,
                "message": "Exam not found"
            }), 404

        # =====================================================
        # 1. DELETE STUDENT ANSWERS
        #    They depend on questions
        # =====================================================

        cursor.execute("""
            DELETE sa
            FROM student_answers sa
            INNER JOIN questions q
                ON sa.question_id = q.id
            WHERE q.exam_id = %s
        """, (id,))

        deleted_answers = cursor.rowcount

        # =====================================================
        # 2. DELETE QUESTIONS
        # =====================================================

        cursor.execute("""
            DELETE FROM questions
            WHERE exam_id = %s
        """, (id,))

        deleted_questions = cursor.rowcount

        # =====================================================
        # 3. DELETE QUESTION PAPERS
        # =====================================================

        cursor.execute("""
            DELETE FROM question_papers
            WHERE exam_id = %s
        """, (id,))

        deleted_question_papers = cursor.rowcount

        # =====================================================
        # 4. DELETE STUDENT ANSWER SHEETS
        # =====================================================

        cursor.execute("""
            DELETE FROM student_answer_sheets
            WHERE exam_id = %s
        """, (id,))

        deleted_answer_sheets = cursor.rowcount

        # =====================================================
        # 5. DELETE RESULTS
        # =====================================================

        cursor.execute("""
            DELETE FROM results
            WHERE exam_id = %s
        """, (id,))

        deleted_results = cursor.rowcount

        # =====================================================
        # 6. DELETE EXAM
        # =====================================================

        cursor.execute("""
            DELETE FROM exams
            WHERE id = %s
        """, (id,))

        deleted_exam = cursor.rowcount

        # =====================================================
        # COMMIT
        # =====================================================

        conn.commit()

        print("===================================")
        print("EXAM DELETE SUCCESS")
        print("Exam ID:", id)
        print("Student answers:", deleted_answers)
        print("Questions:", deleted_questions)
        print("Question papers:", deleted_question_papers)
        print("Answer sheets:", deleted_answer_sheets)
        print("Results:", deleted_results)
        print("Exam:", deleted_exam)
        print("===================================")

        return jsonify({
            "success": True,
            "message": "Exam and all related records deleted successfully",
            "exam_id": id,
            "deleted": {
                "student_answers": deleted_answers,
                "questions": deleted_questions,
                "question_papers": deleted_question_papers,
                "answer_sheets": deleted_answer_sheets,
                "results": deleted_results,
                "exam": deleted_exam
            }
        })

    except Exception as e:

        if conn:
            conn.rollback()

        print("DELETE EXAM ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to delete exam",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()


# ============================================================
# QUESTION PAPERS
# ============================================================

@app.route("/question-papers", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def get_question_papers():

    conn = None
    cursor = None

    try:

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                qp.id,
                qp.exam_id,
                qp.subject_id,

                qp.file_name,
                qp.file_path,

                qp.model_answer_file_name,
                qp.model_answer_file_path,

                qp.status,
                qp.uploaded_by,
                qp.created_at,

                e.exam_name,
                e.exam_type,
                e.semester,
                e.total_marks,

                s.subject_name,
                s.subject_code

            FROM question_papers qp

            INNER JOIN exams e
                ON qp.exam_id = e.id

            INNER JOIN subjects s
                ON qp.subject_id = s.id

            ORDER BY qp.created_at DESC
        """)

        question_papers = cursor.fetchall()

        return jsonify(question_papers), 200

    except Exception as e:

        print(
            "GET QUESTION PAPERS ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# EXTRACT TEXT FROM QUESTION / MODEL ANSWER FILE
# ============================================================

def extract_document_text(file_path, extension):
    """Extract text from PDF or DOCX files using the upgraded OCR/document module."""
    extension = extension.lower()
    if extension == "doc":
        raise Exception(
            "Old .doc files are not supported for automatic extraction. "
            "Please upload PDF or DOCX."
        )
    if extension not in ("pdf", "docx"):
        raise Exception("Unsupported document format")
    return extract_document(file_path)["full_text"]


def extract_numbered_items(text):
    """Hierarchy-aware section and numbered question/answer extractor."""
    return _ocr_extract_numbered_items(text)


def _cleanup_files(*paths):
    """Remove temporary/failed uploaded files safely without raising."""
    for path in paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception as cleanup_error:
                print("FILE CLEANUP ERROR:", repr(cleanup_error))


def _file_has_content(file_storage):
    """Return True if an uploaded FileStorage stream has at least 1 byte."""
    stream = file_storage.stream
    pos = stream.tell()
    try:
        chunk = stream.read(1)
        return len(chunk) > 0
    finally:
        stream.seek(pos)


@app.route("/question-papers", methods=["POST"])
@token_required
@role_required("admin")
def upload_question_paper():

    conn = None
    cursor = None

    question_file_path = None
    model_file_path = None

    try:

        # =================================================
        # GET EXAM + SUBJECT
        # =================================================

        raw_exam_id = str(request.form.get("exam_id") or "").strip()
        raw_subject_id = str(request.form.get("subject_id") or "").strip()

        if not validate_id(raw_exam_id) or not validate_id(raw_subject_id):
            return jsonify({
                "success": False,
                "message": "Valid Exam and Subject are required"
            }), 400

        exam_id = int(raw_exam_id)
        subject_id = int(raw_subject_id)

        # =================================================
        # GET QUESTION PAPER
        # =================================================

        if "question_paper" not in request.files:
            return jsonify({
                "success": False,
                "message": "Question paper file is required"
            }), 400

        question_paper_file = request.files["question_paper"]

        if question_paper_file.filename == "":
            return jsonify({
                "success": False,
                "message": "No question paper selected"
            }), 400

        # =================================================
        # GET MODEL ANSWER
        # =================================================

        if "model_answer" not in request.files:
            return jsonify({
                "success": False,
                "message": "Model answer file is required"
            }), 400

        model_answer_file = request.files["model_answer"]

        if model_answer_file.filename == "":
            return jsonify({
                "success": False,
                "message": "No model answer selected"
            }), 400

        # =================================================
        # SECURE FILENAMES
        # =================================================

        question_filename = secure_filename(
            question_paper_file.filename
        )

        model_filename = secure_filename(
            model_answer_file.filename
        )

        if not question_filename:
            return jsonify({
                "success": False,
                "message": "Invalid question paper filename"
            }), 400

        if not model_filename:
            return jsonify({
                "success": False,
                "message": "Invalid model answer filename"
            }), 400

        # =================================================
        # CHECK EXTENSIONS & FILE SIGNATURES
        # =================================================

        question_extension = (
            question_filename.rsplit(".", 1)[-1].lower()
            if "." in question_filename
            else ""
        )

        model_extension = (
            model_filename.rsplit(".", 1)[-1].lower()
            if "." in model_filename
            else ""
        )

        if question_extension not in ("pdf", "docx"):
            return jsonify({
                "success": False,
                "message": "Invalid question paper format. Only PDF or DOCX files are supported."
            }), 400

        if model_extension not in ("pdf", "docx"):
            return jsonify({
                "success": False,
                "message": "Invalid model answer format. Only PDF or DOCX files are supported."
            }), 400

        if not _file_has_content(question_paper_file):
            return jsonify({
                "success": False,
                "message": "Uploaded question paper file is empty"
            }), 400

        if not _file_has_content(model_answer_file):
            return jsonify({
                "success": False,
                "message": "Uploaded model answer file is empty"
            }), 400

        if not validate_file_signature(question_paper_file, question_extension):
            return jsonify({
                "success": False,
                "message": "Question paper file content does not match its .pdf/.docx extension"
            }), 400

        if not validate_file_signature(model_answer_file, model_extension):
            return jsonify({
                "success": False,
                "message": "Model answer file content does not match its .pdf/.docx extension"
            }), 400

        # =================================================
        # DATABASE
        # =================================================

        conn = get_connection()

        cursor = conn.cursor(dictionary=True)

        # =================================================
        # CHECK EXAM
        # =================================================

        cursor.execute("""
            SELECT
                id,
                exam_name
            FROM exams
            WHERE id = %s
            LIMIT 1
        """, (exam_id,))

        exam = cursor.fetchone()

        if not exam:
            return jsonify({
                "success": False,
                "message": "Exam not found"
            }), 404

        # =================================================
        # CHECK SUBJECT BELONGS TO THIS EXAM
        # =================================================

        cursor.execute("""
            SELECT
                es.id,
                es.exam_id,
                es.subject_id
            FROM exam_subjects es
            WHERE es.exam_id = %s
              AND es.subject_id = %s
            LIMIT 1
        """, (exam_id, subject_id))

        exam_subject = cursor.fetchone()

        if not exam_subject:
            return jsonify({
                "success": False,
                "message": "This subject is not assigned to the selected exam. Assign it in Exam Details -> Add Subject first."
            }), 400

        # Prevent silent 500 IntegrityError if evaluated answers already reference this exam+subject's questions
        cursor.execute("""
            SELECT COUNT(*) AS cnt
            FROM student_answers sa
            INNER JOIN questions q ON sa.question_id = q.id
            WHERE q.exam_id = %s AND q.subject_id = %s
        """, (exam_id, subject_id))
        ref_count = (cursor.fetchone() or {}).get("cnt", 0)
        if ref_count > 0:
            return jsonify({
                "success": False,
                "message": "Cannot replace this question paper because evaluated student answers already exist for this exam and subject."
            }), 409

        # =================================================
        # CREATE UNIQUE FILE NAMES
        # =================================================

        import uuid

        unique_id = uuid.uuid4().hex

        question_unique_filename = (
            str(exam_id)
            + "_"
            + str(subject_id)
            + "_"
            + unique_id
            + "_question_"
            + question_filename
        )

        model_unique_filename = (
            str(exam_id)
            + "_"
            + str(subject_id)
            + "_"
            + unique_id
            + "_model_"
            + model_filename
        )

        # =================================================
        # UPLOAD FOLDER
        # =================================================

        upload_folder = app.config[
            "QUESTION_PAPER_UPLOAD_FOLDER"
        ]

        os.makedirs(
            upload_folder,
            exist_ok=True
        )

        # =================================================
        # PHYSICAL FILE PATHS
        # =================================================

        question_file_path = os.path.join(
            upload_folder,
            question_unique_filename
        )

        model_file_path = os.path.join(
            upload_folder,
            model_unique_filename
        )

        # =================================================
        # SAVE FILES
        # =================================================

        question_paper_file.save(
            question_file_path
        )

        model_answer_file.save(
            model_file_path
        )

        try:
            question_text = extract_document_text(
                question_file_path,
                question_extension
            )
            model_text = extract_document_text(
                model_file_path,
                model_extension
            )
        except Exception as extract_err:
            _cleanup_files(question_file_path, model_file_path)
            return jsonify({
                "success": False,
                "message": f"Unable to read uploaded document: {extract_err}"
            }), 400

        print(
            "QUESTION PAPER TEXT:\n",
            question_text[:3000]
        )

        print(
            "MODEL ANSWER TEXT:\n",
            model_text[:3000]
        )

        # =================================================
        # PARSE QUESTIONS
        # =================================================

        extracted_questions = extract_numbered_items(
            question_text
        )

        extracted_answers = extract_numbered_items(
            model_text
        )

        # =================================================
        # CHECK EXTRACTION
        # =================================================

        if not extracted_questions:
            _cleanup_files(question_file_path, model_file_path)
            return jsonify({
                "success": False,
                "message": (
                    "Could not extract questions from "
                    "the question paper. "
                    "Please use a PDF/DOCX with numbered questions."
                )
            }), 400

        if not extracted_answers:
            _cleanup_files(question_file_path, model_file_path)
            return jsonify({
                "success": False,
                "message": (
                    "Could not extract model answers from "
                    "the model answer file. "
                    "Please use a PDF/DOCX with numbered answers."
                )
            }), 400

        # =================================================
        # MAP MODEL ANSWERS (EXACT + SEMANTIC VALIDATION)
        # =================================================

        from ocr.parser import align_model_answers_to_questions

        alignment = align_model_answers_to_questions(
            extracted_questions,
            extracted_answers,
        )
        answer_map = alignment["mappings"]
        mapping_warnings = alignment["warnings"]
        mapping_details = alignment["details"]
        if mapping_warnings:
            print("MODEL ANSWER MAPPING WARNINGS:", mapping_warnings)

        # =================================================
        # DELETE OLD QUESTIONS
        # ONLY FOR THIS EXAM + SUBJECT
        # =================================================

        cursor.execute("""
            DELETE FROM questions
            WHERE exam_id = %s
              AND subject_id = %s
        """, (exam_id, subject_id))

        # =================================================
        # INSERT QUESTIONS
        # =================================================

        inserted_questions = 0

        for question in extracted_questions:

            question_number = (
                question["question_number"]
            )

            question_content = (
                question["text"]
            )

            section = question["section"]

            model_answer = answer_map.get(
                (
                    section,
                    question_number
                ),
                ""
            )

            # =================================================
            # TRY TO DETECT MARKS
            #
            # Examples:
            # (5)
            # [5]
            # 5 marks
            # 5 mark
            # =================================================

            section = str(
                question["section"] or "A"
            ).strip().upper()

            max_marks, criteria = extract_max_marks_and_criteria(
                question_content,
                section
            )

            cursor.execute("""
                INSERT INTO questions
                (
                    exam_id,
                    subject_id,
                    section,
                    question_number,
                    question_text,
                    model_answer,
                    max_marks,
                    marking_criteria_json,
                    diagram_expected,
                    diagram_marks
                )
                VALUES
                (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
            """, (
                exam_id,
                subject_id,
                section,
                question_number,
                question_content,
                model_answer,
                max_marks,
                json.dumps(criteria),
                1 if criteria.get("diagram_expected") else 0,
                float(criteria.get("diagram_marks") or 0.0),
            ))

            inserted_questions += 1

        # =================================================
        # DATABASE FILE PATHS
        # =================================================

        database_question_path = os.path.join(
            "uploads",
            "question_papers",
            question_unique_filename
        ).replace("\\", "/")

        database_model_path = os.path.join(
            "uploads",
            "question_papers",
            model_unique_filename
        ).replace("\\", "/")

        # =================================================
        # INSERT QUESTION PAPER RECORD
        # =================================================

        cursor.execute("""
            INSERT INTO question_papers
            (
                exam_id,
                subject_id,
                file_name,
                file_path,
                model_answer_file_name,
                model_answer_file_path,
                status,
                uploaded_by
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """, (
            exam_id,
            subject_id,
            question_filename,
            database_question_path,
            model_filename,
            database_model_path,
            "Uploaded",
            request.user_id
        ))

        # =================================================
        # COMMIT EVERYTHING
        # =================================================

        question_paper_id = cursor.lastrowid
        conn.commit()

        # =================================================
        # SUCCESS
        # =================================================

        return jsonify({
            "success": True,
            "message": (
                "Question paper and model answer uploaded "
                "successfully"
            ),
            "question_paper_id": question_paper_id,
            "questions_inserted": inserted_questions,
            "model_answers_extracted": len(extracted_answers),
            "mapping_strategy": alignment["strategy"],
            "mapping_details": mapping_details,
            "mapping_warnings": mapping_warnings,
            "exam_id": exam_id,
            "subject_id": subject_id
        }), 201

    except Exception as e:

        print(
            "UPLOAD QUESTION PAPER ERROR:",
            repr(e)
        )

        if conn:
            conn.rollback()

        _cleanup_files(question_file_path, model_file_path)

        return jsonify({
            "success": False,
            "message": "Server error while uploading question paper",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/question-papers/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_question_paper(id):

    conn = None
    cursor = None

    try:

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ------------------------------------------------
        # Get question paper details
        # ------------------------------------------------

        cursor.execute("""
            SELECT
                id,
                exam_id,
                subject_id,
                file_path,
                model_answer_file_path
            FROM question_papers
            WHERE id = %s
            LIMIT 1
        """, (id,))

        paper = cursor.fetchone()

        if not paper:

            return jsonify({
                "success": False,
                "message": "Question paper not found"
            }), 404

        exam_id = paper["exam_id"]
        subject_id = paper["subject_id"]

        question_file_path = paper["file_path"]
        model_file_path = paper["model_answer_file_path"]

        cursor.execute("""
            SELECT COUNT(*) AS cnt
            FROM student_answers sa
            INNER JOIN questions q ON sa.question_id = q.id
            WHERE q.exam_id = %s AND q.subject_id = %s
        """, (exam_id, subject_id))
        if (cursor.fetchone() or {}).get("cnt", 0) > 0:
            return jsonify({
                "success": False,
                "message": "Cannot delete this question paper because evaluated student answers already reference its questions."
            }), 409

        # ------------------------------------------------
        # Delete related questions
        # ------------------------------------------------

        cursor.execute("""
            DELETE FROM questions
            WHERE exam_id = %s
              AND subject_id = %s
        """, (
            exam_id,
            subject_id
        ))

        deleted_questions = cursor.rowcount

        # ------------------------------------------------
        # Delete question paper database record
        # ------------------------------------------------

        cursor.execute("""
            DELETE FROM question_papers
            WHERE id = %s
        """, (id,))

        # ------------------------------------------------
        # Commit database changes
        # ------------------------------------------------

        conn.commit()

        # ------------------------------------------------
        # Delete Question Paper physical file
        # ------------------------------------------------

        if question_file_path:

            physical_question_path = os.path.join(
                app.root_path,
                question_file_path
            )

            if os.path.exists(physical_question_path):

                os.remove(physical_question_path)

        # ------------------------------------------------
        # Delete Model Answer physical file
        # ------------------------------------------------

        if model_file_path:

            physical_model_path = os.path.join(
                app.root_path,
                model_file_path
            )

            if os.path.exists(physical_model_path):

                os.remove(physical_model_path)

        return jsonify({
            "success": True,
            "message": "Question paper deleted successfully",
            "deleted_questions": deleted_questions,
            "exam_id": exam_id,
            "subject_id": subject_id
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "DELETE QUESTION PAPER ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/questions", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def get_questions():

    conn = None
    cursor = None

    try:
        exam_id = request.args.get("exam_id")
        subject_id = request.args.get("subject_id")

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT
                q.id,
                q.exam_id,
                q.subject_id,
                q.question_number,
                q.question_text,
                q.model_answer,
                q.max_marks,
                q.created_at,

                e.exam_name,
                e.exam_code,

                s.subject_code,
                s.subject_name

            FROM questions q

            INNER JOIN exams e
                ON q.exam_id = e.id

            INNER JOIN subjects s
                ON q.subject_id = s.id
        """

        conditions = []
        params = []

        if exam_id:
            conditions.append("q.exam_id = %s")
            params.append(exam_id)

        if subject_id:
            conditions.append("q.subject_id = %s")
            params.append(subject_id)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += """
            ORDER BY
                q.question_number ASC,
                q.id ASC
        """

        cursor.execute(query, tuple(params))

        questions = cursor.fetchall()

        return jsonify(questions), 200

    except Exception as e:

        print("GET QUESTIONS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/questions", methods=["POST"])
@token_required
@role_required("admin", "teacher")
def create_question():

    conn = None
    cursor = None

    try:
        data = request.get_json()

        exam_id = data.get("exam_id")
        subject_id = data.get("subject_id")
        question_number = data.get("question_number")
        question_text = data.get("question_text")
        model_answer = data.get("model_answer")
        max_marks = data.get("max_marks", 5)

        if not exam_id or not subject_id:
            return jsonify({
                "success": False,
                "message": "Exam and Subject are required"
            }), 400

        if not question_text:
            return jsonify({
                "success": False,
                "message": "Question text is required"
            }), 400

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # Check that subject belongs to this exam
        cursor.execute("""
            SELECT id
            FROM exam_subjects
            WHERE exam_id = %s
              AND subject_id = %s
            LIMIT 1
        """, (exam_id, subject_id))

        exam_subject = cursor.fetchone()

        if not exam_subject:
            return jsonify({
                "success": False,
                "message": "This subject is not assigned to the selected exam"
            }), 400

        # Check question number
        cursor.execute("""
            SELECT id
            FROM questions
            WHERE exam_id = %s
              AND subject_id = %s
              AND question_number = %s
            LIMIT 1
        """, (
            exam_id,
            subject_id,
            question_number
        ))

        existing = cursor.fetchone()

        if existing:
            return jsonify({
                "success": False,
                "message": "This question number already exists for this subject"
            }), 409

        cursor.execute("""
            INSERT INTO questions
            (
                exam_id,
                subject_id,
                question_number,
                question_text,
                model_answer,
                max_marks
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """, (
            exam_id,
            subject_id,
            question_number,
            question_text,
            model_answer or "",
            max_marks
        ))

        question_id = cursor.lastrowid

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Question created successfully",
            "question_id": question_id,
            "exam_id": exam_id,
            "subject_id": subject_id
        }), 201

    except Exception as e:

        print("CREATE QUESTION ERROR:", repr(e))

        if conn:
            conn.rollback()

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/questions/<int:id>", methods=["PUT"])
@token_required
@role_required("admin")
def update_question(id):

    conn = None
    cursor = None

    try:

        data = request.get_json()

        exam_id = data.get("exam_id")
        subject_id = data.get("subject_id")
        question_number = data.get("question_number")
        question_text = data.get("question_text")
        model_answer = data.get("model_answer", "")
        max_marks = data.get("max_marks", 5)

        if not exam_id or not subject_id:
            return jsonify({
                "success": False,
                "message": "Exam and Subject are required"
            }), 400

        if not question_text:
            return jsonify({
                "success": False,
                "message": "Question text is required"
            }), 400

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # Check that subject belongs to this exam
        cursor.execute("""
            SELECT id
            FROM exam_subjects
            WHERE exam_id = %s
              AND subject_id = %s
            LIMIT 1
        """, (
            exam_id,
            subject_id
        ))

        exam_subject = cursor.fetchone()

        if not exam_subject:
            return jsonify({
                "success": False,
                "message": "This subject is not assigned to the selected exam"
            }), 400

        # Check duplicate question number
        cursor.execute("""
            SELECT id
            FROM questions
            WHERE exam_id = %s
              AND subject_id = %s
              AND question_number = %s
              AND id != %s
            LIMIT 1
        """, (
            exam_id,
            subject_id,
            question_number,
            id
        ))

        existing = cursor.fetchone()

        if existing:
            return jsonify({
                "success": False,
                "message": "This question number already exists for this subject"
            }), 409

        # Update question
        cursor.execute("""
            UPDATE questions
            SET
                exam_id = %s,
                subject_id = %s,
                question_number = %s,
                question_text = %s,
                model_answer = %s,
                max_marks = %s
            WHERE id = %s
        """, (
            exam_id,
            subject_id,
            question_number,
            question_text,
            model_answer,
            max_marks,
            id
        ))

        if cursor.rowcount == 0:
            conn.rollback()

            return jsonify({
                "success": False,
                "message": "Question not found"
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Question Updated Successfully"
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "UPDATE QUESTION ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()


@app.route("/questions/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin")
def delete_question(id):

    conn = None
    cursor = None

    try:

        conn = get_connection()
        cursor = conn.cursor()

        # Delete only the selected question
        cursor.execute("""
            DELETE FROM questions
            WHERE id = %s
        """, (id,))

        if cursor.rowcount == 0:
            conn.rollback()

            return jsonify({
                "success": False,
                "message": "Question not found"
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Question Deleted Successfully"
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "DELETE QUESTION ERROR:",
            repr(e)
        )

        if "1451" in str(e):
            return jsonify({
                "success": False,
                "message": (
                    "Question cannot be deleted because "
                    "student answers are linked to it."
                )
            }), 400

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/student_answers", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def get_student_answers():
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                sa.id,
                u.full_name AS student_name,
                q.question_number,
                q.question_text,
                q.max_marks,
                sa.answer_text,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.status
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            JOIN questions q ON sa.question_id = q.id
        """)
        answers = cursor.fetchall()
        return jsonify(answers), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/student_answers", methods=["POST"])
@token_required
@role_required("student")
def add_student_answer():

    try:
        data = request.get_json()

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            INSERT INTO student_answers
            (student_id, question_id, answer_text)
            VALUES (%s, %s, %s)
        """, (
            request.user_id,
            data["question_id"],
            data["answer_text"]
        ))

        conn.commit()

        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Answer Submitted Successfully"
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route("/evaluate/<int:answer_id>", methods=["POST"])
@token_required
@role_required("teacher", "admin")
def evaluate_answer(answer_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sa.id, sa.answer_text, sa.ocr_corrected_text, sa.ocr_confidence,
                sa.status, sa.ai_marks, sa.teacher_marks, sa.final_marks, sa.feedback,
                q.id AS question_id, q.question_number, q.question_text, q.model_answer,
                q.max_marks, q.marking_criteria_json, q.diagram_expected,
                q.diagram_marks AS diagram_marks_cfg, q.academic_level,
                s.subject_name
            FROM student_answers sa
            JOIN questions q ON sa.question_id = q.id
            LEFT JOIN subjects s ON q.subject_id = s.id
            WHERE sa.id = %s
        """, (answer_id,))
        data = cursor.fetchone()
        if not data:
            return jsonify({"success": False, "message": "Answer not found"}), 404
        if not (data.get("ocr_corrected_text") or data.get("answer_text")):
            return jsonify({"success": False, "message": "Student answer is empty"}), 400
        if not data.get("model_answer"):
            return jsonify({"success": False, "message": "Model answer is not available for this question"}), 400
        if data.get("status") in APPROVED_STATUSES:
            return jsonify({"success": False, "message": "Cannot overwrite teacher-approved marks"}), 409

        result = evaluate_single_answer_record(cursor, data, user_id=request.user_id, role=request.role)
        conn.commit()
        return jsonify({
            "success": True,
            "similarity": round(float(result.get("similarity", 0.0)), 3),
            "ai_marks": result["ai_marks"],
            "diagram_marks": result.get("diagram_marks"),
            "final_marks": result["final_marks"],
            "confidence": result.get("confidence"),
            "explanation": result.get("explanation"),
            "correct_concepts": result.get("correct_concepts"),
            "incorrect_concepts": result.get("incorrect_concepts"),
            "missing_concepts": result.get("missing_concepts"),
            "valid_alternative_explanations": result.get("valid_alternative_explanations"),
            "needs_review": result.get("needs_review"),
        }), 200
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"success": False, "message": "Evaluation failed", "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/evaluate-sheet/<int:answer_sheet_id>", methods=["POST"])
@token_required
@role_required("admin", "teacher")
def evaluate_answer_sheet(answer_sheet_id):
    try:
        res = run_sheet_evaluation_pipeline(
            answer_sheet_id,
            user_id=request.user_id,
            role=request.role,
        )
        return jsonify(res), 200
    except ValueError as ve:
        msg = str(ve)
        code = 404 if "not found" in msg.lower() else 400
        return jsonify({"success": False, "message": msg}), code
    except Exception as e:
        return jsonify({"success": False, "message": "AI evaluation failed", "error": str(e)}), 500


@app.route("/teacher_review/<int:answer_id>", methods=["PUT"])
@token_required
@role_required("teacher", "admin")
def teacher_review(answer_id):
    conn = None
    cursor = None
    try:
        data = request.get_json(silent=True) or {}
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT sa.*, q.max_marks
            FROM student_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.id = %s
        """, (answer_id,))
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"success": False, "message": "Answer not found"}), 404

        action = str(data.get("action", "review")).strip().lower()
        max_marks = float(existing["max_marks"] or 0.0)

        if action == "reopen":
            cursor.execute(
                """
                UPDATE student_answers
                SET status = 'AI Evaluated',
                    final_marks = COALESCE(ai_marks, final_marks),
                    reviewed_by = %s,
                    reviewed_at = CURRENT_TIMESTAMP
                WHERE id = %s
                """,
                (request.user_id, answer_id),
            )
            log_mark_audit(
                cursor, answer_id, request.user_id, request.role, "reopened",
                existing, existing.get("ai_marks"), existing.get("teacher_marks"),
                existing.get("ai_marks") if existing.get("ai_marks") is not None else existing.get("final_marks"),
                "AI Evaluated", data.get("feedback", "Evaluation reopened by teacher"),
            )
            conn.commit()
            return jsonify({"success": True, "message": "Evaluation reopened"}), 200

        if existing.get("status") in APPROVED_STATUSES and not data.get("allow_update", True):
            return jsonify({"success": False, "message": "Already Reviewed"}), 400

        if action == "approve" and data.get("teacher_marks") is None:
            if existing.get("ai_marks") is None:
                return jsonify({"success": False, "message": "AI marks not available to approve"}), 400
            teacher_marks = float(existing["ai_marks"])
        else:
            teacher_marks = data.get("teacher_marks")
            if teacher_marks is None or str(teacher_marks).strip() == "":
                return jsonify({"success": False, "message": "Teacher marks are required"}), 400
            if not validate_marks(teacher_marks, max_marks):
                return jsonify({"success": False, "message": f"Marks must be between 0 and {max_marks}"}), 400
            teacher_marks = round(float(teacher_marks), 2)

        final_marks = teacher_marks
        feedback = data.get("feedback")
        if feedback is None:
            feedback = existing.get("feedback") or existing.get("ai_explanation") or ""

        new_status = "Teacher Approved" if action == "approve" else "Teacher Reviewed"

        cursor.execute("""
            UPDATE student_answers
            SET
                teacher_marks = %s,
                final_marks = %s,
                feedback = %s,
                status = %s,
                needs_review = 0,
                reviewed_by = %s,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (
            teacher_marks,
            final_marks,
            feedback,
            new_status,
            request.user_id,
            answer_id,
        ))

        log_mark_audit(
            cursor,
            student_answer_id=answer_id,
            user_id=request.user_id,
            role=request.role,
            action="teacher_approved" if action == "approve" else "teacher_modified",
            old_row=existing,
            new_ai=existing.get("ai_marks"),
            new_teacher=teacher_marks,
            new_final=final_marks,
            new_status=new_status,
            comment=feedback,
        )
        conn.commit()

        return jsonify({
            "success": True,
            "message": "Teacher Review Saved",
            "teacher_marks": teacher_marks,
            "final_marks": final_marks,
            "status": new_status,
        }), 200
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/student/dashboard", methods=["GET"])
@token_required
@role_required("student")
def student_dashboard():
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                sa.id,
                sa.status,
                q.question_number,
                q.question_text,
                e.exam_name,
                s.subject_name,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback
            FROM student_answers sa
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            WHERE sa.student_id = %s
            ORDER BY e.exam_name, q.question_number
        """, (request.user_id,))
        data = cursor.fetchall()
        return jsonify(data), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ============================================================
# STUDENT REVALUATION
# ============================================================

@app.route("/revaluation/apply", methods=["POST"])
@token_required
@role_required("student")
def apply_revaluation():

    conn = None
    cursor = None

    try:

        data = request.get_json()

        exam_id = data.get("exam_id")
        subject_id = data.get("subject_id")
        answer_sheet_id = data.get("answer_sheet_id")
        reason = data.get("reason", "").strip()

        student_id = request.user_id

        # ----------------------------------------------------
        # VALIDATION
        # ----------------------------------------------------

        if not exam_id:
            return jsonify({
                "success": False,
                "message": "Exam is required"
            }), 400

        if not subject_id:
            return jsonify({
                "success": False,
                "message": "Subject is required"
            }), 400

        if not answer_sheet_id:
            return jsonify({
                "success": False,
                "message": "Answer sheet is required"
            }), 400

        if not reason:
            return jsonify({
                "success": False,
                "message": "Revaluation reason is required"
            }), 400

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ----------------------------------------------------
        # CHECK ANSWER SHEET
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                id,
                student_id,
                exam_id,
                subject_id
            FROM student_answer_sheets
            WHERE id = %s
              AND student_id = %s
              AND exam_id = %s
              AND subject_id = %s
        """, (
            answer_sheet_id,
            student_id,
            exam_id,
            subject_id
        ))

        answer_sheet = cursor.fetchone()

        if not answer_sheet:

            return jsonify({
                "success": False,
                "message": "Answer sheet not found"
            }), 404

        # ----------------------------------------------------
        # CHECK DUPLICATE REVALUATION
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                id,
                status
            FROM revaluation_requests
            WHERE student_id = %s
              AND exam_id = %s
              AND subject_id = %s
        """, (
            student_id,
            exam_id,
            subject_id
        ))

        existing_request = cursor.fetchone()

        if existing_request:

            return jsonify({
                "success": False,
                "message": "Revaluation already requested for this subject",
                "status": existing_request["status"]
            }), 409

        # ----------------------------------------------------
        # CALCULATE ORIGINAL MARKS
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                COALESCE(SUM(
                    COALESCE(sa.final_marks, sa.ai_marks, 0)
                ), 0) AS original_marks
            FROM student_answers sa

            INNER JOIN questions q
                ON sa.question_id = q.id

            WHERE sa.student_id = %s
              AND q.exam_id = %s
              AND q.subject_id = %s
        """, (
            student_id,
            exam_id,
            subject_id
        ))

        marks_result = cursor.fetchone()

        original_marks = marks_result["original_marks"] or 0

        # ----------------------------------------------------
        # CREATE REVALUATION REQUEST
        # ----------------------------------------------------

        cursor.execute("""
            INSERT INTO revaluation_requests
            (
                student_id,
                exam_id,
                subject_id,
                answer_sheet_id,
                reason,
                original_marks,
                status
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                'Pending'
            )
        """, (
            student_id,
            exam_id,
            subject_id,
            answer_sheet_id,
            reason,
            original_marks
        ))

        conn.commit()

        request_id = cursor.lastrowid

        return jsonify({
            "success": True,
            "message": "Revaluation request submitted successfully",
            "request_id": request_id,
            "original_marks": original_marks,
            "status": "Pending"
        }), 201

    except Exception as e:

        if conn:
            conn.rollback()

        print("APPLY REVALUATION ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to submit revaluation request",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/revaluation/my-requests", methods=["GET"])
@token_required
@role_required("student")
def my_revaluation_requests():

    conn = None
    cursor = None

    try:

        student_id = request.user_id

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                rr.id,
                rr.exam_id,
                rr.subject_id,
                rr.answer_sheet_id,

                e.exam_code,
                e.exam_name,

                s.subject_code,
                s.subject_name,

                rr.reason,
                rr.original_marks,
                rr.revaluation_marks,
                rr.status,
                rr.teacher_feedback,
                rr.created_at,
                rr.reviewed_at

            FROM revaluation_requests rr

            INNER JOIN exams e
                ON rr.exam_id = e.id

            INNER JOIN subjects s
                ON rr.subject_id = s.id

            WHERE rr.student_id = %s

            ORDER BY rr.created_at DESC
        """, (student_id,))

        requests = cursor.fetchall()

        return jsonify(requests), 200

    except Exception as e:

        print("MY REVALUATION ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load revaluation requests",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/student/results", methods=["GET"])
@token_required
@role_required("student")
def student_results():

    try:
        student_id = request.user_id

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sas.id AS answer_sheet_id,
                sas.student_id,
                sas.exam_id,
                sas.subject_id,

                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,

                s.subject_code,
                s.subject_name,

                COALESCE(
                    SUM(
                        COALESCE(
                            sa.final_marks,
                            sa.teacher_marks,
                            sa.ai_marks,
                            0
                        )
                    ),
                    0
                ) AS obtained_marks,

                COALESCE(
                    SUM(q.max_marks),
                    0
                ) AS max_marks,

                COUNT(DISTINCT q.id) AS total_questions,

                rr.id AS revaluation_id,
                rr.status AS revaluation_status,
                rr.original_marks AS revaluation_original_marks,
                rr.revaluation_marks,
                rr.teacher_feedback AS revaluation_feedback

            FROM student_answer_sheets sas

            INNER JOIN exams e
                ON sas.exam_id = e.id

            INNER JOIN subjects s
                ON sas.subject_id = s.id

            INNER JOIN exam_subjects es
                ON es.exam_id = sas.exam_id
                AND es.subject_id = sas.subject_id

            LEFT JOIN questions q
                ON q.exam_id = sas.exam_id
                AND q.subject_id = sas.subject_id

            LEFT JOIN student_answers sa
                ON sa.student_id = sas.student_id
                AND sa.question_id = q.id

            LEFT JOIN revaluation_requests rr
                ON rr.student_id = sas.student_id
                AND rr.exam_id = sas.exam_id
                AND rr.subject_id = sas.subject_id

            WHERE sas.student_id = %s

            GROUP BY
                sas.id,
                sas.student_id,
                sas.exam_id,
                sas.subject_id,
                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,
                s.subject_code,
                s.subject_name,
                rr.id,
                rr.status,
                rr.original_marks,
                rr.revaluation_marks,
                rr.teacher_feedback

            ORDER BY sas.created_at DESC
        """, (student_id,))

        results = cursor.fetchall()

        for result in results:

            obtained = round(float(result["obtained_marks"] or 0))
            maximum = float(result["max_marks"] or 0)

            result["obtained_marks"] = obtained
            result["marks"] = obtained
            result["max_marks"] = maximum

            if maximum > 0:
                result["percentage"] = round(
                    (obtained / maximum) * 100
                )
            else:
                result["percentage"] = 0


            # Pass mark is 40% of the actual subject paper
            pass_marks = round(maximum * 0.40)

            result["pass_marks"] = pass_marks

            if pass_marks > 0:
                result["result_status"] = (
                    "Pass"
                    if obtained >= pass_marks
                    else "Fail"
                )
            else:
                result["result_status"] = "Completed"
                

        cursor.close()
        conn.close()

        return jsonify(results), 200

    except Exception as e:

        print("STUDENT RESULTS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load student results",
            "error": str(e)
        }), 500

@app.route("/teacher/dashboard", methods=["GET"])
@token_required
@role_required("teacher")
def teacher_dashboard():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # Resolve logged-in teacher's profile ID (teachers.id)
        teacher_id = resolve_teacher_profile_id(cursor, request.user_id)
        if not teacher_id:
            return jsonify([]), 200

        cursor.execute("""
            SELECT
                sa.id,
                sa.student_id,
                u.full_name AS student_name,
                u.usn,

                q.id AS question_id,
                q.question_number,
                q.question_text,

                sa.answer_text,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback,
                sa.status,

                e.id AS exam_id,
                e.exam_code,
                e.exam_name,

                s.id AS subject_id,
                s.subject_code,
                s.subject_name,

                es.exam_date,
                es.start_time,
                es.end_time

            FROM student_answers sa

            INNER JOIN users u
                ON sa.student_id = u.id

            INNER JOIN questions q
                ON sa.question_id = q.id

            INNER JOIN exams e
                ON q.exam_id = e.id

            INNER JOIN exam_subjects es
                ON es.exam_id = q.exam_id
                AND es.subject_id = q.subject_id

            INNER JOIN subjects s
                ON es.subject_id = s.id

            WHERE es.teacher_id = %s

            ORDER BY
                e.exam_name,
                s.subject_name,
                u.full_name,
                q.question_number

        """, (teacher_id,))

        data = cursor.fetchall()
        for row in data:
            for field in ("exam_date", "start_time", "end_time"):
                if row.get(field) is not None:
                    row[field] = str(row[field])

        return jsonify(data), 200

    except Exception as e:

        print("TEACHER DASHBOARD ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load teacher dashboard",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# TEACHER REVALUATION REQUESTS
# ============================================================

@app.route("/teacher/revaluation-requests", methods=["GET"])
@token_required
@role_required("teacher")
def get_teacher_revaluation_requests():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        user_id = request.user_id

        # -------------------------------------------------
        # FIND TEACHER PROFILE
        # -------------------------------------------------

        cursor.execute("""
            SELECT id, full_name, email
            FROM users
            WHERE id = %s
              AND role = 'teacher'
            LIMIT 1
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            return jsonify({
                "success": False,
                "message": "Teacher account not found"
            }), 404

        cursor.execute("""
            SELECT id, teacher_id, full_name, email
            FROM teachers
            WHERE email = %s
            LIMIT 1
        """, (user["email"],))

        teacher = cursor.fetchone()

        if not teacher:
            return jsonify({
                "success": False,
                "message": "Teacher profile not found"
            }), 404

        teacher_id = teacher["id"]

        print(
            "REVALUATION TEACHER:",
            user_id,
            "-> teachers.id:",
            teacher_id
        )

        # -------------------------------------------------
        # GET REVALUATION REQUESTS
        # -------------------------------------------------

        cursor.execute("""
            SELECT
                rr.id,
                rr.student_id,
                rr.exam_id,
                rr.subject_id,
                rr.answer_sheet_id,
                rr.reason,
                rr.original_marks,
                rr.revaluation_marks,
                rr.status,
                rr.teacher_id,
                rr.teacher_feedback,
                rr.created_at,
                rr.reviewed_at,

                u.full_name AS student_name,

                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,

                s.subject_code,
                s.subject_name,

                es.exam_date,
                es.start_time,
                es.end_time

            FROM revaluation_requests rr

            INNER JOIN users u
                ON rr.student_id = u.id

            INNER JOIN exams e
                ON rr.exam_id = e.id

            INNER JOIN subjects s
                ON rr.subject_id = s.id

            INNER JOIN exam_subjects es
                ON es.exam_id = rr.exam_id
                AND es.subject_id = rr.subject_id

            WHERE es.teacher_id = %s

            ORDER BY
                CASE rr.status
                    WHEN 'Pending' THEN 1
                    WHEN 'Under Review' THEN 2
                    WHEN 'Completed' THEN 3
                    WHEN 'Rejected' THEN 4
                    ELSE 5
                END,
                rr.created_at DESC
        """, (teacher_id,))

        requests = cursor.fetchall()

        # -------------------------------------------------
        # CONVERT MYSQL TIME VALUES TO JSON-SAFE VALUES
        # -------------------------------------------------

        for item in requests:

            if item.get("exam_date") is not None:
                item["exam_date"] = str(item["exam_date"])

            if item.get("start_time") is not None:
                item["start_time"] = str(item["start_time"])

            if item.get("end_time") is not None:
                item["end_time"] = str(item["end_time"])

            if item.get("created_at") is not None:
                item["created_at"] = item["created_at"].isoformat()

            if item.get("reviewed_at") is not None:
                item["reviewed_at"] = item["reviewed_at"].isoformat()

            if item.get("original_marks") is not None:
                item["original_marks"] = float(
                    item["original_marks"]
                )

            if item.get("revaluation_marks") is not None:
                item["revaluation_marks"] = float(
                    item["revaluation_marks"]
                )

        print(
            "TEACHER REVALUATION REQUEST COUNT:",
            len(requests)
        )

        return jsonify(requests), 200

    except Exception as e:

        print(
            "GET TEACHER REVALUATION REQUESTS ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to load revaluation requests",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# GET TEACHER REVALUATION REQUEST DETAILS
# ============================================================

@app.route("/teacher/revaluation-requests/<int:request_id>",methods=["GET"])
@token_required
@role_required("teacher")
def get_teacher_revaluation_request_details(request_id):

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ----------------------------------------------------
        # GET LOGGED-IN TEACHER
        # ----------------------------------------------------

        user_id = request.user_id

        cursor.execute("""
            SELECT
                id,
                full_name,
                email
            FROM users
            WHERE id = %s
              AND role = 'teacher'
            LIMIT 1
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            return jsonify({
                "success": False,
                "message": "Teacher account not found"
            }), 404

        # ----------------------------------------------------
        # FIND TEACHER PROFILE
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                id,
                teacher_id,
                full_name,
                email
            FROM teachers
            WHERE email = %s
            LIMIT 1
        """, (user["email"],))

        teacher = cursor.fetchone()

        if not teacher:
            return jsonify({
                "success": False,
                "message": "Teacher profile not found"
            }), 404

        teacher_id = teacher["id"]

        print(
            "REVALUATION DETAILS TEACHER:",
            user_id,
            "-> teachers.id:",
            teacher_id
        )

        # ----------------------------------------------------
        # GET REVALUATION REQUEST
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                rr.id,
                rr.student_id,
                rr.exam_id,
                rr.subject_id,
                rr.answer_sheet_id,
                rr.reason,
                rr.original_marks,
                rr.revaluation_marks,
                rr.status,
                rr.teacher_id,
                rr.teacher_feedback,
                rr.created_at,
                rr.reviewed_at,

                u.full_name AS student_name,
                u.usn AS usn,
                u.email AS student_email,

                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,

                s.subject_code,
                s.subject_name,

                es.exam_date,
                es.start_time,
                es.end_time

            FROM revaluation_requests rr

            INNER JOIN users u
                ON rr.student_id = u.id

            INNER JOIN exams e
                ON rr.exam_id = e.id

            INNER JOIN subjects s
                ON rr.subject_id = s.id

            INNER JOIN exam_subjects es
                ON es.exam_id = rr.exam_id
                AND es.subject_id = rr.subject_id

            WHERE rr.id = %s
              AND es.teacher_id = %s

            LIMIT 1
        """, (request_id, teacher_id))

        revaluation = cursor.fetchone()

        if not revaluation:
            return jsonify({
                "success": False,
                "message": "Revaluation request not found or not assigned to you"
            }), 404

        # ----------------------------------------------------
        # GET QUESTIONS + STUDENT ANSWERS
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                q.id AS question_id,
                q.question_number,
                q.question_text,
                q.model_answer,
                q.max_marks,

                sa.answer_text,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback,
                sa.status

            FROM questions q

            LEFT JOIN student_answers sa
                ON sa.question_id = q.id
                AND sa.student_id = %s

            WHERE q.exam_id = %s
              AND q.subject_id = %s

            ORDER BY q.question_number
        """, (
            revaluation["student_id"],
            revaluation["exam_id"],
            revaluation["subject_id"]
        ))

        questions = cursor.fetchall()

        # ----------------------------------------------------
        # CALCULATE TOTAL MAX MARKS
        # ----------------------------------------------------

        total_max_marks = 0

        for question in questions:
            total_max_marks += float(
                question["max_marks"] or 0
            )

        # ----------------------------------------------------
        # CURRENT MARKS
        # ----------------------------------------------------

        current_marks = 0

        for question in questions:

            if question["final_marks"] is not None:
                current_marks += float(
                    question["final_marks"]
                )

            elif question["teacher_marks"] is not None:
                current_marks += float(
                    question["teacher_marks"]
                )

            elif question["ai_marks"] is not None:
                current_marks += float(
                    question["ai_marks"]
                )

        # ----------------------------------------------------
        # CONVERT DECIMAL / DATE / TIME VALUES
        # ----------------------------------------------------

        if revaluation["original_marks"] is not None:
            revaluation["original_marks"] = float(
                revaluation["original_marks"]
            )

        if revaluation["revaluation_marks"] is not None:
            revaluation["revaluation_marks"] = float(
                revaluation["revaluation_marks"]
            )

        if revaluation["created_at"] is not None:
            revaluation["created_at"] = (
                revaluation["created_at"].isoformat()
            )

        if revaluation["reviewed_at"] is not None:
            revaluation["reviewed_at"] = (
                revaluation["reviewed_at"].isoformat()
            )

        if revaluation["exam_date"] is not None:
            revaluation["exam_date"] = str(
                revaluation["exam_date"]
            )

        if revaluation["start_time"] is not None:
            revaluation["start_time"] = str(
                revaluation["start_time"]
            )

        if revaluation["end_time"] is not None:
            revaluation["end_time"] = str(
                revaluation["end_time"]
            )

        for question in questions:

            if question["max_marks"] is not None:
                question["max_marks"] = float(
                    question["max_marks"]
                )

            if question["ai_marks"] is not None:
                question["ai_marks"] = float(
                    question["ai_marks"]
                )

            if question["teacher_marks"] is not None:
                question["teacher_marks"] = float(
                    question["teacher_marks"]
                )

            if question["final_marks"] is not None:
                question["final_marks"] = float(
                    question["final_marks"]
                )

        # ----------------------------------------------------
        # RESPONSE
        # ----------------------------------------------------

        response = {
            "success": True,

            "revaluation": revaluation,

            "paper": {
                "total_max_marks": total_max_marks,
                "current_marks": round(current_marks, 2),
                "questions": questions
            }
        }

        print(
            "REVALUATION DETAILS LOADED:",
            request_id,
            "Questions:",
            len(questions)
        )

        return jsonify(response), 200

    except Exception as e:

        print(
            "GET REVALUATION DETAILS ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to load revaluation paper",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# COMPLETE TEACHER REVALUATION
# ============================================================

@app.route("/teacher/revaluation-requests/<int:request_id>/complete",methods=["PUT"])
@token_required
@role_required("teacher")
def complete_teacher_revaluation(request_id):

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        user_id = request.user_id

        # ----------------------------------------------------
        # GET LOGGED-IN TEACHER
        # ----------------------------------------------------

        cursor.execute("""
            SELECT id, full_name, email
            FROM users
            WHERE id = %s
              AND role = 'teacher'
            LIMIT 1
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            return jsonify({
                "success": False,
                "message": "Teacher account not found"
            }), 404

        # ----------------------------------------------------
        # FIND TEACHER PROFILE
        # ----------------------------------------------------

        cursor.execute("""
            SELECT id, teacher_id, full_name, email
            FROM teachers
            WHERE email = %s
            LIMIT 1
        """, (user["email"],))

        teacher = cursor.fetchone()

        if not teacher:
            return jsonify({
                "success": False,
                "message": "Teacher profile not found"
            }), 404

        teacher_id = teacher["id"]

        # ----------------------------------------------------
        # GET REQUEST
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                rr.id,
                rr.student_id,
                rr.exam_id,
                rr.subject_id,
                rr.status,
                rr.original_marks
            FROM revaluation_requests rr
            INNER JOIN exam_subjects es
                ON es.exam_id = rr.exam_id
                AND es.subject_id = rr.subject_id
            WHERE rr.id = %s
              AND es.teacher_id = %s
            LIMIT 1
        """, (request_id, teacher_id))

        revaluation = cursor.fetchone()

        if not revaluation:
            return jsonify({
                "success": False,
                "message": "Revaluation request not found or not assigned to you"
            }), 404

        # ----------------------------------------------------
        # CHECK STATUS
        # ----------------------------------------------------

        if revaluation["status"] == "Completed":

            return jsonify({
                "success": False,
                "message": "This revaluation has already been completed"
            }), 400

        if revaluation["status"] == "Rejected":

            return jsonify({
                "success": False,
                "message": "This revaluation has been rejected"
            }), 400

        # ----------------------------------------------------
        # READ REQUEST DATA
        # ----------------------------------------------------

        data = request.get_json(silent=True) or {}

        revaluation_marks = data.get("revaluation_marks")
        teacher_feedback = data.get("teacher_feedback", "")

        # ----------------------------------------------------
        # VALIDATE MARKS
        # ----------------------------------------------------

        if revaluation_marks is None or str(
            revaluation_marks
        ).strip() == "":

            return jsonify({
                "success": False,
                "message": "Revaluation marks are required"
            }), 400

        try:
            revaluation_marks = float(
                revaluation_marks
            )
        except (ValueError, TypeError):

            return jsonify({
                "success": False,
                "message": "Revaluation marks must be a valid number"
            }), 400

        if revaluation_marks < 0:

            return jsonify({
                "success": False,
                "message": "Revaluation marks cannot be negative"
            }), 400

        # ----------------------------------------------------
        # GET MAXIMUM MARKS
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                COALESCE(SUM(max_marks), 0) AS total_max_marks
            FROM questions
            WHERE exam_id = %s
              AND subject_id = %s
        """, (
            revaluation["exam_id"],
            revaluation["subject_id"]
        ))

        max_result = cursor.fetchone()

        total_max_marks = float(
            max_result["total_max_marks"] or 0
        )

        if total_max_marks <= 0:

            return jsonify({
                "success": False,
                "message": "Unable to determine maximum marks"
            }), 400

        # ----------------------------------------------------
        # VALIDATE AGAINST MAXIMUM
        # ----------------------------------------------------

        if revaluation_marks > total_max_marks:

            return jsonify({
                "success": False,
                "message": (
                    f"Revaluation marks cannot exceed "
                    f"{total_max_marks}"
                )
            }), 400

        # ----------------------------------------------------
        # UPDATE REVALUATION
        # ----------------------------------------------------

        cursor.execute("""
            UPDATE revaluation_requests
            SET
                revaluation_marks = %s,
                teacher_id = %s,
                teacher_feedback = %s,
                status = 'Completed',
                reviewed_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (
            revaluation_marks,
            teacher_id,
            teacher_feedback.strip(),
            request_id
        ))

        # Keep persisted exam results synchronized when a result row exists
        cursor.execute("""
            SELECT id FROM results
            WHERE student_id = %s AND exam_id = %s
            LIMIT 1
        """, (revaluation["student_id"], revaluation["exam_id"]))
        res_row = cursor.fetchone()
        if res_row:
            pct = round((revaluation_marks / total_max_marks) * 100, 2) if total_max_marks > 0 else 0.0
            res_status = "Pass" if pct >= 40 else "Fail"
            cursor.execute("""
                UPDATE results
                SET total_teacher_marks = %s,
                    final_marks = %s,
                    percentage = %s,
                    result_status = %s
                WHERE id = %s
            """, (revaluation_marks, revaluation_marks, pct, res_status, res_row["id"]))

        conn.commit()

        print(
            "REVALUATION COMPLETED:",
            "Request:", request_id,
            "Teacher:", teacher_id,
            "Marks:", revaluation_marks
        )

        return jsonify({
            "success": True,
            "message": "Revaluation completed successfully",
            "request_id": request_id,
            "revaluation_marks": revaluation_marks,
            "total_max_marks": total_max_marks,
            "status": "Completed"
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "COMPLETE REVALUATION ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to complete revaluation",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/teacher/revaluation-summary", methods=["GET"])
@token_required
@role_required("teacher")
def get_teacher_revaluation_summary():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        user_id = request.user_id

        # Get logged-in teacher email
        cursor.execute("""
            SELECT email
            FROM users
            WHERE id = %s
              AND role = 'teacher'
            LIMIT 1
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            return jsonify({
                "success": False,
                "message": "Teacher account not found"
            }), 404

        # Get actual teachers.id
        cursor.execute("""
            SELECT id
            FROM teachers
            WHERE email = %s
            LIMIT 1
        """, (user["email"],))

        teacher = cursor.fetchone()

        if not teacher:
            return jsonify({
                "success": False,
                "message": "Teacher profile not found"
            }), 404

        teacher_id = teacher["id"]

        cursor.execute("""
            SELECT
                SUM(
                    CASE
                        WHEN rr.status = 'Pending'
                        THEN 1 ELSE 0
                    END
                ) AS pending_count,

                COUNT(DISTINCT rr.student_id)
                    AS students_applied_count,

                SUM(
                    CASE
                        WHEN rr.status = 'Under Review'
                        THEN 1 ELSE 0
                    END
                ) AS under_review_count,

                SUM(
                    CASE
                        WHEN rr.status = 'Completed'
                        THEN 1 ELSE 0
                    END
                ) AS completed_count

            FROM revaluation_requests rr

            INNER JOIN exam_subjects es
                ON es.exam_id = rr.exam_id
                AND es.subject_id = rr.subject_id

            WHERE es.teacher_id = %s
        """, (teacher_id,))

        summary = cursor.fetchone()

        return jsonify({
            "pending_count": int(
                summary["pending_count"] or 0
            ),
            "students_applied_count": int(
                summary["students_applied_count"] or 0
            ),
            "under_review_count": int(
                summary["under_review_count"] or 0
            ),
            "completed_count": int(
                summary["completed_count"] or 0
            )
        }), 200

    except Exception as e:

        print(
            "GET TEACHER REVALUATION SUMMARY ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to load revaluation summary",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/student/exams", methods=["GET"])
@token_required
@role_required("student")
def get_student_exams():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        student_id = request.user_id

        cursor.execute("""
            SELECT DISTINCT
                e.id AS exam_id,
                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,
                e.total_marks,
                e.pass_marks,
                e.status,
                s.id AS subject_id,
                s.subject_code,
                s.subject_name,
                es.teacher_id,
                t.full_name AS teacher_name,
                es.exam_date,
                es.start_time,
                es.end_time
            FROM exams e
            INNER JOIN exam_subjects es
                ON es.exam_id = e.id
            INNER JOIN subjects s
                ON s.id = es.subject_id
            LEFT JOIN teachers t
                ON t.id = es.teacher_id
            WHERE e.status IN ('Published', 'Upcoming', 'Active')
            ORDER BY es.exam_date DESC, es.start_time ASC
        """)

        exams = cursor.fetchall()
        print("STUDENT EXAMS RESULT:", exams)

        for exam in exams:
            if exam.get("exam_date"):
                exam["exam_date"] = str(exam["exam_date"])

            if exam.get("start_time"):
                exam["start_time"] = str(exam["start_time"])

            if exam.get("end_time"):
                exam["end_time"] = str(exam["end_time"])

        return jsonify({
            "success": True,
            "exams": exams
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print("STUDENT EXAMS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load student exams",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

@app.route("/admin/dashboard", methods=["GET"])
@token_required
@role_required("admin")
def admin_dashboard():
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM users) AS total_users,
                (SELECT COUNT(*) FROM users WHERE role='student') AS total_students,
                (SELECT COUNT(*) FROM users WHERE role='teacher') AS total_teachers,
                (SELECT COUNT(*) FROM departments) AS total_departments,
                (SELECT COUNT(*) FROM subjects) AS total_subjects,
                (SELECT COUNT(*) FROM exams) AS total_exams,
                (SELECT COUNT(*) FROM questions) AS total_questions,
                (SELECT COUNT(*) FROM student_answers) AS total_answers,
                (SELECT COUNT(*) FROM student_answers WHERE status='Pending') AS pending_reviews,
                (SELECT COUNT(*) FROM student_answers WHERE status='AI Evaluated') AS ai_evaluated,
                (SELECT COUNT(*) FROM student_answers WHERE status IN ('Teacher Reviewed', 'Teacher Approved')) AS teacher_reviewed,
                (SELECT COUNT(*) FROM results) AS total_results
        """)
        dashboard = cursor.fetchone() or {}
        return jsonify(dashboard), 200
    except Exception as e:
        return jsonify({"success": False, "message": "Unable to load admin dashboard", "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/statistics", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def statistics():
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                ROUND(AVG(final_marks), 2) AS average_marks,
                MAX(final_marks) AS highest_marks,
                MIN(final_marks) AS lowest_marks,
                SUM(CASE WHEN status='Pending' THEN 1 ELSE 0 END) AS pending_reviews,
                SUM(CASE WHEN status IN ('Teacher Reviewed', 'Teacher Approved') THEN 1 ELSE 0 END) AS reviewed
            FROM student_answers
        """)
        stats = cursor.fetchone() or {}
        if stats.get("average_marks") is not None:
            stats["average_marks"] = float(stats["average_marks"])
        if stats.get("highest_marks") is not None:
            stats["highest_marks"] = float(stats["highest_marks"])
        if stats.get("lowest_marks") is not None:
            stats["lowest_marks"] = float(stats["lowest_marks"])
        stats["pending_reviews"] = int(stats.get("pending_reviews") or 0)
        stats["reviewed"] = int(stats.get("reviewed") or 0)
        return jsonify(stats), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/search", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def search():
    conn = None
    cursor = None
    try:
        keyword = request.args.get("q", "")
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                u.full_name AS student_name,
                s.subject_name,
                e.exam_name,
                q.question_number,
                sa.status,
                sa.final_marks
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            WHERE
                u.full_name LIKE %s
                OR s.subject_name LIKE %s
                OR e.exam_name LIKE %s
        """, (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"))
        data = cursor.fetchall()
        return jsonify(data), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/generate_result/<int:student_id>/<int:exam_id>", methods=["POST"])
@token_required
@role_required("teacher", "admin")
def generate_result(student_id, exam_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                sa.ai_marks,
                sa.final_marks,
                q.max_marks
            FROM student_answers sa
            JOIN questions q ON sa.question_id = q.id
            WHERE sa.student_id = %s
              AND q.exam_id = %s
              AND sa.status IN ('Teacher Reviewed', 'Teacher Approved')
        """, (student_id, exam_id))
        answers = cursor.fetchall()

        if len(answers) == 0:
            return jsonify({"success": False, "message": "No reviewed answers found"}), 404

        total_marks = sum(float(a["final_marks"] or 0) for a in answers)
        total_ai_marks = sum(float(a["ai_marks"] or 0) for a in answers)
        total_max_marks = sum(float(a["max_marks"] or 0) for a in answers)

        if total_max_marks <= 0:
            return jsonify({"success": False, "message": "Total maximum marks must be greater than zero"}), 400

        percentage = round((total_marks / total_max_marks) * 100, 2)
        result_status = "Pass" if percentage >= 40 else "Fail"

        cursor.execute("SELECT id FROM results WHERE student_id=%s AND exam_id=%s", (student_id, exam_id))
        existing = cursor.fetchone()
        if existing:
            cursor.execute("""
                UPDATE results
                SET total_ai_marks=%s, total_teacher_marks=%s, final_marks=%s, percentage=%s, result_status=%s
                WHERE id=%s
            """, (total_ai_marks, total_marks, total_marks, percentage, result_status, existing["id"]))
        else:
            cursor.execute("""
                INSERT INTO results (student_id, exam_id, total_ai_marks, total_teacher_marks, final_marks, percentage, result_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (student_id, exam_id, total_ai_marks, total_marks, total_marks, percentage, result_status))

        conn.commit()
        return jsonify({
            "success": True,
            "total_marks": total_marks,
            "percentage": percentage,
            "result_status": result_status
        }), 200
    except Exception as e:
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/student_report/<int:student_id>", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def student_report(student_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                u.full_name,
                d.name AS department,
                s.subject_name,
                e.exam_name,
                q.question_number,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback,
                sa.status
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE sa.student_id = %s
            ORDER BY e.exam_name, q.question_number
        """, (student_id,))
        report = cursor.fetchall()
        return jsonify(report), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/exam_report/<int:exam_id>", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def exam_report(exam_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                u.full_name AS student_name,
                d.name AS department,
                s.subject_name,
                e.exam_name,
                q.question_number,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.status,
                sa.feedback
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            LEFT JOIN departments d ON u.department_id = d.id
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            WHERE e.id = %s
            ORDER BY u.full_name, q.question_number
        """, (exam_id,))
        report = cursor.fetchall()
        return jsonify(report), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/subject_report/<int:subject_id>", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def subject_report(subject_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                u.full_name AS student_name,
                d.name AS department,
                s.subject_name,
                e.exam_name,
                q.question_number,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.status,
                sa.feedback
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            LEFT JOIN departments d ON u.department_id = d.id
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            WHERE s.id = %s
            ORDER BY e.exam_name, u.full_name, q.question_number
        """, (subject_id,))
        report = cursor.fetchall()
        return jsonify(report), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

@app.route("/student_report_pdf/<int:student_id>/<int:exam_id>", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def student_report_pdf(student_id, exam_id):

    conn = None
    cursor = None

    try:

        # =========================================================
        # DATABASE
        # =========================================================

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # =========================================================
        # GET STUDENT + EXAM + SUBJECT + RESULT
        # =========================================================

        cursor.execute("""
            SELECT
                sas.id AS answer_sheet_id,
                sas.student_id,
                sas.exam_id,
                sas.subject_id,
                sas.file_name,

                u.full_name,
                u.email,
                d.name AS department,

                e.exam_code,
                e.exam_name,
                e.exam_type,
                e.semester,
                e.total_marks,
                e.pass_marks,

                s.subject_code,
                s.subject_name,

                r.total_ai_marks,
                r.total_teacher_marks,
                r.final_marks AS result_final_marks,
                r.percentage,
                r.result_status

            FROM student_answer_sheets sas

            INNER JOIN users u
                ON sas.student_id = u.id

            LEFT JOIN departments d
                ON u.department_id = d.id

            INNER JOIN exams e
                ON sas.exam_id = e.id

            INNER JOIN subjects s
                ON sas.subject_id = s.id

            LEFT JOIN results r
                ON r.student_id = sas.student_id
                AND r.exam_id = sas.exam_id

            WHERE
                sas.student_id = %s
                AND sas.exam_id = %s

            ORDER BY sas.created_at DESC

            LIMIT 1
        """, (
            student_id,
            exam_id
        ))

        report = cursor.fetchone()

        if not report:

            return jsonify({
                "success": False,
                "message": "Answer sheet not found for this student and exam"
            }), 404

        # =========================================================
        # GET QUESTION-WISE ANSWERS
        # =========================================================

        cursor.execute("""
            SELECT

                sa.id,
                sa.answer_text,

                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback,
                sa.status,

                q.section,
                q.question_number,
                q.question_text,
                q.max_marks

            FROM student_answers sa

            INNER JOIN questions q
                ON sa.question_id = q.id

            WHERE
                sa.student_id = %s
                AND q.exam_id = %s
                AND q.subject_id = %s

            ORDER BY
                q.section,
                q.question_number

        """, (
            student_id,
            exam_id,
            report["subject_id"]
        ))

        answers = cursor.fetchall()

        if not answers:

            return jsonify({
                "success": False,
                "message": "No evaluated answers found"
            }), 404

        # =========================================================
        # CALCULATE SUBJECT MAXIMUM MARKS
        # =========================================================

        total_max = sum(
            float(a["max_marks"] or 0)
            for a in answers
        )  

        # =========================================================
        # REPORT FOLDER
        # =========================================================

        os.makedirs(REPORT_FOLDER, exist_ok=True)

        filename = os.path.join(
            REPORT_FOLDER,
            f"student_{student_id}_exam_{exam_id}_report.pdf"
        )

        # =========================================================
        # PAGE
        # =========================================================

        doc = SimpleDocTemplate(
            filename,
            pagesize=A4,
            rightMargin=32,
            leftMargin=32,
            topMargin=45,
            bottomMargin=45
        )

        # =========================================================
        # COLORS
        # =========================================================

        PRIMARY = colors.HexColor("#1E3A8A")
        SECONDARY = colors.HexColor("#2563EB")
        LIGHT_BLUE = colors.HexColor("#EFF6FF")
        LIGHT_GRAY = colors.HexColor("#F3F4F6")
        DARK = colors.HexColor("#1F2937")
        GREEN = colors.HexColor("#15803D")
        RED = colors.HexColor("#DC2626")
        BORDER = colors.HexColor("#D1D5DB")
        WHITE = colors.white

        # =========================================================
        # STYLES
        # =========================================================

        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            "ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=PRIMARY,
            alignment=TA_CENTER,
            spaceAfter=5
        )

        subtitle_style = ParagraphStyle(
            "Subtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            textColor=colors.HexColor("#6B7280"),
            alignment=TA_CENTER,
            spaceAfter=14
        )

        section_style = ParagraphStyle(
            "Section",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=WHITE,
            spaceBefore=8,
            spaceAfter=8
        )

        normal_style = ParagraphStyle(
            "NormalCustom",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=DARK
        )

        small_style = ParagraphStyle(
            "Small",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=DARK
        )

        small_white = ParagraphStyle(
            "SmallWhite",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=WHITE,
            alignment=TA_CENTER
        )

        # =========================================================
        # STORY
        # =========================================================

        elements = []

        # =========================================================
        # HEADER
        # =========================================================

        elements.append(
            Paragraph(
                "AI AUTOMATED ANSWER EVALUATOR",
                title_style
            )
        )

        elements.append(
            Paragraph(
                "Student Examination Evaluation Report",
                subtitle_style
            )
        )

        elements.append(
            HRFlowable(
                width="100%",
                thickness=2,
                color=PRIMARY,
                spaceBefore=2,
                spaceAfter=14
            )
        )

        # =========================================================
        # STUDENT INFORMATION
        # =========================================================

        student_data = [
            [
                Paragraph("<b>STUDENT</b>", small_style),
                Paragraph(
                    str(report["full_name"] or "-"),
                    normal_style
                ),
                Paragraph("<b>STUDENT ID</b>", small_style),
                Paragraph(
                    str(report["student_id"]),
                    normal_style
                )
            ],
            [
                Paragraph("<b>EMAIL</b>", small_style),
                Paragraph(
                    str(report["email"] or "-"),
                    normal_style
                ),
                Paragraph("<b>DEPARTMENT</b>", small_style),
                Paragraph(
                    str(report["department"] or "-"),
                    normal_style
                )
            ]
        ]

        student_table = Table(
            student_data,
            colWidths=[65, 180, 75, 180]
        )

        student_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BLUE),
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ])
        )

        elements.append(student_table)
        elements.append(Spacer(1, 14))

        # =========================================================
        # EXAM INFORMATION
        # =========================================================

        exam_header = Table(
            [[
                Paragraph(
                    "EXAMINATION DETAILS",
                    section_style
                )
            ]],
            colWidths=[500]
        )

        exam_header.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])
        )

        elements.append(exam_header)

        exam_data = [
            [
                Paragraph("<b>Exam Code</b>", small_style),
                Paragraph(str(report["exam_code"] or "-"), normal_style),

                Paragraph("<b>Exam Name</b>", small_style),
                Paragraph(str(report["exam_name"] or "-"), normal_style)
            ],
            [
                Paragraph("<b>Subject</b>", small_style),
                Paragraph(
                    f"{report['subject_code'] or '-'} - "
                    f"{report['subject_name'] or '-'}",
                    normal_style
                ),

                Paragraph("<b>Semester</b>", small_style),
                Paragraph(str(report["semester"] or "-"), normal_style)
            ],
            [
                Paragraph("<b>Exam Type</b>", small_style),
                Paragraph(str(report["exam_type"] or "-"), normal_style),

                Paragraph("<b>Maximum Marks</b>", small_style),
                Paragraph(f"{total_max:.2f}", normal_style)
            ]
        ]

        exam_table = Table(
            exam_data,
            colWidths=[75, 175, 90, 160]
        )

        exam_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_GRAY),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_GRAY),
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ])
        )

        elements.append(exam_table)
        elements.append(Spacer(1, 16))

        # =========================================================
        # MARKS SUMMARY
        # =========================================================


        total_ai = sum(
            float(a["ai_marks"] or 0)
            for a in answers
        )

        total_teacher = sum(
            float(a["teacher_marks"] or 0)
            for a in answers
        )

        total_final = sum(
            float(
                a["final_marks"]
                if a["final_marks"] is not None
                else (
                    a["teacher_marks"]
                    if a["teacher_marks"] is not None
                    else (
                        a["ai_marks"]
                        if a["ai_marks"] is not None
                        else 0
                    )
                )
            )
            for a in answers
        )

        percentage = (
            (total_final / total_max) * 100
            if total_max > 0
            else 0
        )

        # =========================================================
        # PASS / FAIL
        # =========================================================

        # Use the exam pass percentage.
        # Example: pass_marks = 40 means 40% passing.
        pass_percentage = float(report["pass_marks"] or 40)

        required_pass_marks = (total_max * pass_percentage) / 100

        result_status = (
            "PASS"
            if total_final >= required_pass_marks
            else "FAIL"
        )

        result_color = (
            GREEN
            if result_status == "PASS"
            else RED
        )

        summary_data = [
            [
                Paragraph("MAX MARKS", small_white),
                Paragraph("AI MARKS", small_white),
                Paragraph("TEACHER MARKS", small_white),
                Paragraph("FINAL MARKS", small_white),
                Paragraph("PERCENTAGE", small_white),
                Paragraph("RESULT", small_white)
            ],
            [
                Paragraph(
                    f"<b>{total_max:.2f}</b>",
                    normal_style
                ),
                Paragraph(
                    f"<b>{total_ai:.2f}</b>",
                    normal_style
                ),
                Paragraph(
                    f"<b>{total_teacher:.2f}</b>",
                    normal_style
                ),
                Paragraph(
                    f"<b>{total_final:.2f}</b>",
                    normal_style
                ),
                Paragraph(
                    f"<b>{percentage:.2f}%</b>",
                    normal_style
                ),
                Paragraph(
                    f"<b>{result_status}</b>",
                    ParagraphStyle(
                        "Result",
                        parent=normal_style,
                        textColor=result_color,
                        alignment=TA_CENTER
                    )
                )
            ]
        ]

        summary_table = Table(
            summary_data,
            colWidths=[
                82, 82, 82, 82, 82, 90
            ]
        )

        summary_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
                ("BACKGROUND", (0, 1), (-1, 1), LIGHT_BLUE),
                ("BOX", (0, 0), (-1, -1), 1, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ])
        )

        elements.append(summary_table)
        elements.append(Spacer(1, 18))

        # =========================================================
        # QUESTION-WISE EVALUATION HEADER
        # =========================================================

        question_header = Table(
            [[
                Paragraph(
                    "QUESTION-WISE EVALUATION",
                    section_style
                )
            ]],
            colWidths=[500]
        )

        question_header.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), PRIMARY),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ])
        )

        elements.append(question_header)

        # =========================================================
        # QUESTION TABLE
        # =========================================================

        table_data = [[
            Paragraph("SEC", small_white),
            Paragraph("Q.NO", small_white),
            Paragraph("QUESTION", small_white),
            Paragraph("MAX", small_white),
            Paragraph("AI", small_white),
            Paragraph("TEACHER", small_white),
            Paragraph("FINAL", small_white),
            Paragraph("STATUS", small_white)
        ]]

        for row in answers:

            status = row["status"] or "Pending"

            status_text = str(status)

            question_text = (
                row["question_text"]
                if row.get("question_text")
                else "-"
            )

            table_data.append([
                Paragraph(
                    str(row["section"] or "-"),
                    small_style
                ),

                Paragraph(
                    str(row["question_number"]),
                    small_style
                ),

                Paragraph(
                    str(question_text),
                    small_style
                ),

                Paragraph(
                    f"{float(row['max_marks'] or 0):.2f}",
                    small_style
                ),

                Paragraph(
                    f"{float(row['ai_marks'] or 0):.2f}",
                    small_style
                ),

                Paragraph(
                    f"{float(row['teacher_marks'] or 0):.2f}",
                    small_style
                ),

                Paragraph(
                    f"{float(row['final_marks'] or 0):.2f}",
                    small_style
                ),

                Paragraph(
                    status_text,
                    small_style
                )
            ])

        question_table = Table(
            table_data,
            colWidths=[
                30,
                35,
                220,
                40,
                45,
                55,
                45,
                50
            ],
            repeatRows=1
        )

        question_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
                ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),

                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),

                ("VALIGN", (0, 0), (-1, -1), "TOP"),

                ("ALIGN", (0, 0), (1, -1), "CENTER"),
                ("ALIGN", (3, 1), (-1, -1), "CENTER"),

                ("ROWBACKGROUNDS",
                 (0, 1),
                 (-1, -1),
                 [WHITE, LIGHT_GRAY]),

                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ])
        )

        elements.append(question_table)

        # =========================================================
        # FEEDBACK SECTION
        # =========================================================

        feedback_rows = []

        for row in answers:

            if row["feedback"]:

                feedback_rows.append([
                    Paragraph(
                        f"<b>{row['section']}{row['question_number']}</b>",
                        small_style
                    ),
                    Paragraph(
                        str(row["feedback"]),
                        small_style
                    )
                ])

        if feedback_rows:

            elements.append(Spacer(1, 18))

            feedback_header = Table(
                [[
                    Paragraph(
                        "TEACHER / AI FEEDBACK",
                        section_style
                    )
                ]],
                colWidths=[500]
            )

            feedback_header.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), PRIMARY),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ])
            )

            elements.append(feedback_header)

            feedback_table = Table(
                feedback_rows,
                colWidths=[45, 455]
            )

            feedback_table.setStyle(
                TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                    ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ])
            )

            elements.append(feedback_table)

        # =========================================================
        # FOOTER NOTE
        # =========================================================

        elements.append(Spacer(1, 20))

        elements.append(
            HRFlowable(
                width="100%",
                thickness=0.7,
                color=BORDER,
                spaceBefore=5,
                spaceAfter=8
            )
        )

        elements.append(
            Paragraph(
                "This report was generated automatically by the "
                "AI Automated Answer Evaluator.",
                ParagraphStyle(
                    "FooterNote",
                    parent=small_style,
                    alignment=TA_CENTER,
                    textColor=colors.HexColor("#6B7280")
                )
            )
        )

        # =========================================================
        # PAGE HEADER / FOOTER
        # =========================================================

        def draw_page(canvas, doc):

            canvas.saveState()

            width, height = A4

            # Top line
            canvas.setStrokeColor(PRIMARY)
            canvas.setLineWidth(2)
            canvas.line(
                32,
                height - 28,
                width - 32,
                height - 28
            )

            # Footer
            canvas.setStrokeColor(BORDER)
            canvas.setLineWidth(0.5)

            canvas.line(
                32,
                30,
                width - 32,
                30
            )

            canvas.setFont(
                "Helvetica",
                7
            )

            canvas.setFillColor(
                colors.HexColor("#6B7280")
            )

            canvas.drawString(
                32,
                18,
                "AI Automated Answer Evaluator"
            )

            canvas.drawRightString(
                width - 32,
                18,
                f"Page {doc.page}"
            )

            canvas.restoreState()

        # =========================================================
        # BUILD PDF
        # =========================================================

        doc.build(
            elements,
            onFirstPage=draw_page,
            onLaterPages=draw_page
        )

        return send_file(
            filename,
            as_attachment=True,
            download_name=os.path.basename(filename)
        )

    except Exception as e:

        print(
            "REPORT PDF ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to generate report PDF",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()


@app.route("/student_report_excel/<int:student_id>", methods=["GET"])
@token_required
@role_required("admin", "teacher")
def student_report_excel(student_id):
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                u.full_name,
                d.name AS department,
                s.subject_name,
                e.exam_name,
                q.question_number,
                sa.ai_marks,
                sa.teacher_marks,
                sa.final_marks,
                sa.feedback,
                sa.status
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            LEFT JOIN departments d ON u.department_id = d.id
            JOIN questions q ON sa.question_id = q.id
            JOIN exams e ON q.exam_id = e.id
            JOIN subjects s ON q.subject_id = s.id
            WHERE sa.student_id=%s
            ORDER BY e.exam_name, q.question_number
        """, (student_id,))
        report = cursor.fetchall()

        if not report:
            return jsonify({"success": False, "message": "No report found"}), 404

        wb = Workbook()
        ws = wb.active
        ws.title = "Student Report"
        ws.append([
            "Student Name", "Department", "Exam", "Subject",
            "Question No", "AI Marks", "Teacher Marks", "Final Marks", "Feedback", "Status"
        ])
        for row in report:
            ws.append([
                row["full_name"], row["department"], row["exam_name"], row["subject_name"],
                row["question_number"], row["ai_marks"], row["teacher_marks"], row["final_marks"],
                row["feedback"], row["status"]
            ])

        os.makedirs(REPORT_FOLDER, exist_ok=True)
        filename = os.path.join(REPORT_FOLDER, f"student_{student_id}_report.xlsx")
        wb.save(filename)
        return send_file(filename, as_attachment=True)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/admin/recent_activity", methods=["GET"])
@token_required
@role_required("admin")
def recent_activity():
    conn = None
    cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                u.full_name,
                sa.status,
                sa.final_marks,
                sa.submitted_at
            FROM student_answers sa
            JOIN users u ON sa.student_id = u.id
            ORDER BY sa.submitted_at DESC
            LIMIT 10
        """)
        activity = cursor.fetchall()
        for row in activity:
            if row.get("final_marks") is not None:
                row["final_marks"] = float(row["final_marks"])
            if row.get("submitted_at") is not None:
                row["submitted_at"] = str(row["submitted_at"])
        return jsonify(activity), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

# ============================================================
# OCR STUDENT ANSWER SHEET
# ============================================================

@app.route("/ocr", methods=["POST"])
@token_required
@role_required("teacher")
def ocr():

    conn = None
    cursor = None
    answer_sheet_id = None

    try:

        # ----------------------------------------------------
        # Check answer sheet ID
        # ----------------------------------------------------

        answer_sheet_id = request.form.get("answer_sheet_id")

        if not answer_sheet_id:
            return jsonify({
                "success": False,
                "message": "answer_sheet_id is required"
            }), 400

        # ----------------------------------------------------
        # Connect to database
        # ----------------------------------------------------

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ----------------------------------------------------
        # Get uploaded answer sheet
        # IMPORTANT: subject_id included
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                id,
                student_id,
                exam_id,
                subject_id,
                file_name,
                file_path,
                status,
                ocr_status
            FROM student_answer_sheets
            WHERE id=%s
        """, (answer_sheet_id,))

        answer_sheet = cursor.fetchone()

        if not answer_sheet:

            return jsonify({
                "success": False,
                "message": "Answer sheet not found"
            }), 404

        # ----------------------------------------------------
        # Get physical file path
        # ----------------------------------------------------

        relative_path = answer_sheet["file_path"]

        if not relative_path:

            return jsonify({
                "success": False,
                "message": "File path not found"
            }), 404

        filepath = os.path.join(
            app.root_path,
            relative_path
        )

        # ----------------------------------------------------
        # Check physical file
        # ----------------------------------------------------

        if not os.path.exists(filepath):

            return jsonify({
                "success": False,
                "message": "Answer sheet file does not exist"
            }), 404

        # ----------------------------------------------------
        # Update OCR status
        # ----------------------------------------------------

        cursor.execute("""
            UPDATE student_answer_sheets
            SET ocr_status='Processing'
            WHERE id=%s
        """, (answer_sheet_id,))

        conn.commit()

        # ----------------------------------------------------
        # Get file extension
        # ----------------------------------------------------

        extension = (
            os.path.splitext(filepath)[1]
            .lower()
        )

        extracted_text = ""

        # ====================================================
        # PDF OCR
        # ====================================================

        if extension == ".pdf":

            try:

                import fitz

                pdf_document = fitz.open(filepath)

                for page_number in range(
                    len(pdf_document)
                ):

                    page = pdf_document.load_page(
                        page_number
                    )

                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(2, 2)
                    )

                    image = Image.frombytes(
                        "RGB",
                        [
                            pix.width,
                            pix.height
                        ],
                        pix.samples
                    )

                    page_text = pytesseract.image_to_string(
                        image
                    )

                    extracted_text += (
                        f"\n\n--- Page "
                        f"{page_number + 1} ---\n\n"
                        f"{page_text}"
                    )

                pdf_document.close()

            except ImportError:

                cursor.execute("""
                    UPDATE student_answer_sheets
                    SET ocr_status='Failed'
                    WHERE id=%s
                """, (answer_sheet_id,))

                conn.commit()

                return jsonify({
                    "success": False,
                    "message": (
                        "PyMuPDF is not installed. "
                        "Run: pip install pymupdf"
                    )
                }), 500

        # ====================================================
        # IMAGE OCR
        # ====================================================

        elif extension in [
            ".png",
            ".jpg",
            ".jpeg"
        ]:

            image = Image.open(filepath)

            extracted_text = (
                pytesseract.image_to_string(image)
            )

        # ====================================================
        # Unsupported file
        # ====================================================

        else:

            cursor.execute("""
                UPDATE student_answer_sheets
                SET ocr_status='Failed'
                WHERE id=%s
            """, (answer_sheet_id,))

            conn.commit()

            return jsonify({
                "success": False,
                "message": (
                    "OCR supports PDF, PNG, JPG "
                    "and JPEG files"
                )
            }), 400

        # ----------------------------------------------------
        # Clean OCR text
        # ----------------------------------------------------

        extracted_text = extracted_text.strip()

        if not extracted_text:

            cursor.execute("""
                UPDATE student_answer_sheets
                SET
                    ocr_text=%s,
                    ocr_status='Failed'
                WHERE id=%s
            """, (
                extracted_text,
                answer_sheet_id
            ))

            conn.commit()

            return jsonify({
                "success": False,
                "message": "No text could be extracted from the file"
            }), 400

        # ----------------------------------------------------
        # Save OCR result
        # ----------------------------------------------------

        cursor.execute("""
            UPDATE student_answer_sheets
            SET
                ocr_text=%s,
                ocr_status='Completed',
                status='OCR Completed'
            WHERE id=%s
        """, (
            extracted_text,
            answer_sheet_id
        ))

        conn.commit()

        # ----------------------------------------------------
        # Success
        # ----------------------------------------------------

        return jsonify({
            "success": True,
            "message": "OCR completed successfully",
            "answer_sheet_id": answer_sheet_id,
            "student_id": answer_sheet["student_id"],
            "exam_id": answer_sheet["exam_id"],
            "subject_id": answer_sheet["subject_id"],
            "ocr_status": "Completed",
            "ocr_text": extracted_text
        })

    except Exception as e:

        print(
            "OCR ERROR:",
            repr(e)
        )

        if conn and cursor:

            try:

                cursor.execute("""
                    UPDATE student_answer_sheets
                    SET ocr_status='Failed'
                    WHERE id=%s
                """, (answer_sheet_id,))

                conn.commit()

            except Exception:
                pass

        return jsonify({
            "success": False,
            "message": f"OCR failed: {str(e)}"
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()


# ============================================================
# STUDENT ANSWER SHEETS
# ============================================================

ANSWER_SHEET_FOLDER = os.path.join(
    app.config["UPLOAD_FOLDER"],
    "answer_sheets"
)

os.makedirs(
    ANSWER_SHEET_FOLDER,
    exist_ok=True
)


ALLOWED_ANSWER_SHEET_EXTENSIONS = {
    "pdf",
    "png",
    "jpg",
    "jpeg"
}


def allowed_answer_sheet(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_ANSWER_SHEET_EXTENSIONS
    )


# ============================================================
# GET ALL STUDENT ANSWER SHEETS
# ============================================================

@app.route("/student-answer-sheets", methods=["GET"])
@token_required
@role_required("admin", "teacher", "student")
def get_student_answer_sheets():

    conn = None
    cursor = None

    try:

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ====================================================
        # BASE QUERY
        # ====================================================

        query = """
            SELECT
                sas.id,
                sas.student_id,
                sas.exam_id,
                sas.subject_id,
                sas.file_name,
                sas.file_path,
                sas.status,
                sas.ocr_status,
                sas.ocr_text,
                sas.ocr_confidence,
                sas.ocr_method,
                sas.page_count,
                sas.processing_error,

                u.full_name AS student_name,
                u.usn AS usn,
                u.email AS student_email,

                e.exam_code,
                e.exam_name,

                s.subject_code AS subject_code,
                s.subject_name AS subject_name

            FROM student_answer_sheets sas

            INNER JOIN users u
                ON u.id = sas.student_id

            INNER JOIN exams e
                ON e.id = sas.exam_id

            INNER JOIN subjects s
                ON s.id = sas.subject_id
        """

        params = []

        # ====================================================
        # STUDENT → ONLY OWN ANSWER SHEETS
        # ====================================================

        if request.role == "student":

            query += """
                WHERE sas.student_id = %s
            """

            params.append(request.user_id)

        # ====================================================
        # ADMIN / TEACHER → ALL ANSWER SHEETS
        # ====================================================

        query += """
            ORDER BY sas.id DESC
        """

        cursor.execute(
            query,
            tuple(params)
        )

        sheets = cursor.fetchall()

        return jsonify({
            "success": True,
            "answer_sheets": sheets
        }), 200

    except Exception as e:

        print(
            "GET ANSWER SHEETS ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to fetch answer sheets",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# UPLOAD STUDENT ANSWER SHEET
# ============================================================

@app.route("/student-answer-sheets", methods=["POST"])
@token_required
@role_required("admin", "teacher")
def upload_student_answer_sheet():

    conn = None
    cursor = None

    try:

        # ----------------------------------------------------
        # Get form data
        # ----------------------------------------------------

        exam_id = request.form.get("exam_id")
        subject_id = request.form.get("subject_id")
        student_id = request.form.get("student_id")

        if not exam_id:
            return jsonify({
                "success": False,
                "message": "exam_id is required"
            }), 400

        if not subject_id:
            return jsonify({
                "success": False,
                "message": "subject_id is required"
            }), 400

        if not student_id:
            return jsonify({
                "success": False,
                "message": "student_id is required"
            }), 400

        # ----------------------------------------------------
        # Get uploaded file
        # ----------------------------------------------------

        if "file" not in request.files:
            return jsonify({
                "success": False,
                "message": "No answer sheet file uploaded"
            }), 400

        file = request.files["file"]

        if not file or file.filename == "":
            return jsonify({
                "success": False,
                "message": "No file selected"
            }), 400

        # ----------------------------------------------------
        # Check file extension
        # ----------------------------------------------------

        if not allowed_answer_sheet(file.filename):
            return jsonify({
                "success": False,
                "message": (
                    "Only PDF, PNG, JPG and JPEG "
                    "files are allowed"
                )
            }), 400

        ext = file.filename.rsplit(".", 1)[-1].lower()
        if not validate_file_signature(file, ext):
            return jsonify({
                "success": False,
                "message": "Uploaded file content does not match its extension"
            }), 400

        # ----------------------------------------------------
        # Database connection
        # ----------------------------------------------------

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ----------------------------------------------------
        # Check student
        # ----------------------------------------------------

        cursor.execute("""
            SELECT id
            FROM users
            WHERE id=%s
            AND role='student'
        """, (student_id,))

        student = cursor.fetchone()

        if not student:
            return jsonify({
                "success": False,
                "message": "Student not found"
            }), 404

        # ----------------------------------------------------
        # Check exam
        # ----------------------------------------------------

        cursor.execute("""
            SELECT id
            FROM exams
            WHERE id=%s
        """, (exam_id,))

        exam = cursor.fetchone()

        if not exam:
            return jsonify({
                "success": False,
                "message": "Exam not found"
            }), 404

        # ----------------------------------------------------
        # Check subject
        # Subject must belong to this exam
        # ----------------------------------------------------

        cursor.execute("""
            SELECT
                es.id,
                es.exam_id,
                es.subject_id,
                s.subject_name
            FROM exam_subjects es
            INNER JOIN subjects s
                ON es.subject_id = s.id
            WHERE es.exam_id=%s
            AND es.subject_id=%s
        """, (
            exam_id,
            subject_id
        ))

        exam_subject = cursor.fetchone()

        if not exam_subject:
            return jsonify({
                "success": False,
                "message": "This subject is not assigned to the selected exam"
            }), 400

        # ----------------------------------------------------
        # Create unique filename
        # ----------------------------------------------------

        original_filename = secure_filename(file.filename)
        unique_prefix = uuid.uuid4().hex[:12]

        filename = (
            f"{student_id}_{exam_id}_{subject_id}_{unique_prefix}_{original_filename}"
        )

        os.makedirs(ANSWER_SHEET_FOLDER, exist_ok=True)
        filepath = os.path.join(ANSWER_SHEET_FOLDER, filename)
        file.save(filepath)

        with open(filepath, "rb") as _fh:
            file_hash = hashlib.sha256(_fh.read()).hexdigest()

        relative_path = os.path.join(
            "uploads",
            "answer_sheets",
            filename
        ).replace("\\", "/")

        cursor.execute("""
            INSERT INTO student_answer_sheets
            (
                student_id,
                exam_id,
                subject_id,
                file_name,
                file_path,
                file_hash,
                status,
                ocr_status,
                uploaded_by
            )
            VALUES
            (
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        """, (
            student_id,
            exam_id,
            subject_id,
            original_filename,
            relative_path,
            file_hash,
            "Uploaded",
            "Pending",
            request.user_id
        ))

        conn.commit()

        sheet_id = cursor.lastrowid

        return jsonify({
            "success": True,
            "message": "Answer sheet uploaded successfully",
            "id": sheet_id,
            "student_id": student_id,
            "exam_id": exam_id,
            "subject_id": subject_id,
            "subject_name": exam_subject["subject_name"],
            "file_name": original_filename,
            "status": "Uploaded",
            "ocr_status": "Pending"
        }), 201

    except Exception as e:

        if conn:
            conn.rollback()

        return jsonify({
            "success": False,
            "message": "Unable to upload answer sheet",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# DELETE STUDENT ANSWER SHEET
# ============================================================

@app.route("/student-answer-sheets/<int:id>", methods=["DELETE"])
@token_required
@role_required("admin", "teacher")
def delete_student_answer_sheet(id):

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        # ====================================================
        # 1. GET ANSWER SHEET DETAILS
        # ====================================================

        cursor.execute("""
            SELECT
                id,
                student_id,
                exam_id,
                subject_id,
                file_path
            FROM student_answer_sheets
            WHERE id=%s
        """, (id,))

        sheet = cursor.fetchone()

        if not sheet:
            return jsonify({
                "success": False,
                "message": "Answer sheet not found"
            }), 404

        # ====================================================
        # 2. STUDENT CAN DELETE ONLY OWN SHEET
        # ====================================================

        if request.role == "student":

            if int(sheet["student_id"]) != int(request.user_id):

                return jsonify({
                    "success": False,
                    "message": "You can delete only your own answer sheet"
                }), 403

        # ====================================================
        # 3. DELETE STUDENT ANSWERS
        #
        # student_answers does not contain answer_sheet_id.
        # Therefore use:
        # student_id + exam_id + subject_id
        # ====================================================

        cursor.execute("""
            DELETE sa
            FROM student_answers sa

            INNER JOIN questions q
                ON sa.question_id = q.id

            WHERE sa.student_id = %s
              AND q.exam_id = %s
              AND q.subject_id = %s
        """, (
            sheet["student_id"],
            sheet["exam_id"],
            sheet["subject_id"]
        ))

        deleted_answers = cursor.rowcount

        # ====================================================
        # 4. DELETE ANSWER SHEET DATABASE RECORD
        # ====================================================

        cursor.execute("""
            DELETE FROM student_answer_sheets
            WHERE id=%s
        """, (id,))

        deleted_sheet = cursor.rowcount

        # ====================================================
        # 5. COMMIT DATABASE CHANGES
        # ====================================================

        conn.commit()

        # ====================================================
        # 6. DELETE PHYSICAL FILE
        # ====================================================

        if sheet["file_path"]:

            file_path = os.path.join(
                app.root_path,
                sheet["file_path"]
            )

            file_path = os.path.normpath(file_path)

            if os.path.exists(file_path):

                try:
                    os.remove(file_path)

                except Exception as file_error:

                    print(
                        "FILE DELETE ERROR:",
                        repr(file_error)
                    )

        # ====================================================
        # 7. LOG
        # ====================================================

        print("===================================")
        print("ANSWER SHEET DELETE SUCCESS")
        print("Answer Sheet ID:", id)
        print("Student ID:", sheet["student_id"])
        print("Exam ID:", sheet["exam_id"])
        print("Subject ID:", sheet["subject_id"])
        print("Student Answers Deleted:", deleted_answers)
        print("Answer Sheet Deleted:", deleted_sheet)
        print("===================================")

        return jsonify({
            "success": True,
            "message": "Answer sheet and student answers deleted successfully",
            "deleted": {
                "student_answers": deleted_answers,
                "answer_sheet": deleted_sheet
            }
        }), 200

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "DELETE ANSWER SHEET ERROR:",
            repr(e)
        )

        return jsonify({
            "success": False,
            "message": "Unable to delete answer sheet",
            "error": str(e)
        }), 500

    finally:

        if cursor:
            cursor.close()

        if conn:
            conn.close()

# ============================================================
# PRINTED TEXT OCR
# ============================================================

def ocr_printed_image(image):
    """
    OCR for printed / typed documents.
    Uses Tesseract.
    """

    try:

        # Convert to RGB
        image = image.convert("RGB")

        # Tesseract OCR
        text = pytesseract.image_to_string(
            image,
            config="--psm 6"
        )

        return text.strip()

    except Exception as e:

        print(
            "PRINTED OCR ERROR:",
            repr(e)
        )

        raise


# ============================================================
# HANDWRITTEN TEXT OCR
# ============================================================


def ocr_handwritten_image(image):
    """
    Handwriting OCR fallback using Tesseract.
    Does not require PyTorch or TrOCR.
    """

    try:
        image = image.convert("RGB")

        # Try OCR with page segmentation mode 6
        text = pytesseract.image_to_string(
            image,
            config="--oem 3 --psm 6"
        )

        text = clean_ocr_text(text)

        if not text.strip():
            # Retry using a different page segmentation mode
            text = pytesseract.image_to_string(
                image,
                config="--oem 3 --psm 11"
            )
            text = clean_ocr_text(text)

        return text.strip()

    except Exception as e:
        print("HANDWRITING OCR ERROR:", repr(e))
        return ""

# ============================================================
# PROCESS OCR FOR STUDENT ANSWER SHEET
# ============================================================

@app.route("/student-answer-sheets/<int:id>/ocr", methods=["POST"])
@token_required
@role_required("admin", "teacher")
def process_student_answer_sheet_ocr(id):
    try:
        result = run_sheet_ocr_and_diagrams(id)
        if not result.get("success"):
            return jsonify(result), 422
        return jsonify(result), 200
    except ValueError as ve:
        msg = str(ve)
        code = 404 if "not found" in msg.lower() else 400
        return jsonify({"success": False, "message": msg}), code
    except FileNotFoundError as fnfe:
        return jsonify({"success": False, "message": str(fnfe)}), 404
    except Exception as e:
        return jsonify({
            "success": False,
            "message": "OCR processing failed",
            "error": str(e)
        }), 500


@app.route("/public/departments", methods=["GET"])
def public_departments():

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                code,
                name
            FROM departments
            ORDER BY name ASC
        """)

        departments = cursor.fetchall()

        return jsonify({
            "success": True,
            "departments": departments
        }), 200

    except Exception as e:
        print("PUBLIC DEPARTMENTS ERROR:", repr(e))

        return jsonify({
            "success": False,
            "message": "Unable to load departments",
            "error": str(e)
        }), 500

    finally:
        if cursor:
            cursor.close()

        if conn:
            conn.close()

if __name__ == "__main__":
    app.run(debug=Config.FLASK_DEBUG, port=Config.PORT)
