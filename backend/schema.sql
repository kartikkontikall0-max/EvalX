-- Canonical Database Schema & Upgrade Migrations for AI Answer Sheet Evaluator
-- Compatible with MySQL 8+ and MariaDB 10.4+

CREATE DATABASE IF NOT EXISTS ai_evaluator_new
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_evaluator_new;

CREATE TABLE IF NOT EXISTS departments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(150) NOT NULL,
    hod VARCHAR(150) NULL,
    description TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(191) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    role ENUM('admin', 'teacher', 'student') NOT NULL DEFAULT 'student',
    department_id INT NULL,
    phone VARCHAR(32) NULL,
    usn VARCHAR(64) NULL UNIQUE,
    semester INT NULL,
    section VARCHAR(16) NULL,
    admission_year INT NULL,
    parent_name VARCHAR(150) NULL,
    parent_phone VARCHAR(32) NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_dept (department_id),
    CONSTRAINT fk_users_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS teachers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    teacher_id VARCHAR(64) NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(191) NOT NULL UNIQUE,
    phone VARCHAR(32) NULL,
    department_id INT NULL,
    designation VARCHAR(120) NULL,
    experience INT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_teachers_user_id (user_id),
    CONSTRAINT fk_teachers_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS subjects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    subject_code VARCHAR(32) NOT NULL UNIQUE,
    subject_name VARCHAR(150) NOT NULL,
    semester INT NULL,
    department_id INT NULL,
    credits INT NULL DEFAULT 4,
    teacher_id INT NULL,
    type VARCHAR(50) NULL DEFAULT 'Core',
    status VARCHAR(32) NOT NULL DEFAULT 'Active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_subjects_dept (department_id),
    CONSTRAINT fk_subjects_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL,
    CONSTRAINT fk_subjects_teacher FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS exams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_code VARCHAR(64) NOT NULL UNIQUE,
    exam_name VARCHAR(200) NOT NULL,
    exam_type VARCHAR(64) NULL DEFAULT 'Theory',
    semester INT NULL,
    department_id INT NULL,
    subject_id INT NULL,
    total_marks DECIMAL(8,2) NOT NULL DEFAULT 100.00,
    pass_marks DECIMAL(8,2) NOT NULL DEFAULT 40.00,
    status VARCHAR(32) NOT NULL DEFAULT 'Upcoming',
    created_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_exams_dept (department_id),
    CONSTRAINT fk_exams_dept FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS exam_subjects (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    subject_id INT NOT NULL,
    teacher_id INT NULL,
    exam_date DATE NULL,
    start_time TIME NULL,
    end_time TIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_exam_subject (exam_id, subject_id),
    INDEX idx_es_teacher (teacher_id),
    CONSTRAINT fk_es_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_es_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
    CONSTRAINT fk_es_teacher FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS question_papers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    subject_id INT NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    model_answer_file_name VARCHAR(255) NULL,
    model_answer_file_path VARCHAR(500) NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Uploaded',
    uploaded_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_qp_exam_sub (exam_id, subject_id),
    CONSTRAINT fk_qp_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_qp_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS questions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exam_id INT NOT NULL,
    subject_id INT NOT NULL,
    section VARCHAR(16) NOT NULL DEFAULT 'A',
    question_number INT NOT NULL,
    question_text TEXT NOT NULL,
    model_answer LONGTEXT NULL,
    max_marks DECIMAL(8,2) NOT NULL DEFAULT 5.00,
    marking_criteria_json LONGTEXT NULL,
    diagram_expected TINYINT(1) NOT NULL DEFAULT 0,
    diagram_marks DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    academic_level VARCHAR(64) NULL DEFAULT 'Undergraduate',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_q_exam_sub (exam_id, subject_id),
    INDEX idx_q_lookup (exam_id, subject_id, section, question_number),
    CONSTRAINT fk_q_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_q_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS student_answer_sheets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    exam_id INT NOT NULL,
    subject_id INT NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Uploaded',
    ocr_status VARCHAR(50) NOT NULL DEFAULT 'Pending',
    ocr_text LONGTEXT NULL,
    ocr_confidence DECIMAL(5,2) NULL,
    ocr_method VARCHAR(64) NULL,
    page_count INT NULL DEFAULT 1,
    file_hash VARCHAR(64) NULL,
    processing_error TEXT NULL,
    uploaded_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_sas_student_exam_sub (student_id, exam_id, subject_id),
    INDEX idx_sas_hash (file_hash),
    CONSTRAINT fk_sas_student FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sas_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_sas_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS student_answers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    question_id INT NOT NULL,
    answer_sheet_id INT NULL,
    answer_text LONGTEXT NULL,
    ocr_corrected_text LONGTEXT NULL,
    ocr_confidence DECIMAL(5,2) NULL,
    ocr_flagged_regions_json LONGTEXT NULL,
    page_number INT NULL,
    bbox_json TEXT NULL,
    ai_marks DECIMAL(8,2) NULL,
    diagram_marks DECIMAL(8,2) NULL,
    teacher_marks DECIMAL(8,2) NULL,
    final_marks DECIMAL(8,2) NULL,
    feedback LONGTEXT NULL,
    ai_explanation LONGTEXT NULL,
    ai_confidence DECIMAL(5,3) NULL,
    correct_concepts_json LONGTEXT NULL,
    incorrect_concepts_json LONGTEXT NULL,
    missing_concepts_json LONGTEXT NULL,
    alternative_answers_json LONGTEXT NULL,
    needs_review TINYINT(1) NOT NULL DEFAULT 0,
    status VARCHAR(50) NOT NULL DEFAULT 'Pending',
    reviewed_by INT NULL,
    reviewed_at TIMESTAMP NULL,
    evaluation_version VARCHAR(32) NULL,
    answer_hash VARCHAR(64) NULL,
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_sa_student_q (student_id, question_id),
    INDEX idx_sa_sheet (answer_sheet_id),
    INDEX idx_sa_status (status),
    CONSTRAINT fk_sa_student FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_sa_question FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS answer_sheet_pages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    answer_sheet_id INT NOT NULL,
    page_number INT NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    preprocessed_image_path VARCHAR(500) NULL,
    ocr_text LONGTEXT NULL,
    ocr_confidence DECIMAL(5,2) NULL,
    ocr_method VARCHAR(64) NULL,
    blocks_json LONGTEXT NULL,
    rotation_applied DECIMAL(6,2) NULL DEFAULT 0.00,
    width INT NULL,
    height INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_sheet_page (answer_sheet_id, page_number),
    CONSTRAINT fk_asp_sheet FOREIGN KEY (answer_sheet_id) REFERENCES student_answer_sheets(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS answer_diagrams (
    id INT AUTO_INCREMENT PRIMARY KEY,
    answer_sheet_id INT NOT NULL,
    student_answer_id INT NULL,
    question_id INT NULL,
    page_number INT NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    bbox_json TEXT NOT NULL,
    detection_confidence DECIMAL(5,3) NULL,
    diagram_type VARCHAR(64) NULL,
    detected_labels_json LONGTEXT NULL,
    ai_evaluation_json LONGTEXT NULL,
    ai_suggested_marks DECIMAL(8,2) NULL,
    max_diagram_marks DECIMAL(8,2) NULL,
    teacher_marks DECIMAL(8,2) NULL,
    teacher_notes TEXT NULL,
    is_relevant TINYINT(1) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_diag_sheet (answer_sheet_id),
    INDEX idx_diag_answer (student_answer_id),
    CONSTRAINT fk_diag_sheet FOREIGN KEY (answer_sheet_id) REFERENCES student_answer_sheets(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS revaluation_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    exam_id INT NOT NULL,
    subject_id INT NOT NULL,
    answer_sheet_id INT NOT NULL,
    reason TEXT NOT NULL,
    original_marks DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    revaluation_marks DECIMAL(8,2) NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'Pending',
    teacher_id INT NULL,
    teacher_feedback TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TIMESTAMP NULL,
    INDEX idx_rr_student (student_id),
    INDEX idx_rr_exam_sub_status (exam_id, subject_id, status),
    CONSTRAINT fk_rr_student FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_rr_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
    CONSTRAINT fk_rr_subject FOREIGN KEY (subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
    CONSTRAINT fk_rr_sheet FOREIGN KEY (answer_sheet_id) REFERENCES student_answer_sheets(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    exam_id INT NOT NULL,
    total_ai_marks DECIMAL(8,2) NULL DEFAULT 0.00,
    total_teacher_marks DECIMAL(8,2) NULL DEFAULT 0.00,
    final_marks DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    percentage DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    result_status VARCHAR(32) NOT NULL DEFAULT 'Pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_result_student_exam (student_id, exam_id),
    CONSTRAINT fk_res_student FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_res_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS mark_audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    student_answer_id INT NOT NULL,
    changed_by_user_id INT NULL,
    changed_by_role VARCHAR(32) NULL,
    action VARCHAR(64) NOT NULL,
    old_ai_marks DECIMAL(8,2) NULL,
    new_ai_marks DECIMAL(8,2) NULL,
    old_teacher_marks DECIMAL(8,2) NULL,
    new_teacher_marks DECIMAL(8,2) NULL,
    old_final_marks DECIMAL(8,2) NULL,
    new_final_marks DECIMAL(8,2) NULL,
    old_status VARCHAR(50) NULL,
    new_status VARCHAR(50) NULL,
    comment TEXT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_answer (student_answer_id),
    CONSTRAINT fk_audit_answer FOREIGN KEY (student_answer_id) REFERENCES student_answers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS evaluation_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    job_uuid VARCHAR(64) NOT NULL UNIQUE,
    answer_sheet_id INT NOT NULL,
    job_type VARCHAR(64) NOT NULL DEFAULT 'ocr_and_evaluate',
    status VARCHAR(32) NOT NULL DEFAULT 'Queued',
    progress_percent INT NOT NULL DEFAULT 0,
    current_step VARCHAR(255) NULL,
    result_json LONGTEXT NULL,
    error_message TEXT NULL,
    created_by INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_jobs_sheet (answer_sheet_id),
    INDEX idx_jobs_status (status)
) ENGINE=InnoDB;
