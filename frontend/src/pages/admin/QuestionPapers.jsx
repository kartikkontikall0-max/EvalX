import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  MenuItem,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";

import DeleteIcon from "@mui/icons-material/Delete";
import VisibilityIcon from "@mui/icons-material/Visibility";

import { toast } from "react-toastify";

import examService from "../../services/examservice";
import questionPaperService from "../../services/questionPaperService";

const ALLOWED_EXTENSIONS = new Set(["pdf", "docx"]);

function getExtension(filename) {
  const parts = String(filename || "").split(".");
  return parts.length > 1 ? parts.pop().toLowerCase() : "";
}

function QuestionPapers() {
  const location = useLocation();
  const navigate = useNavigate();

  const selectedExam = location.state?.exam;
  const selectedSubject = location.state?.subject;

  const [exams, setExams] = useState([]);
  const [assignedSubjects, setAssignedSubjects] = useState([]);
  const [subjectsLoading, setSubjectsLoading] = useState(false);
  const [questionPapers, setQuestionPapers] = useState([]);

  const [examId, setExamId] = useState(
    selectedExam?.id ? String(selectedExam.id) : ""
  );
  const [subjectId, setSubjectId] = useState(
    selectedSubject?.subject_id
      ? String(selectedSubject.subject_id)
      : selectedSubject?.id
        ? String(selectedSubject.id)
        : ""
  );

  const [questionPaperFile, setQuestionPaperFile] = useState(null);
  const [modelAnswerFile, setModelAnswerFile] = useState(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selectedPaper, setSelectedPaper] = useState(null);

  const [loading, setLoading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadSuccess, setUploadSuccess] = useState("");

  const submittingRef = useRef(false);

  const currentExamObj = useMemo(
    () => exams.find((ex) => String(ex.id) === String(examId)) || selectedExam || null,
    [exams, examId, selectedExam]
  );

  // --------------------------------------------------
  // LOAD DATA
  // --------------------------------------------------

  const loadExams = useCallback(async () => {
    try {
      const data = await examService.getExams();
      setExams(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("Unable to load exams:", error);
      toast.error("Unable to load exams");
    }
  }, []);

  const loadQuestionPapers = useCallback(async () => {
    try {
      const data = await questionPaperService.getQuestionPapers();
      setQuestionPapers(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("Unable to load question papers:", error);
      toast.error("Unable to load question papers");
    }
  }, []);

  const loadAssignedSubjects = useCallback(async (targetExamId) => {
    if (!targetExamId) {
      setAssignedSubjects([]);
      return;
    }

    try {
      setSubjectsLoading(true);
      const data = await questionPaperService.getExamSubjects(targetExamId);
      const list = Array.isArray(data) ? data : [];
      setAssignedSubjects(list);

      // Reset subject selection if it is not assigned to the newly chosen exam
      setSubjectId((prev) => {
        if (!prev) return list.length === 1 ? String(list[0].subject_id) : "";
        const stillValid = list.some(
          (item) => String(item.subject_id) === String(prev)
        );
        if (stillValid) return prev;
        return list.length === 1 ? String(list[0].subject_id) : "";
      });
    } catch (error) {
      console.error("Unable to load assigned subjects:", error);
      setAssignedSubjects([]);
      toast.error(
        error.response?.data?.message ||
          "Unable to load subjects assigned to this exam"
      );
    } finally {
      setSubjectsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExams();
    loadQuestionPapers();
  }, [loadExams, loadQuestionPapers]);

  useEffect(() => {
    loadAssignedSubjects(examId);
  }, [examId, loadAssignedSubjects]);

  // --------------------------------------------------
  // FILE HANDLERS
  // --------------------------------------------------

  const validatePickedFile = (file, label) => {
    if (!file) return false;
    const ext = getExtension(file.name);
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      const msg = `${label} must be a valid PDF or DOCX file (.${ext || "unknown"} is not supported).`;
      setUploadError(msg);
      toast.error(msg);
      return false;
    }
    if (file.size <= 0) {
      const msg = `${label} file is empty.`;
      setUploadError(msg);
      toast.error(msg);
      return false;
    }
    return true;
  };

  const handleQuestionPaperChange = (event) => {
    const file = event.target.files?.[0];
    setUploadError("");
    setUploadSuccess("");
    if (file && validatePickedFile(file, "Question paper")) {
      setQuestionPaperFile(file);
    } else if (file) {
      event.target.value = "";
      setQuestionPaperFile(null);
    }
  };

  const handleModelAnswerChange = (event) => {
    const file = event.target.files?.[0];
    setUploadError("");
    setUploadSuccess("");
    if (file && validatePickedFile(file, "Model answer")) {
      setModelAnswerFile(file);
    } else if (file) {
      event.target.value = "";
      setModelAnswerFile(null);
    }
  };

  // --------------------------------------------------
  // UPLOAD QUESTION PAPER
  // --------------------------------------------------

  const handleUpload = async () => {
    if (submittingRef.current || loading) return;

    setUploadError("");
    setUploadSuccess("");

    if (!examId) {
      const msg = "Please select an exam.";
      setUploadError(msg);
      toast.error(msg);
      return;
    }

    if (!subjectsLoading && assignedSubjects.length === 0) {
      const msg =
        "No subjects are assigned to this exam yet. Assign a subject first before uploading.";
      setUploadError(msg);
      toast.error(msg);
      return;
    }

    if (!subjectId) {
      const msg = "Please select an assigned subject.";
      setUploadError(msg);
      toast.error(msg);
      return;
    }

    if (!questionPaperFile) {
      const msg = "Please select a question paper PDF or DOCX file.";
      setUploadError(msg);
      toast.error(msg);
      return;
    }

    if (!modelAnswerFile) {
      const msg = "Please select a model answer PDF or DOCX file.";
      setUploadError(msg);
      toast.error(msg);
      return;
    }

    try {
      submittingRef.current = true;
      setLoading(true);

      const formData = new FormData();
      formData.append("exam_id", String(examId));
      formData.append("subject_id", String(subjectId));
      formData.append("question_paper", questionPaperFile);
      formData.append("model_answer", modelAnswerFile);

      const response = await questionPaperService.uploadQuestionPaper(formData);

      if (response?.success) {
        const msg = `${response.message || "Question paper uploaded successfully"} (${response.questions_inserted ?? 0} question(s) extracted)`;
        setUploadSuccess(msg);
        toast.success(msg);

        if (!selectedExam?.id) setExamId("");
        if (!selectedSubject) setSubjectId("");
        setQuestionPaperFile(null);
        setModelAnswerFile(null);

        const questionInput = document.getElementById("question-paper-file");
        const modelInput = document.getElementById("model-answer-file");
        if (questionInput) questionInput.value = "";
        if (modelInput) modelInput.value = "";

        await loadQuestionPapers();
      } else {
        const msg = response?.message || "Unable to upload question paper";
        setUploadError(msg);
        toast.error(msg);
      }
    } catch (error) {
      console.error("Upload error:", error);
      const msg =
        error.response?.data?.message ||
        error.response?.data?.error ||
        error.message ||
        "Unable to upload question paper";
      setUploadError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
      submittingRef.current = false;
    }
  };

  // --------------------------------------------------
  // VIEW UPLOADED PDF
  // --------------------------------------------------

  const handleOpenFile = async (relativePath, label) => {
    if (!relativePath) {
      toast.error(`No ${label} file path stored for this record.`);
      return;
    }
    try {
      await questionPaperService.openProtectedFile(relativePath);
    } catch (error) {
      console.error("Open file error:", error);
      toast.error(
        error.response?.data?.message ||
          `Unable to open ${label} file (${error.response?.status || "error"}).`
      );
    }
  };

  // --------------------------------------------------
  // DELETE QUESTION PAPER
  // --------------------------------------------------

  const handleDeleteClick = (paper) => {
    setSelectedPaper(paper);
    setDeleteOpen(true);
  };

  const handleDelete = async () => {
    if (!selectedPaper) return;

    try {
      const response = await questionPaperService.deleteQuestionPaper(
        selectedPaper.id
      );

      if (response?.success) {
        toast.success(response.message || "Question paper deleted successfully");
        await loadQuestionPapers();
      } else {
        toast.error(response?.message || "Unable to delete question paper");
      }
    } catch (error) {
      console.error("Delete error:", error);
      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to delete question paper"
      );
    }

    setDeleteOpen(false);
    setSelectedPaper(null);
  };

  // --------------------------------------------------
  // DISPLAY HELPERS
  // --------------------------------------------------

  const getSubjectName = (paper) =>
    paper.subject || paper.subject_name || "-";

  const getExamName = (paper) =>
    paper.exam_name || paper.exam || "-";

  // --------------------------------------------------
  // RENDER
  // --------------------------------------------------

  return (
    <Box>
      <Typography variant="h5" fontWeight="bold" sx={{ mb: 2 }}>
        Question Papers
      </Typography>

      {/* UPLOAD CARD */}
      <Card sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2 }}>
            Upload Question Paper
          </Typography>

          {uploadError && (
            <Alert severity="error" sx={{ mb: 2 }} onClose={() => setUploadError("")}>
              {uploadError}
            </Alert>
          )}

          {uploadSuccess && (
            <Alert severity="success" sx={{ mb: 2 }} onClose={() => setUploadSuccess("")}>
              {uploadSuccess}
            </Alert>
          )}

          {/* EXAM + SUBJECT */}
          <Box
            sx={{
              display: "grid",
              gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" },
              gap: 2,
              mb: 2,
            }}
          >
            <TextField
              select
              fullWidth
              label="Exam"
              value={examId}
              onChange={(e) => {
                setExamId(String(e.target.value));
                setSubjectId("");
                setUploadError("");
                setUploadSuccess("");
              }}
              disabled={Boolean(selectedExam?.id) || loading}
            >
              {exams.map((exam) => (
                <MenuItem key={exam.id} value={String(exam.id)}>
                  {exam.exam_name || exam.name} ({exam.exam_code})
                </MenuItem>
              ))}
            </TextField>

            <TextField
              select
              fullWidth
              label="Assigned Subject"
              value={subjectId}
              onChange={(e) => {
                setSubjectId(String(e.target.value));
                setUploadError("");
              }}
              disabled={
                !examId ||
                subjectsLoading ||
                assignedSubjects.length === 0 ||
                Boolean(selectedSubject) ||
                loading
              }
              helperText={
                !examId
                  ? "Select an exam first to see its assigned subjects"
                  : subjectsLoading
                    ? "Loading assigned subjects..."
                    : assignedSubjects.length === 0
                      ? "No subjects assigned to this exam yet"
                      : ""
              }
            >
              {assignedSubjects.map((subj) => (
                <MenuItem key={subj.subject_id} value={String(subj.subject_id)}>
                  {subj.subject_name} ({subj.subject_code})
                </MenuItem>
              ))}
            </TextField>
          </Box>

          {/* PROMPT TO ASSIGN SUBJECT IF NONE EXIST FOR SELECTED EXAM */}
          {examId && !subjectsLoading && assignedSubjects.length === 0 && (
            <Alert
              severity="warning"
              sx={{ mb: 2 }}
              action={
                currentExamObj ? (
                  <Button
                    color="inherit"
                    size="small"
                    variant="outlined"
                    onClick={() =>
                      navigate("/admin/exams/add-subject", {
                        state: { exam: currentExamObj },
                      })
                    }
                  >
                    Assign Subject
                  </Button>
                ) : null
              }
            >
              This exam does not have any assigned subjects yet. Assign a subject
              before uploading a question paper.
            </Alert>
          )}

          {/* QUESTION PAPER */}
          <Typography variant="body2" sx={{ mb: 1 }}>
            Question Paper File (PDF or DOCX)
          </Typography>

          <Button
            component="label"
            variant="outlined"
            fullWidth
            disabled={loading}
            sx={{ mb: 2 }}
          >
            {questionPaperFile
              ? questionPaperFile.name
              : "CHOOSE QUESTION PAPER"}

            <input
              id="question-paper-file"
              type="file"
              hidden
              accept=".pdf,.docx"
              onChange={handleQuestionPaperChange}
            />
          </Button>

          {/* MODEL ANSWER */}
          <Typography variant="body2" sx={{ mb: 1 }}>
            Model Answer File (PDF or DOCX)
          </Typography>

          <Button
            component="label"
            variant="outlined"
            fullWidth
            disabled={loading}
            sx={{ mb: 2 }}
          >
            {modelAnswerFile ? modelAnswerFile.name : "CHOOSE MODEL ANSWER"}

            <input
              id="model-answer-file"
              type="file"
              hidden
              accept=".pdf,.docx"
              onChange={handleModelAnswerChange}
            />
          </Button>

          {/* UPLOAD BUTTON */}
          <Button
            variant="contained"
            fullWidth
            onClick={handleUpload}
            disabled={loading || subjectsLoading}
            startIcon={loading ? <CircularProgress size={18} color="inherit" /> : null}
          >
            {loading ? "UPLOADING..." : "UPLOAD QUESTION PAPER"}
          </Button>
        </CardContent>
      </Card>

      {/* UPLOADED QUESTION PAPERS TABLE */}
      <Typography variant="h6" sx={{ mb: 1 }}>
        Uploaded Question Papers
      </Typography>

      <Table>
        <TableHead>
          <TableRow>
            <TableCell>
              <b>Exam</b>
            </TableCell>
            <TableCell>
              <b>Subject</b>
            </TableCell>
            <TableCell>
              <b>Question Paper</b>
            </TableCell>
            <TableCell>
              <b>Model Answer</b>
            </TableCell>
            <TableCell>
              <b>Status</b>
            </TableCell>
            <TableCell align="center">
              <b>Actions</b>
            </TableCell>
          </TableRow>
        </TableHead>

        <TableBody>
          {questionPapers.length === 0 ? (
            <TableRow>
              <TableCell colSpan={6} align="center">
                No question papers uploaded
              </TableCell>
            </TableRow>
          ) : (
            questionPapers.map((paper) => (
              <TableRow key={paper.id}>
                <TableCell>{getExamName(paper)}</TableCell>
                <TableCell>{getSubjectName(paper)}</TableCell>
                <TableCell>
                  {paper.file_name ||
                    paper.question_paper ||
                    paper.filename ||
                    "-"}
                </TableCell>
                <TableCell>
                  {paper.model_answer_file_name || "-"}
                </TableCell>
                <TableCell>
                  <Chip
                    label={paper.status || "Uploaded"}
                    color="success"
                    size="small"
                  />
                </TableCell>

                <TableCell align="center">
                  <Stack direction="row" spacing={0.5} justifyContent="center">
                    <Tooltip title="Open Question Paper PDF">
                      <IconButton
                        color="primary"
                        size="small"
                        onClick={() =>
                          handleOpenFile(paper.file_path, "Question Paper")
                        }
                      >
                        <VisibilityIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>

                    {paper.model_answer_file_path && (
                      <Tooltip title="Open Model Answer PDF">
                        <Button
                          size="small"
                          variant="text"
                          onClick={() =>
                            handleOpenFile(
                              paper.model_answer_file_path,
                              "Model Answer"
                            )
                          }
                        >
                          Model
                        </Button>
                      </Tooltip>
                    )}

                    <Tooltip title="Delete Question Paper">
                      <IconButton
                        color="error"
                        size="small"
                        onClick={() => handleDeleteClick(paper)}
                      >
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  </Stack>
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>

      {/* DELETE CONFIRMATION DIALOG */}
      <Dialog
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setSelectedPaper(null);
        }}
      >
        <DialogTitle>Delete Question Paper</DialogTitle>

        <DialogContent>
          <Typography>
            Are you sure you want to delete this question paper?
          </Typography>

          {selectedPaper && (
            <Typography sx={{ mt: 1, fontWeight: "bold" }}>
              {selectedPaper.file_name ||
                selectedPaper.question_paper ||
                selectedPaper.filename ||
                ""}
            </Typography>
          )}
        </DialogContent>

        <DialogActions>
          <Button
            onClick={() => {
              setDeleteOpen(false);
              setSelectedPaper(null);
            }}
          >
            Cancel
          </Button>

          <Button variant="contained" color="error" onClick={handleDelete}>
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}

export default QuestionPapers;
