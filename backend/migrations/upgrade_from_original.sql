-- Additive, Non-Destructive Schema Upgrade Migration
-- Upgrades the original ai_evaluator_new.sql schema to support all upgraded
-- OCR, diagram extraction, AI evaluation, teacher workspace, audit log, and async job features.
-- Preserves all original tables (including password_reset_tokens), original columns
-- (including student_answers.answer_image and results.generated_at), and all existing rows/IDs.
-- Compatible with MariaDB 10.4+ (XAMPP).

-- ---------------------------------------------------------------------------
-- 1. Upgrade existing tables in-place (additive / lossless widening only)
-- ---------------------------------------------------------------------------

ALTER TABLE teachers
    ADD COLUMN IF NOT EXISTS user_id INT(11) NULL AFTER id;

CREATE INDEX IF NOT EXISTS idx_teachers_user_id ON teachers(user_id);

-- Backfill teachers.user_id strictly from verified existing user accounts with matching email
UPDATE teachers t
INNER JOIN users u
    ON LOWER(t.email) = LOWER(u.email)
   AND u.role = 'teacher'
SET t.user_id = u.id
WHERE t.user_id IS NULL;

-- Allow both original ('Theory','Lab') and upgraded ('Core') subject types
ALTER TABLE subjects
    MODIFY COLUMN type VARCHAR(50) NOT NULL DEFAULT 'Theory';

ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS marking_criteria_json LONGTEXT NULL AFTER max_marks,
    ADD COLUMN IF NOT EXISTS diagram_expected TINYINT(1) NOT NULL DEFAULT 0 AFTER marking_criteria_json,
    ADD COLUMN IF NOT EXISTS diagram_marks DECIMAL(8,2) NOT NULL DEFAULT 0.00 AFTER diagram_expected,
    ADD COLUMN IF NOT EXISTS academic_level VARCHAR(64) NULL DEFAULT 'Undergraduate' AFTER diagram_marks;

ALTER TABLE student_answer_sheets
    MODIFY COLUMN status VARCHAR(50) NOT NULL DEFAULT 'Uploaded',
    MODIFY COLUMN ocr_status VARCHAR(50) NOT NULL DEFAULT 'Pending',
    ADD COLUMN IF NOT EXISTS ocr_confidence DECIMAL(5,2) NULL AFTER ocr_text,
    ADD COLUMN IF NOT EXISTS ocr_method VARCHAR(64) NULL AFTER ocr_confidence,
    ADD COLUMN IF NOT EXISTS page_count INT(11) NULL DEFAULT 1 AFTER ocr_method,
    ADD COLUMN IF NOT EXISTS file_hash VARCHAR(64) NULL AFTER page_count,
    ADD COLUMN IF NOT EXISTS processing_error TEXT NULL AFTER file_hash;

CREATE INDEX IF NOT EXISTS idx_sas_hash ON student_answer_sheets(file_hash);

-- Preserve student_answers.answer_image and widen status + feedback cleanly
ALTER TABLE student_answers
    ADD COLUMN IF NOT EXISTS answer_sheet_id INT(11) NULL AFTER question_id,
    ADD COLUMN IF NOT EXISTS ocr_corrected_text LONGTEXT NULL AFTER answer_text,
    ADD COLUMN IF NOT EXISTS ocr_confidence DECIMAL(5,2) NULL AFTER ocr_corrected_text,
    ADD COLUMN IF NOT EXISTS ocr_flagged_regions_json LONGTEXT NULL AFTER ocr_confidence,
    ADD COLUMN IF NOT EXISTS page_number INT(11) NULL AFTER ocr_flagged_regions_json,
    ADD COLUMN IF NOT EXISTS bbox_json TEXT NULL AFTER page_number,
    ADD COLUMN IF NOT EXISTS diagram_marks DECIMAL(8,2) NULL AFTER ai_marks,
    MODIFY COLUMN feedback LONGTEXT NULL,
    ADD COLUMN IF NOT EXISTS ai_explanation LONGTEXT NULL AFTER feedback,
    ADD COLUMN IF NOT EXISTS ai_confidence DECIMAL(5,3) NULL AFTER ai_explanation,
    ADD COLUMN IF NOT EXISTS correct_concepts_json LONGTEXT NULL AFTER ai_confidence,
    ADD COLUMN IF NOT EXISTS incorrect_concepts_json LONGTEXT NULL AFTER correct_concepts_json,
    ADD COLUMN IF NOT EXISTS missing_concepts_json LONGTEXT NULL AFTER incorrect_concepts_json,
    ADD COLUMN IF NOT EXISTS alternative_answers_json LONGTEXT NULL AFTER missing_concepts_json,
    ADD COLUMN IF NOT EXISTS needs_review TINYINT(1) NOT NULL DEFAULT 0 AFTER alternative_answers_json,
    MODIFY COLUMN status ENUM('Pending','AI Evaluated','Teacher Reviewed','Teacher Approved') NOT NULL DEFAULT 'Pending',
    ADD COLUMN IF NOT EXISTS reviewed_by INT(11) NULL AFTER status,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMP NULL AFTER reviewed_by,
    ADD COLUMN IF NOT EXISTS evaluation_version VARCHAR(32) NULL AFTER reviewed_at,
    ADD COLUMN IF NOT EXISTS answer_hash VARCHAR(64) NULL AFTER evaluation_version;

