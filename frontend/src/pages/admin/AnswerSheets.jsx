import { useEffect, useState } from "react";
import {
  Box,
  Typography,
  Paper,
  Grid,
  TextField,
  MenuItem,
  Button,
  Divider,
  LinearProgress,
  Alert,
  Table,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
  Chip,
  IconButton,
  Tooltip,
} from "@mui/material";

import DeleteIcon from "@mui/icons-material/Delete";
import PsychologyIcon from "@mui/icons-material/Psychology";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import DocumentScannerIcon from "@mui/icons-material/DocumentScanner";

import { toast } from "react-toastify";

import examService from "../../services/examservice";
import studentService from "../../services/studentservice";
import studentAnswerSheetService from "../../services/studentAnswerSheetService";

function AnswerSheets() {
  const [exams, setExams] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [students, setStudents] = useState([]);
  const [uploadedSheets, setUploadedSheets] = useState([]);

  const [formData, setFormData] = useState({
    exam: "",
    subjectId: "",
    studentId: "",
    answerSheet: null,
  });

  const [loading, setLoading] = useState(false);
  const [loadingSheets, setLoadingSheets] = useState(false);
  const [processingId, setProcessingId] = useState(null);
  const [jobProgress, setJobProgress] = useState(null);

  // =========================================================
  // LOAD EXAMS
  // =========================================================

  const loadExams = async () => {
    try {
      const data = await examService.getExams();

      setExams(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD EXAMS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load exams"
      );
    }
  };



const loadExamSubjects = async (examId) => {
  try {
    if (!examId) {
      setSubjects([]);
      return;
    }

    const token = localStorage.getItem("token");

    const response = await fetch(
      `http://127.0.0.1:5000/exams/${examId}/subjects`,
      {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data.message ||
        data.error ||
        "Unable to load exam subjects"
      );
    }

    /*
      Only subjects that are already assigned
      to this exam are returned by this API.
    */
    setSubjects(Array.isArray(data) ? data : []);

  } catch (error) {
    console.error(
      "LOAD EXAM SUBJECTS ERROR:",
      error
    );

    setSubjects([]);

    toast.error(
      error.message ||
      "Unable to load exam subjects"
    );
  }
};

  // =========================================================
  // LOAD STUDENTS
  // =========================================================

  const loadStudents = async () => {
    try {
      const data = await studentService.getStudents();

      setStudents(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD STUDENTS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load students"
      );
    }
  };

  // =========================================================
  // LOAD ANSWER SHEETS FROM DATABASE
  // =========================================================

  const loadAnswerSheets = async () => {
    try {
      setLoadingSheets(true);

      const response =
        await studentAnswerSheetService.getAnswerSheets();

      console.log("ANSWER SHEETS RESPONSE:", response);

      const sheets =
        response?.answer_sheets ||
        response?.data?.answer_sheets ||
        response?.data ||
        [];

      setUploadedSheets(
        Array.isArray(sheets) ? sheets : []
      );

    } catch (error) {
      console.error(
        "LOAD ANSWER SHEETS ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to load answer sheets"
      );

    } finally {
      setLoadingSheets(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      await Promise.all([loadExams(), loadStudents(), loadAnswerSheets()]);
    };
    init();
  }, []);

  // =========================================================
  // FORM CHANGE
  // =========================================================

  const handleChange = (e) => {
    setFormData((prev) => ({
      ...prev,
      [e.target.name]: e.target.value,
    }));
  };

const handleExamChange = (e) => {
  const examId = e.target.value;

  setFormData((prev) => ({
    ...prev,
    exam: examId,
    subjectId: "", // Reset subject selection when exam changes
  }));

  loadExamSubjects(examId);
};

  // =========================================================
  // FILE CHANGE
  // =========================================================

  const handleFileChange = (e) => {
    const file = e.target.files?.[0] || null;

    if (!file) {
      setFormData((prev) => ({
        ...prev,
        answerSheet: null,
      }));

      return;
    }

    const allowedTypes = [
      "application/pdf",
      "image/png",
      "image/jpeg",
    ];

    if (!allowedTypes.includes(file.type)) {
      toast.error(
        "Only PDF, PNG, JPG and JPEG files are allowed"
      );

      e.target.value = "";

      setFormData((prev) => ({
        ...prev,
        answerSheet: null,
      }));

      return;
    }

    setFormData((prev) => ({
      ...prev,
      answerSheet: file,
    }));
  };

  // =========================================================
  // UPLOAD ANSWER SHEET
  // =========================================================

  const handleUpload = async () => {
    if (!formData.exam) {
      toast.error("Please select an exam");
      return;
    }

    if (!formData.subjectId) {
      toast.error("Please select a subject");
      return;
    }

    if (!formData.studentId) {
      toast.error("Please select a student");
      return;
    }

    if (!formData.answerSheet) {
      toast.error("Please select an answer sheet");
      return;
    }

    try {
      setLoading(true);

      const data = new FormData();

      data.append(
        "exam_id",
        formData.exam
      );

      data.append(
        "student_id",
        formData.studentId
      );

      data.append(
        "subject_id",
        formData.subjectId
      );

      data.append(
        "file",
        formData.answerSheet
      );

      console.log(
        "UPLOADING ANSWER SHEET:",
        {
          exam_id: formData.exam,
          student_id: formData.studentId,
          subject_id: formData.subjectId,
          file: formData.answerSheet.name,
        }
      );

      const response =
        await studentAnswerSheetService.uploadAnswerSheet(
          data
        );

      if (response.success) {
        toast.success(
          response.message ||
            "Answer Sheet Uploaded Successfully"
        );

        await loadAnswerSheets();

        setFormData({
          exam: "",
          studentId: "",
          subjectId: "",
          answerSheet: null,
        });

        const fileInput =
          document.getElementById(
            "answer-sheet-file"
          );

        if (fileInput) {
          fileInput.value = "";
        }
      } else {
        toast.error(
          response.message ||
            response.error ||
            "Unable to upload answer sheet"
        );
      }
    } catch (error) {
      console.error(
        "UPLOAD ANSWER SHEET ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to upload answer sheet"
      );
    } finally {
      setLoading(false);
    }
  };

  // =========================================================
  // PROCESS OCR
  // =========================================================
// =========================================================
// PROCESS OCR + AUTOMATIC AI EVALUATION
// =========================================================

const handleProcessOCR = async (sheet, skipAutoEval = false) => {
  if (!sheet?.id) {
    toast.error("Invalid answer sheet");
    return;
  }

  try {
    setProcessingId(sheet.id);
    setJobProgress({
      sheetId: sheet.id,
      fileName: sheet.file_name || `Sheet #${sheet.id}`,
      percent: 5,
      step: skipAutoEval
        ? "Queued OCR extraction for teacher verification..."
        : "Queued OCR, orientation/spread check, and AI evaluation...",
    });
    toast.info(
      skipAutoEval
        ? "Queued OCR extraction in background (AI grading paused until verified)..."
        : "Queued hybrid OCR, diagram detection, and AI evaluation in background..."
    );

    const shouldForceRerun = sheet.ocr_status === "Completed" && sheet.status === "Evaluated";
    const jobResp = await studentAnswerSheetService.processAsync(sheet.id, {
      skip_auto_eval: skipAutoEval,
      force_rerun: shouldForceRerun,
    });
    const jobUuid = jobResp?.job_uuid;

    if (!jobUuid) {
      throw new Error(jobResp?.message || "Unable to start background evaluation job");
    }

    // Poll job status asynchronously until Completed or Failed (non-blocking UI)
    let attempts = 0;
    while (attempts < 400) {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      attempts += 1;
      const statusResp = await studentAnswerSheetService.getJobStatus(jobUuid);
      const job = statusResp?.job;
      if (!job) break;
      setJobProgress({
        sheetId: sheet.id,
        fileName: sheet.file_name || `Sheet #${sheet.id}`,
        percent: job.progress_percent ?? 15,
        step: job.current_step || "Processing...",
      });
      if (job.status === "Completed") {
        const evalCount = job.result?.evaluation?.evaluated_count ?? 0;
        const heldCount = job.result?.evaluation?.held_for_ocr_review_count ?? 0;
        const diagCount = job.result?.ocr?.diagrams_detected ?? 0;
        if (job.result?.ocr && job.result?.ocr?.success === false) {
          throw new Error(job.result?.ocr?.message || "OCR could not extract readable text");
        }
        if (heldCount > 0 || job.result?.ocr?.has_incomplete_ocr) {
          const incPages = (job.result?.ocr?.incomplete_pages || [])
            .map((p) => `P${p.page_number}(${p.region || "full"})`)
            .join(", ");
          toast.warning(
            skipAutoEval
              ? `OCR complete (${job.result?.ocr?.page_count ?? 1} page(s)). ${incPages ? `Needs review on ${incPages}.` : "Ready in Teacher Studio."}`
              : `${evalCount} answer(s) evaluated cleanly; ${heldCount} answer(s) held for page review${incPages ? ` [${incPages}]` : ""}.`
          );
        } else {
          toast.success(
            `Completed! ${evalCount} answer(s) evaluated, ${diagCount} diagram(s) extracted.`
          );
        }
        await loadAnswerSheets();
        return;
      }
      if (job.status === "Failed") {
        throw new Error(job.error_message || "Background processing failed");
      }
    }
    toast.info("Processing is still running in the background. Refresh shortly.");
    await loadAnswerSheets();
  } catch (error) {
    console.error("OCR / AI EVALUATION ERROR:", error);
    toast.error(
      error.response?.data?.message ||
        error.message ||
        "Unable to process answer sheet"
    );
  } finally {
    setProcessingId(null);
    setJobProgress(null);
  }
};

  // =========================================================
  // DELETE ANSWER SHEET
  // =========================================================

  const handleDelete = async (id) => {
    if (
      !window.confirm(
        "Are you sure you want to delete this answer sheet?"
      )
    ) {
      return;
    }

    try {
      const response =
        await studentAnswerSheetService.deleteAnswerSheet(
          id
        );

      if (response.success) {
        toast.success(
          response.message ||
            "Answer Sheet Deleted Successfully"
        );

        await loadAnswerSheets();
      } else {
        toast.error(
          response.message ||
            response.error ||
            "Unable to delete answer sheet"
        );
      }
    } catch (error) {
      console.error(
        "DELETE ANSWER SHEET ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to delete answer sheet"
      );
    }
  };

// =========================================================
// DOWNLOAD REPORT / RESULT PDF
// =========================================================

const handleDownloadReport = async (studentId, examId) => {
  try {
    const token = localStorage.getItem("token");

    const response = await fetch(
      `http://127.0.0.1:5000/student_report_pdf/${studentId}/${examId}`,
      {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));

      throw new Error(
        errorData.message || "Unable to download report"
      );
    }

    const blob = await response.blob();

    const url = window.URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = `student_${studentId}_exam_${examId}_report.pdf`;

    document.body.appendChild(link);
    link.click();

    link.remove();

    window.URL.revokeObjectURL(url);

  } catch (error) {
    console.error("DOWNLOAD REPORT ERROR:", error);

    toast.error(
      error.message || "Unable to download report"
    );
  }
};

  // =========================================================
  // STATUS COLOR
  // =========================================================

  const getStatusColor = (status) => {
    if (!status) {
      return "default";
    }

    const value = status.toLowerCase();

    if (
      value.includes("completed") ||
      value.includes("evaluated")
    ) {
      return "success";
    }

    if (
      value.includes("processing") ||
      value.includes("pending") ||
      value.includes("review")
    ) {
      return "warning";
    }

    if (
      value.includes("failed") ||
      value.includes("error")
    ) {
      return "error";
    }

    return "info";
  };

  // =========================================================
  // UI
  // =========================================================

  return (
    <Box>

      {/* =====================================================
          PAGE TITLE
          ===================================================== */}

      <Typography
        variant="h4"
        fontWeight="bold"
        sx={{ mb: 3 }}
      >
        Answer Sheets
      </Typography>

      {/* =====================================================
          UPLOAD FORM
          ===================================================== */}

      <Paper
        elevation={2}
        sx={{
          p: 3,
          maxWidth: 900,
          mb: 4,
        }}
      >

        <Typography
          variant="h6"
          fontWeight="bold"
          sx={{ mb: 2 }}
        >
          Upload Student Answer Sheet
        </Typography>

        <Divider sx={{ mb: 3 }} />

        <Grid container spacing={3}>

          {/* =================================================
              EXAM
              ================================================= */}

          <Grid size={{ xs: 12, sm: 6 }}>

            <TextField
              select
              fullWidth
              label="Exam"
              name="exam"
              value={formData.exam}
              onChange={handleExamChange}
            >

              {exams.map((exam) => (

                <MenuItem
                  key={exam.id}
                  value={exam.id}
                >
                  {exam.exam_name ||
                    `Exam ${exam.id}`}
                </MenuItem>

              ))}

            </TextField>

          </Grid>

<Grid size={{ xs: 12, sm: 6 }}>
  <TextField
    select
    fullWidth
    label="Subject"
    name="subjectId"
    value={formData.subjectId}
    onChange={handleChange}
    disabled={!formData.exam}
  >
    <MenuItem value="">
      Select Subject
    </MenuItem>

    {subjects
      .filter(
        (subject) =>
          subject.question_paper_status === "Added"
      )
      .map((subject) => (
        <MenuItem
          key={subject.subject_id || subject.id}
          value={subject.subject_id || subject.id}
        >
          {subject.subject_code
            ? `${subject.subject_code} - `
            : ""}
          {subject.subject_name}
        </MenuItem>
      ))}
  </TextField>
</Grid>




          {/* =================================================
              STUDENT
              ================================================= */}

          <Grid size={{ xs: 12, sm: 6 }}>

            <TextField
              select
              fullWidth
              label="Student"
              name="studentId"
              value={formData.studentId}
              onChange={handleChange}
            >

              {students.map((student) => (

                <MenuItem
                  key={student.id}
                  value={student.id}
                >

                  {student.usn
                    ? `${student.usn} - `
                    : ""}

                  {student.full_name}

                </MenuItem>

              ))}

            </TextField>

          </Grid>

          {/* =================================================
              FILE
              ================================================= */}

          <Grid size={{ xs: 12 }}>

            <Typography
              variant="subtitle1"
              fontWeight="bold"
              sx={{ mb: 1 }}
            >
              Student Answer Sheet
            </Typography>

            <Button
              variant="outlined"
              component="label"
              fullWidth
            >
              Choose Answer Sheet

              <input
                id="answer-sheet-file"
                hidden
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={handleFileChange}
              />

            </Button>

            {formData.answerSheet && (

              <Typography
                variant="body2"
                sx={{
                  mt: 1,
                  wordBreak: "break-word",
                }}
              >
                Selected file:{" "}
                <b>
                  {formData.answerSheet.name}
                </b>
              </Typography>

            )}

          </Grid>

          {/* =================================================
              UPLOAD BUTTON
              ================================================= */}

          <Grid size={{ xs: 12 }}>

            <Button
              variant="contained"
              size="large"
              fullWidth
              onClick={handleUpload}
              disabled={loading}
            >

              {loading
                ? "Uploading..."
                : "Upload Answer Sheet"}

            </Button>

          </Grid>

        </Grid>

      </Paper>

      {/* =====================================================
          UPLOADED SHEETS
          ===================================================== */}

      <Typography
        variant="h6"
        fontWeight="bold"
        sx={{ mb: 2 }}
      >
        Uploaded Answer Sheets
      </Typography>

      {jobProgress && (
        <Alert severity="info" sx={{ mb: 2 }}>
          <Typography variant="body2" fontWeight="bold" sx={{ mb: 0.75 }}>
            Processing {jobProgress.fileName} — {jobProgress.percent}%: {jobProgress.step}
          </Typography>
          <LinearProgress variant="determinate" value={Math.min(100, Math.max(0, jobProgress.percent))} />
        </Alert>
      )}

      <Table
        component={Paper}
        sx={{
          minWidth: 1000,
        }}
      >

        <TableHead>

          <TableRow>

            <TableCell>
              <b>Student ID / USN</b>
            </TableCell>

            <TableCell>
              <b>Student</b>
            </TableCell>

            <TableCell>
              <b>Exam</b>
            </TableCell>

            <TableCell>
              <b>Subject</b>
            </TableCell>

            <TableCell>
              <b>Answer Sheet</b>
            </TableCell>

            <TableCell>
              <b>OCR Status</b>
            </TableCell>

            <TableCell>
              <b>Status</b>
            </TableCell>

            <TableCell align="center">
              <b>Action</b>
            </TableCell>

          </TableRow>

        </TableHead>

        <TableBody>

          {/* =================================================
              LOADING
              ================================================= */}

          {loadingSheets && (

            <TableRow>

              <TableCell
                colSpan={8}
                align="center"
              >
                Loading answer sheets...
              </TableCell>

            </TableRow>

          )}

          {/* =================================================
              DATA
              ================================================= */}

          {!loadingSheets &&
            uploadedSheets.map((sheet) => (

              <TableRow
                key={sheet.id}
              >

                {/* STUDENT ID / USN */}

                <TableCell>
                  {sheet.usn ||
                    sheet.student_id ||
                    "-"}
                </TableCell>

                {/* STUDENT */}

                <TableCell>
                  {sheet.student_name || "-"}
                </TableCell>

                {/* EXAM */}

                <TableCell>
                  {sheet.exam_name || "-"}
                </TableCell>

                {/* SUBJECT */}

                <TableCell>
                  {sheet.subject_name || "-"}
                </TableCell>

                {/* FILE */}

                <TableCell
                  sx={{
                    maxWidth: 220,
                    wordBreak: "break-word",
                  }}
                >
                  {sheet.file_name || "-"}
                </TableCell>

                {/* OCR STATUS */}

                <TableCell>

                  <Chip
                    label={
                      sheet.ocr_status ||
                      "Pending"
                    }
                    color={getStatusColor(
                      sheet.ocr_status
                    )}
                    size="small"
                  />

                </TableCell>

                {/* STATUS */}

                <TableCell>

                  <Chip
                    label={
                      sheet.status ||
                      "Uploaded"
                    }
                    color={getStatusColor(
                      sheet.status
                    )}
                    size="small"
                  />
                  {sheet.processing_error && (
                    <Typography variant="caption" color={sheet.ocr_status === "Failed" ? "error" : "warning.dark"} display="block" sx={{ mt: 0.5, maxWidth: 220 }}>
                      {sheet.processing_error}
                    </Typography>
                  )}

                </TableCell>

                {/* ACTIONS */}

                <TableCell align="center">

                  {/* OCR ONLY (VERIFY IN TEACHER STUDIO FIRST) */}

                  <Tooltip title="Run Hybrid OCR Only (Verify Uncertain Words Before AI Grading)">
                    <span>
                      <IconButton
                        color="secondary"
                        disabled={processingId === sheet.id}
                        onClick={() => handleProcessOCR(sheet, true)}
                      >
                        <DocumentScannerIcon />
                      </IconButton>
                    </span>
                  </Tooltip>

                  {/* OCR + EVALUATE */}

                  <Tooltip title={sheet.ocr_status === "Completed" ? "Re-run Hybrid OCR & AI Evaluation" : "Process OCR & AI Evaluation"}>
                    <span>
                      <IconButton
                        color="primary"
                        disabled={processingId === sheet.id}
                        onClick={() => handleProcessOCR(sheet, false)}
                      >
                        <PsychologyIcon />
                      </IconButton>
                    </span>
                  </Tooltip>

                  {/* REPORT / RESULT */}

                  <Tooltip title="Download Report">

                    <IconButton
                      color="success"
                     onClick={() =>
                      handleDownloadReport(
                        sheet.student_id,
                        sheet.exam_id
                      )
                    }
                  >

                    <PictureAsPdfIcon />

                  </IconButton>

                </Tooltip>

                  {/* DELETE */}

                  <Tooltip title="Delete">

                    <IconButton
                      color="error"
                      disabled={
                        processingId === sheet.id
                      }
                      onClick={() =>
                        handleDelete(sheet.id)
                      }
                    >

                      <DeleteIcon />

                    </IconButton>

                  </Tooltip>

                </TableCell>

              </TableRow>

            ))}

          {/* =================================================
              EMPTY
              ================================================= */}

          {!loadingSheets &&
            uploadedSheets.length === 0 && (

              <TableRow>

                <TableCell
                  colSpan={8}
                  align="center"
                >
                  No answer sheets uploaded yet.
                </TableCell>

              </TableRow>

            )}

        </TableBody>

      </Table>

    </Box>
  );
}

export default AnswerSheets;