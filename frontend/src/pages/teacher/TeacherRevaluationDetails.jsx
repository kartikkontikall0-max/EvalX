import React, { useEffect, useState } from "react";

import {
  Box,
  Typography,
  Card,
  CardContent,
  CircularProgress,
  Alert,
  Chip,
  Divider,
  Button,
  TextField,
  Grid,
  Stack,
  Paper,
  Avatar,
  Snackbar,
} from "@mui/material";

import {
  ArrowBack as ArrowBackIcon,
  Person as PersonIcon,
  School as SchoolIcon,
  MenuBook as MenuBookIcon,
  Assignment as AssignmentIcon,
  CheckCircle as CheckCircleIcon,
  AccessTime as AccessTimeIcon,
  RateReview as RateReviewIcon,
  AutoAwesome as AutoAwesomeIcon,
} from "@mui/icons-material";

import axios from "axios";
import { useNavigate, useParams } from "react-router-dom";

const API = "http://127.0.0.1:5000";

function TeacherRevaluationDetails() {
  const { requestId } = useParams();
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [revaluationMarks, setRevaluationMarks] = useState("");
  const [teacherFeedback, setTeacherFeedback] = useState("");

  const [submitting, setSubmitting] = useState(false);

  const [snackbar, setSnackbar] = useState({
    open: false,
    message: "",
    severity: "success",
  });

  // =========================================================
  // LOAD REVALUATION PAPER
  // =========================================================

  const loadPaper = async () => {
    try {
      setLoading(true);
      setError("");

      const token = localStorage.getItem("token");

      const response = await axios.get(
        `${API}/teacher/revaluation-requests/${requestId}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      console.log("REVALUATION DETAILS:", response.data);

      setData(response.data);

      const revaluation = response.data?.revaluation;

      if (
        revaluation?.revaluation_marks !== null &&
        revaluation?.revaluation_marks !== undefined
      ) {
        setRevaluationMarks(
          revaluation.revaluation_marks
        );
      }

      setTeacherFeedback(
        revaluation?.teacher_feedback || ""
      );
    } catch (error) {
      console.error(
        "LOAD REVALUATION PAPER ERROR:",
        error
      );

      setError(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to load revaluation paper."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPaper();
  }, [requestId]);

  // =========================================================
  // COMPLETE REVALUATION
  // =========================================================

  const completeRevaluation = async () => {
    if (revaluationMarks === "") {
      setSnackbar({
        open: true,
        message: "Please enter the revaluation marks.",
        severity: "warning",
      });
      return;
    }

    const marks = Number(revaluationMarks);
    const maxMarks = Number(
      data?.paper?.total_max_marks || 0
    );

    if (Number.isNaN(marks)) {
      setSnackbar({
        open: true,
        message: "Please enter valid marks.",
        severity: "error",
      });
      return;
    }

    if (marks < 0 || marks > maxMarks) {
      setSnackbar({
        open: true,
        message: `Marks must be between 0 and ${maxMarks}.`,
        severity: "error",
      });
      return;
    }

    try {
      setSubmitting(true);

      const token = localStorage.getItem("token");

      const response = await axios.put(
        `${API}/teacher/revaluation-requests/${requestId}/complete`,
        {
          revaluation_marks: marks,
          teacher_feedback:
            teacherFeedback.trim(),
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      console.log(
        "REVALUATION COMPLETED:",
        response.data
      );

      setSnackbar({
        open: true,
        message:
          "Revaluation completed successfully.",
        severity: "success",
      });

      // Update local status
      setData((previous) => ({
        ...previous,
        revaluation: {
          ...previous.revaluation,
          status: "Completed",
          revaluation_marks: marks,
          teacher_feedback:
            teacherFeedback.trim(),
        },
      }));
    } catch (error) {
      console.error(
        "COMPLETE REVALUATION ERROR:",
        error
      );

      setSnackbar({
        open: true,
        message:
          error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to complete revaluation.",
        severity: "error",
      });
    } finally {
      setSubmitting(false);
    }
  };

  // =========================================================
  // LOADING
  // =========================================================

  if (loading) {
    return (
      <Box
        sx={{
          minHeight: "70vh",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          background:
            "linear-gradient(135deg,#f5f7fb,#eef3ff)",
        }}
      >
        <Stack alignItems="center" spacing={2}>
          <CircularProgress size={45} />
          <Typography color="text.secondary">
            Loading revaluation paper...
          </Typography>
        </Stack>
      </Box>
    );
  }

  // =========================================================
  // ERROR
  // =========================================================

  if (error) {
    return (
      <Box
        sx={{
          p: 4,
          minHeight: "70vh",
          background: "#f7f9fc",
        }}
      >
        <Alert
          severity="error"
          sx={{
            borderRadius: 3,
            mb: 3,
          }}
        >
          {error}
        </Alert>

        <Button
          startIcon={<ArrowBackIcon />}
          onClick={() =>
            navigate("/teacher/revaluation")
          }
          variant="outlined"
        >
          Back to Revaluation
        </Button>
      </Box>
    );
  }

  if (!data) {
    return null;
  }

  const revaluation = data.revaluation;
  const paper = data.paper;

  const isCompleted =
    revaluation.status === "Completed";

  const questions = paper?.questions || [];

  // =========================================================
  // MAIN UI
  // =========================================================

  return (
    <Box
      sx={{
        minHeight: "100vh",
        background:
          "linear-gradient(135deg,#f6f8fc 0%,#eef4ff 100%)",
        p: {
          xs: 2,
          md: 4,
        },
      }}
    >
      {/* =====================================================
          BACK BUTTON
      ===================================================== */}

      <Button
        startIcon={<ArrowBackIcon />}
        onClick={() =>
          navigate("/teacher/revaluation")
        }
        sx={{
          mb: 3,
          fontWeight: 700,
          borderRadius: 2,
        }}
      >
        Back to Revaluation Requests
      </Button>

      {/* =====================================================
          TOP HEADER
      ===================================================== */}

      <Card
        sx={{
          borderRadius: 5,
          overflow: "hidden",
          mb: 3,
          color: "white",
          background:
            "linear-gradient(135deg,#172554 0%,#2563eb 55%,#4f46e5 100%)",
          boxShadow:
            "0 18px 45px rgba(37,99,235,.22)",
        }}
      >
        <CardContent
          sx={{
            p: {
              xs: 3,
              md: 4,
            },
          }}
        >
          <Stack
            direction={{
              xs: "column",
              md: "row",
            }}
            justifyContent="space-between"
            alignItems={{
              xs: "flex-start",
              md: "center",
            }}
            spacing={3}
          >
            <Box>
              <Stack
                direction="row"
                alignItems="center"
                spacing={1}
                sx={{ mb: 1 }}
              >
                <RateReviewIcon />
                <Typography
                  variant="overline"
                  sx={{
                    fontWeight: 800,
                    letterSpacing: 1.5,
                  }}
                >
                  TEACHER REVIEW
                </Typography>
              </Stack>

              <Typography
                variant="h4"
                fontWeight={900}
                sx={{
                  fontSize: {
                    xs: "1.8rem",
                    md: "2.3rem",
                  },
                }}
              >
                Revaluation Paper
              </Typography>

              <Typography
                sx={{
                  mt: 1,
                  opacity: 0.85,
                }}
              >
                Carefully review the complete answer
                paper before awarding the final marks.
              </Typography>
            </Box>

            <Chip
              icon={
                isCompleted ? (
                  <CheckCircleIcon />
                ) : (
                  <AccessTimeIcon />
                )
              }
              label={
                isCompleted
                  ? "Completed"
                  : revaluation.status
              }
              sx={{
                color: "white",
                fontWeight: 800,
                border: "1px solid rgba(255,255,255,.35)",
                background:
                  "rgba(255,255,255,.15)",
                backdropFilter: "blur(8px)",
              }}
            />
          </Stack>
        </CardContent>
      </Card>

      {/* =====================================================
          STUDENT / EXAM INFORMATION
      ===================================================== */}

      <Grid container spacing={3} sx={{ mb: 3 }}>
        {/* STUDENT */}
        <Grid size={{ xs: 12, md: 4 }}>
          <Card
            sx={{
              height: "100%",
              borderRadius: 4,
              border:
                "1px solid rgba(226,232,240,.9)",
              boxShadow:
                "0 10px 30px rgba(15,23,42,.06)",
            }}
          >
            <CardContent sx={{ p: 3 }}>
              <Stack
                direction="row"
                spacing={2}
                alignItems="center"
              >
                <Avatar
                  sx={{
                    width: 52,
                    height: 52,
                    background:
                      "linear-gradient(135deg,#2563eb,#4f46e5)",
                  }}
                >
                  <PersonIcon />
                </Avatar>

                <Box>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    fontWeight={700}
                  >
                    STUDENT
                  </Typography>

                  <Typography
                    variant="h6"
                    fontWeight={800}
                  >
                    {revaluation.student_name ||
                      "-"}
                  </Typography>
                </Box>
              </Stack>

              <Divider sx={{ my: 2 }} />

              <Typography
                variant="body2"
                color="text.secondary"
              >
                USN
              </Typography>

              <Typography
                fontWeight={700}
                sx={{ mt: 0.5 }}
              >
                {revaluation.usn || "-"}
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        {/* EXAM */}
        <Grid size={{ xs: 12, md: 4 }}>
          <Card
            sx={{
              height: "100%",
              borderRadius: 4,
              border:
                "1px solid rgba(226,232,240,.9)",
              boxShadow:
                "0 10px 30px rgba(15,23,42,.06)",
            }}
          >
            <CardContent sx={{ p: 3 }}>
              <Stack
                direction="row"
                spacing={2}
                alignItems="center"
              >
                <Avatar
                  sx={{
                    width: 52,
                    height: 52,
                    background:
                      "linear-gradient(135deg,#059669,#10b981)",
                  }}
                >
                  <SchoolIcon />
                </Avatar>

                <Box>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                    fontWeight={700}
                  >
                    EXAMINATION
                  </Typography>

                  <Typography
                    variant="h6"
                    fontWeight={800}
                  >
                    {revaluation.exam_name ||
                      "-"}
                  </Typography>
                </Box>
              </Stack>

              <Divider sx={{ my: 2 }} />

              <Typography
                variant="body2"
                color="text.secondary"
              >
                Subject
              </Typography>

              <Typography
                fontWeight={700}
                sx={{ mt: 0.5 }}
              >
                {revaluation.subject_code} —{" "}
                {revaluation.subject_name}
              </Typography>
            </CardContent>
          </Card>
        </Grid>

        {/* ORIGINAL MARKS */}
        <Grid size={{ xs: 12, md: 4 }}>
          <Card
            sx={{
              height: "100%",
              borderRadius: 4,
              color: "white",
              background:
                "linear-gradient(135deg,#7c3aed,#a855f7)",
              boxShadow:
                "0 12px 35px rgba(124,58,237,.20)",
            }}
          >
            <CardContent sx={{ p: 3 }}>
              <Stack
                direction="row"
                spacing={2}
                alignItems="center"
              >
                <Avatar
                  sx={{
                    width: 52,
                    height: 52,
                    background:
                      "rgba(255,255,255,.18)",
                  }}
                >
                  <AssignmentIcon />
                </Avatar>

                <Box>
                  <Typography
                    variant="caption"
                    sx={{ opacity: 0.8 }}
                  >
                    ORIGINAL MARKS
                  </Typography>

                  <Typography
                    variant="h4"
                    fontWeight={900}
                  >
                    {revaluation.original_marks ??
                      0}
                    <Typography
                      component="span"
                      sx={{
                        fontSize: "1rem",
                        opacity: 0.8,
                        ml: 0.5,
                      }}
                    >
                      / {paper.total_max_marks}
                    </Typography>
                  </Typography>
                </Box>
              </Stack>

              <Typography
                variant="body2"
                sx={{
                  mt: 2,
                  opacity: 0.8,
                }}
              >
                Current evaluated marks before
                revaluation.
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {/* =====================================================
          REVALUATION REASON
      ===================================================== */}

      <Card
        sx={{
          mb: 4,
          borderRadius: 4,
          border:
            "1px solid rgba(226,232,240,.9)",
          boxShadow:
            "0 10px 30px rgba(15,23,42,.06)",
        }}
      >
        <CardContent sx={{ p: 3 }}>
          <Typography
            variant="h6"
            fontWeight={800}
          >
            Student's Revaluation Request
          </Typography>

          <Box
            sx={{
              mt: 2,
              p: 2.5,
              borderRadius: 3,
              background:
                "linear-gradient(135deg,#f8fafc,#eef2ff)",
              borderLeft:
                "4px solid #4f46e5",
            }}
          >
            <Typography
              color="text.secondary"
              sx={{
                whiteSpace: "pre-wrap",
                lineHeight: 1.7,
              }}
            >
              {revaluation.reason ||
                "No reason provided."}
            </Typography>
          </Box>
        </CardContent>
      </Card>

      {/* =====================================================
          QUESTION PAPER
      ===================================================== */}

      <Stack
        direction="row"
        alignItems="center"
        spacing={1}
        sx={{ mb: 2 }}
      >
        <MenuBookIcon color="primary" />

        <Typography
          variant="h5"
          fontWeight={900}
        >
          Complete Question Paper
        </Typography>
      </Stack>

      <Typography
        color="text.secondary"
        sx={{ mb: 3 }}
      >
        Review the question, model answer and student's
        answer before deciding the final revaluation marks.
      </Typography>

      {questions.map((question, index) => (
        <Card
          key={question.question_id || index}
          sx={{
            mb: 3,
            borderRadius: 4,
            overflow: "hidden",
            border:
              "1px solid rgba(226,232,240,.9)",
            boxShadow:
              "0 10px 30px rgba(15,23,42,.06)",
          }}
        >
          {/* QUESTION HEADER */}
          <Box
            sx={{
              px: 3,
              py: 2,
              background:
                "linear-gradient(90deg,#eff6ff,#eef2ff)",
              borderBottom:
                "1px solid #e2e8f0",
            }}
          >
            <Stack
              direction="row"
              justifyContent="space-between"
              alignItems="center"
            >
              <Stack
                direction="row"
                spacing={1.5}
                alignItems="center"
              >
                <Avatar
                  sx={{
                    width: 38,
                    height: 38,
                    background:
                      "linear-gradient(135deg,#2563eb,#4f46e5)",
                    fontSize: 15,
                    fontWeight: 800,
                  }}
                >
                  {question.question_number}
                </Avatar>

                <Typography
                  variant="h6"
                  fontWeight={800}
                >
                  Question{" "}
                  {question.question_number}
                </Typography>
              </Stack>

              <Chip
                label={`${question.max_marks} Marks`}
                size="small"
                color="primary"
                variant="outlined"
              />
            </Stack>
          </Box>

          <CardContent sx={{ p: 3 }}>
            {/* QUESTION */}
            <Typography
              variant="subtitle2"
              color="primary"
              fontWeight={800}
            >
              QUESTION
            </Typography>

            <Typography
              sx={{
                mt: 1,
                lineHeight: 1.8,
                whiteSpace: "pre-wrap",
              }}
            >
              {question.question_text ||
                "-"}
            </Typography>

            <Divider sx={{ my: 3 }} />

            {/* MODEL ANSWER */}
            <Typography
              variant="subtitle2"
              color="success.main"
              fontWeight={800}
            >
              MODEL ANSWER
            </Typography>

            <Paper
              elevation={0}
              sx={{
                mt: 1.5,
                p: 2.5,
                borderRadius: 3,
                background: "#f0fdf4",
                border:
                  "1px solid #bbf7d0",
              }}
            >
              <Typography
                sx={{
                  lineHeight: 1.8,
                  whiteSpace: "pre-wrap",
                }}
              >
                {question.model_answer ||
                  "-"}
              </Typography>
            </Paper>

            <Divider sx={{ my: 3 }} />

            {/* STUDENT ANSWER */}
            <Typography
              variant="subtitle2"
              color="warning.dark"
              fontWeight={800}
            >
              STUDENT ANSWER
            </Typography>

            <Paper
              elevation={0}
              sx={{
                mt: 1.5,
                p: 2.5,
                borderRadius: 3,
                background: "#fffbeb",
                border:
                  "1px solid #fde68a",
              }}
            >
              <Typography
                sx={{
                  lineHeight: 1.8,
                  whiteSpace: "pre-wrap",
                }}
              >
                {question.answer_text ||
                  "No answer provided"}
              </Typography>
            </Paper>

            {/* MARKS */}
            <Grid
              container
              spacing={2}
              sx={{ mt: 1 }}
            >
              <Grid size={{ xs: 6, md: 3 }}>
                <Paper
                  elevation={0}
                  sx={{
                    p: 2,
                    borderRadius: 3,
                    background: "#f8fafc",
                    textAlign: "center",
                  }}
                >
                  <Typography
                    variant="caption"
                    color="text.secondary"
                  >
                    MAXIMUM
                  </Typography>

                  <Typography
                    variant="h6"
                    fontWeight={900}
                  >
                    {question.max_marks}
                  </Typography>
                </Paper>
              </Grid>

              <Grid size={{ xs: 6, md: 3 }}>
                <Paper
                  elevation={0}
                  sx={{
                    p: 2,
                    borderRadius: 3,
                    background: "#eff6ff",
                    textAlign: "center",
                  }}
                >
                  <Typography
                    variant="caption"
                    color="text.secondary"
                  >
                    AI MARKS
                  </Typography>

                  <Typography
                    variant="h6"
                    fontWeight={900}
                    color="primary"
                  >
                    {question.ai_marks ?? 0}
                  </Typography>
                </Paper>
              </Grid>
            </Grid>
          </CardContent>
        </Card>
      ))}

      {/* =====================================================
          FINAL REVALUATION
      ===================================================== */}

      <Card
        sx={{
          mt: 4,
          mb: 4,
          borderRadius: 5,
          overflow: "hidden",
          border:
            "1px solid rgba(226,232,240,.9)",
          boxShadow:
            "0 15px 40px rgba(15,23,42,.08)",
        }}
      >
        <Box
          sx={{
            p: 3,
            color: "white",
            background:
              "linear-gradient(135deg,#0f766e,#059669)",
          }}
        >
          <Stack
            direction="row"
            spacing={2}
            alignItems="center"
          >
            <Avatar
              sx={{
                background:
                  "rgba(255,255,255,.18)",
              }}
            >
              <AutoAwesomeIcon />
            </Avatar>

            <Box>
              <Typography
                variant="h5"
                fontWeight={900}
              >
                Final Revaluation Decision
              </Typography>

              <Typography
                sx={{
                  opacity: 0.85,
                  mt: 0.5,
                }}
              >
                Enter the final marks after manually
                reviewing the complete answer paper.
              </Typography>
            </Box>
          </Stack>
        </Box>

        <CardContent sx={{ p: 3 }}>
          <Grid container spacing={3}>
            {/* MARKS */}
            <Grid size={{ xs: 12, md: 5 }}>
              <TextField
                fullWidth
                label="Final Revaluation Marks"
                type="number"
                value={revaluationMarks}
                onChange={(e) =>
                  setRevaluationMarks(
                    e.target.value
                  )
                }
                inputProps={{
                  min: 0,
                  max: paper.total_max_marks,
                  step: 1,
                }}
                disabled={
                  isCompleted || submitting
                }
                helperText={`Maximum: ${paper.total_max_marks} marks`}
              />
            </Grid>

            {/* CURRENT */}
            <Grid size={{ xs: 12, md: 7 }}>
              <Paper
                elevation={0}
                sx={{
                  height: "100%",
                  minHeight: 56,
                  px: 2.5,
                  display: "flex",
                  alignItems: "center",
                  borderRadius: 2,
                  background: "#f8fafc",
                  border:
                    "1px solid #e2e8f0",
                }}
              >
                <Box>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                  >
                    ORIGINAL / CURRENT
                  </Typography>

                  <Typography
                    variant="h6"
                    fontWeight={800}
                  >
                    {revaluation.original_marks ??
                      0}{" "}
                    / {paper.total_max_marks}
                  </Typography>
                </Box>
              </Paper>
            </Grid>

            {/* FEEDBACK */}
            <Grid size={{ xs: 12 }}>
              <TextField
                fullWidth
                multiline
                minRows={5}
                label="Teacher Feedback"
                placeholder="Enter your detailed feedback for the student..."
                value={teacherFeedback}
                onChange={(e) =>
                  setTeacherFeedback(
                    e.target.value
                  )
                }
                disabled={
                  isCompleted || submitting
                }
              />
            </Grid>
          </Grid>

          {/* COMPLETED */}
          {isCompleted ? (
            <Alert
              severity="success"
              icon={<CheckCircleIcon />}
              sx={{
                mt: 3,
                borderRadius: 3,
              }}
            >
              <strong>
                Revaluation Completed
              </strong>
              <br />
              Final marks:{" "}
              {revaluation.revaluation_marks} /{" "}
              {paper.total_max_marks}
            </Alert>
          ) : (
            <Button
              fullWidth
              variant="contained"
              size="large"
              startIcon={
                submitting ? (
                  <CircularProgress
                    size={20}
                    color="inherit"
                  />
                ) : (
                  <CheckCircleIcon />
                )
              }
              onClick={completeRevaluation}
              disabled={submitting}
              sx={{
                mt: 3,
                py: 1.7,
                borderRadius: 3,
                fontSize: "1rem",
                fontWeight: 800,
                textTransform: "none",
                background:
                  "linear-gradient(135deg,#059669,#10b981)",
                boxShadow:
                  "0 10px 25px rgba(5,150,105,.25)",
                "&:hover": {
                  background:
                    "linear-gradient(135deg,#047857,#059669)",
                },
              }}
            >
              {submitting
                ? "Completing Revaluation..."
                : "Complete Revaluation"}
            </Button>
          )}
        </CardContent>
      </Card>

      {/* =====================================================
          SNACKBAR
      ===================================================== */}

      <Snackbar
        open={snackbar.open}
        autoHideDuration={4000}
        onClose={() =>
          setSnackbar((previous) => ({
            ...previous,
            open: false,
          }))
        }
        message={snackbar.message}
      />
    </Box>
  );
}

export default TeacherRevaluationDetails;