CREATE INDEX IF NOT EXISTS idx_sa_sheet ON student_answers(answer_sheet_id);

-- Link pre-existing student_answers rows to their verified matching uploaded answer sheet
UPDATE student_answers sa
INNER JOIN questions q ON sa.question_id = q.id
SET sa.answer_sheet_id = (
    SELECT MAX(sas.id)
    FROM student_answer_sheets sas
    WHERE sas.student_id = sa.student_id
      AND sas.exam_id = q.exam_id
      AND sas.subject_id = q.subject_id
)
WHERE sa.answer_sheet_id IS NULL;

-- Preserve results.generated_at and widen result_status cleanly
ALTER TABLE results
    MODIFY COLUMN result_status VARCHAR(32) NULL DEFAULT 'Pending',
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP AFTER generated_at,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP AFTER created_at;

-- ---------------------------------------------------------------------------
-- 2. Create upgraded tables (matching original int(11) PKs & utf8mb4_general_ci)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS answer_sheet_pages (
    id INT(11) NOT NULL AUTO_INCREMENT,
    answer_sheet_id INT(11) NOT NULL,
    page_number INT(11) NOT NULL,
    image_path VARCHAR(500) NOT NULL,
    preprocessed_image_path VARCHAR(500) NULL,
    ocr_text LONGTEXT NULL,
    ocr_confidence DECIMAL(5,2) NULL,
    ocr_method VARCHAR(64) NULL,
    blocks_json LONGTEXT NULL,
    rotation_applied DECIMAL(6,2) NULL DEFAULT 0.00,
    width INT(11) NULL,
    height INT(11) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_sheet_page (answer_sheet_id, page_number),
    CONSTRAINT fk_asp_sheet FOREIGN KEY (answer_sheet_id)
        REFERENCES student_answer_sheets(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS answer_diagrams (
    id INT(11) NOT NULL AUTO_INCREMENT,
    answer_sheet_id INT(11) NOT NULL,
    student_answer_id INT(11) NULL,
    question_id INT(11) NULL,
    page_number INT(11) NOT NULL,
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
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_diag_sheet (answer_sheet_id),
    INDEX idx_diag_answer (student_answer_id),
    CONSTRAINT fk_diag_sheet FOREIGN KEY (answer_sheet_id)
        REFERENCES student_answer_sheets(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS mark_audit_logs (
    id INT(11) NOT NULL AUTO_INCREMENT,
    student_answer_id INT(11) NOT NULL,
    changed_by_user_id INT(11) NULL,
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
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_audit_answer (student_answer_id),
    CONSTRAINT fk_audit_answer FOREIGN KEY (student_answer_id)
        REFERENCES student_answers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS evaluation_jobs (
    id INT(11) NOT NULL AUTO_INCREMENT,
    job_uuid VARCHAR(64) NOT NULL,
    answer_sheet_id INT(11) NOT NULL,
    job_type VARCHAR(64) NOT NULL DEFAULT 'ocr_and_evaluate',
    status VARCHAR(32) NOT NULL DEFAULT 'Queued',
    progress_percent INT(11) NOT NULL DEFAULT 0,
    current_step VARCHAR(255) NULL,
    result_json LONGTEXT NULL,
    error_message TEXT NULL,
    created_by INT(11) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_job_uuid (job_uuid),
    INDEX idx_jobs_sheet (answer_sheet_id),
    INDEX idx_jobs_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
