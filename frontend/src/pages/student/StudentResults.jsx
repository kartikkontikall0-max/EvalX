import React, { useEffect, useState } from "react";
import {
  Box,
  Grid,
  Card,
  CardContent,
  Typography,
  Chip,
  Button,
  CircularProgress,
  Alert,
  Divider,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Stack,
} from "@mui/material";

import {
  Assessment,
  CheckCircle,
  Cancel,
  RateReview,
  ArrowBack,
} from "@mui/icons-material";

import axios from "axios";
import { useNavigate } from "react-router-dom";

const API = "http://127.0.0.1:5000";

export default function StudentResults() {
  const nav = useNavigate();

  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [selected, setSelected] = useState(null);
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // ==============================
  // LOAD STUDENT RESULTS
  // ==============================
  useEffect(() => {
    const loadResults = async () => {
      try {
        setLoading(true);
        setError("");

        const token = localStorage.getItem("token");

        const response = await axios.get(`${API}/student/results`, {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });

        console.log("STUDENT RESULTS:", response.data);

        setResults(
          Array.isArray(response.data)
            ? response.data
            : response.data?.results || []
        );
      } catch (e) {
        console.error("RESULT LOAD ERROR:", e);

        setError(
          e.response?.data?.message ||
            e.response?.data?.error ||
            "Unable to load your results."
        );
      } finally {
        setLoading(false);
      }
    };

    loadResults();
  }, []);

  // ==============================
  // APPLY FOR REVALUATION
  // ==============================
  const submit = async () => {
    if (!selected || !reason.trim()) {
      return;
    }

    try {
      setSubmitting(true);
      setError("");

      const token = localStorage.getItem("token");

      await axios.post(
        `${API}/revaluation/apply`,
        {
          exam_id: selected.exam_id,
          subject_id: selected.subject_id,
          answer_sheet_id: selected.answer_sheet_id,
          reason: reason.trim(),
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      // Update result immediately
      setResults((previous) =>
        previous.map((r) =>
          r.exam_id === selected.exam_id &&
          r.subject_id === selected.subject_id
            ? {
                ...r,
                revaluation_status: "Pending",
              }
            : r
        )
      );

      setSelected(null);
      setReason("");
    } catch (e) {
      console.error("REVALUATION ERROR:", e);

      setError(
        e.response?.data?.message ||
          e.response?.data?.error ||
          "Unable to submit revaluation."
      );
    } finally {
      setSubmitting(false);
    }
  };

  // ==============================
  // LOADING
  // ==============================
  if (loading) {
    return (
      <Box
        sx={{
          minHeight: 400,
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
        }}
      >
        <CircularProgress />
      </Box>
    );
  }

  // ==============================
  // PAGE
  // ==============================
  return (
    <Box
      sx={{
        p: {
          xs: 2,
          md: 4,
        },
        background: "#f7f9fc",
        minHeight: "100vh",
      }}
    >
      {/* BACK BUTTON */}
      <Button
        startIcon={<ArrowBack />}
        onClick={() => nav("/student/dashboard")}
        sx={{
          mb: 2,
          fontWeight: 600,
        }}
      >
        Dashboard
      </Button>

      {/* PAGE TITLE */}
      <Typography
        variant="h4"
        fontWeight={800}
        sx={{
          color: "#172033",
        }}
      >
        My Results
      </Typography>

      <Typography
        color="text.secondary"
        sx={{
          mt: 0.5,
          mb: 4,
        }}
      >
        View your evaluated marks and apply for revaluation from a published
        result.
      </Typography>

      {/* ERROR */}
      {error && (
        <Alert
          severity="error"
          sx={{
            mb: 3,
            borderRadius: 2,
          }}
        >
          {error}
        </Alert>
      )}

      {/* NO RESULTS */}
      {!results.length && !error && (
        <Card
          sx={{
            borderRadius: 4,
            boxShadow: "0 8px 30px rgba(25,50,80,.06)",
          }}
        >
          <CardContent
            sx={{
              p: 5,
              textAlign: "center",
            }}
          >
            <Assessment
              sx={{
                fontSize: 55,
                color: "#90a4ae",
              }}
            />

            <Typography
              variant="h6"
              fontWeight={700}
              sx={{
                mt: 2,
              }}
            >
              No published results
            </Typography>

            <Typography color="text.secondary">
              Results will appear after evaluation is completed.
            </Typography>
          </CardContent>
        </Card>
      )}

      {/* RESULTS */}
      <Grid container spacing={3}>
        {results.map((r, i) => {
          const pass =
            String(r.result_status || "").toLowerCase() === "pass";

          const requested = ["Pending", "Under Review"].includes(
            r.revaluation_status
          );

          const obtainedMarks =
            r.marks ?? r.obtained_marks ?? 0;

          const maxMarks = r.max_marks ?? 0;

          return (
            <Grid
              size={{
                xs: 12,
                md: 6,
              }}
              key={`${r.exam_id}-${r.subject_id}-${i}`}
            >
              <Card
                sx={{
                  borderRadius: 4,
                  border: "1px solid #e5eaf0",
                  boxShadow:
                    "0 8px 30px rgba(25,50,80,.06)",
                  height: "100%",
                }}
              >
                <CardContent
                  sx={{
                    p: 3,
                  }}
                >
                  {/* HEADER */}
                  <Stack
                    direction="row"
                    justifyContent="space-between"
                    alignItems="flex-start"
                    spacing={2}
                  >
                    <Box>
                      <Typography
                        variant="overline"
                        color="primary"
                        fontWeight={800}
                      >
                        {r.exam_code || "EXAM"}
                      </Typography>

                      <Typography
                        variant="h6"
                        fontWeight={800}
                      >
                        {r.subject_code || "-"} —{" "}
                        {r.subject_name || "Subject"}
                      </Typography>

                      <Typography
                        variant="body2"
                        color="text.secondary"
                      >
                        {r.exam_name || "Exam"}
                      </Typography>
                    </Box>

                    <Chip
                      icon={
                        pass ? <CheckCircle /> : <Cancel />
                      }
                      label={
                        r.result_status || "Published"
                      }
                      color={
                        pass ? "success" : "error"
                      }
                    />
                  </Stack>

                  <Divider
                    sx={{
                      my: 2.5,
                    }}
                  />

                  {/* MARKS */}
                  <Grid container spacing={2}>
                    <Grid size={{ xs: 6 }}>
                      <Typography
                        variant="caption"
                        color="text.secondary"
                        fontWeight={700}
                      >
                        MARKS
                      </Typography>

                      <Typography
                        variant="h4"
                        fontWeight={800}
                        sx={{
                          mt: 0.5,
                        }}
                      >
                        {obtainedMarks}

                        <Typography
                          component="span"
                          variant="body1"
                          color="text.secondary"
                          sx={{
                            ml: 0.5,
                          }}
                        >
                          / {maxMarks}
                        </Typography>
                      </Typography>
                    </Grid>

                    {/* PASS MARKS */}
                    <Grid size={{ xs: 6 }}>
                      <Typography
                        variant="caption"
                        color="text.secondary"
                        fontWeight={700}
                      >
                        PASS MARKS
                      </Typography>

                      <Typography
                        variant="h5"
                        fontWeight={700}
                        sx={{
                          mt: 0.7,
                        }}
                      >
                        {r.pass_marks ?? "-"}
                      </Typography>
                    </Grid>
                  </Grid>

                  {/* PERCENTAGE */}
                  <Box
                    sx={{
                      mt: 2,
                      p: 2,
                      background: "#f8fafc",
                      borderRadius: 2,
                    }}
                  >
                    <Typography
                      variant="caption"
                      color="text.secondary"
                    >
                      PERCENTAGE
                    </Typography>

                    <Typography
                      variant="h6"
                      fontWeight={800}
                    >
                      {r.percentage ?? 0}%
                    </Typography>
                  </Box>

                  {/* REVALUATION STATUS */}
                  {r.revaluation_status && (
                    <Chip
                      label={`Revaluation: ${r.revaluation_status}`}
                      color={
                        r.revaluation_status ===
                        "Completed"
                          ? "success"
                          : "warning"
                      }
                      sx={{
                        mt: 2,
                      }}
                    />
                  )}

                  {/* COMPLETED REVALUATION */}
                  {r.revaluation_status ===
                    "Completed" && (
                    <Box
                      sx={{
                        mt: 2,
                        p: 2,
                        background: "#eef8f1",
                        borderRadius: 2,
                      }}
                    >
                      <Typography
                        variant="caption"
                        color="text.secondary"
                      >
                        REVALUATION MARKS
                      </Typography>

                      <Typography
                        variant="h6"
                        fontWeight={800}
                        color="success.main"
                      >
                        {r.revaluation_marks ?? "-"} /{" "}
                        {maxMarks}
                      </Typography>

                      {r.revaluation_feedback && (
                        <Typography
                          variant="body2"
                          sx={{
                            mt: 1,
                          }}
                        >
                          <strong>Teacher Feedback:</strong>{" "}
                          {r.revaluation_feedback}
                        </Typography>
                      )}
                    </Box>
                  )}

                  {/* APPLY BUTTON */}
                  <Button
                    fullWidth
                    variant="outlined"
                    startIcon={<RateReview />}
                    sx={{
                      mt: 3,
                      borderRadius: 2,
                      py: 1.2,
                      fontWeight: 700,
                    }}
                    disabled={
                      requested ||
                      r.revaluation_status ===
                        "Completed" ||
                      !r.answer_sheet_id
                    }
                    onClick={() => {
                      setSelected(r);
                      setReason("");
                    }}
                  >
                    {r.revaluation_status ===
                    "Completed"
                      ? "Revaluation Completed"
                      : requested
                      ? "Revaluation Requested"
                      : "Apply for Revaluation"}
                  </Button>
                </CardContent>
              </Card>
            </Grid>
          );
        })}
      </Grid>

      {/* REVALUATION DIALOG */}
      <Dialog
        open={!!selected}
        onClose={() =>
          !submitting && setSelected(null)
        }
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle
          sx={{
            fontWeight: 800,
          }}
        >
          Apply for Revaluation
        </DialogTitle>

        <DialogContent>
          {selected && (
            <Box sx={{ pt: 1 }}>
              <Typography
                fontWeight={700}
              >
                {selected.subject_code} —{" "}
                {selected.subject_name}
              </Typography>

              <Typography
                variant="body2"
                color="text.secondary"
                sx={{
                  mt: 0.5,
                }}
              >
                Original marks:{" "}
                {selected.marks ??
                  selected.obtained_marks ??
                  0}{" "}
                / {selected.max_marks ?? 0}
              </Typography>

              <TextField
                fullWidth
                multiline
                minRows={4}
                label="Reason for Revaluation"
                placeholder="Explain why you believe this paper should be revaluated."
                value={reason}
                onChange={(e) =>
                  setReason(e.target.value)
                }
                sx={{
                  mt: 3,
                }}
              />
            </Box>
          )}
        </DialogContent>

        <DialogActions
          sx={{
            p: 2.5,
          }}
        >
          <Button
            onClick={() => setSelected(null)}
            disabled={submitting}
          >
            Cancel
          </Button>

          <Button
            variant="contained"
            onClick={submit}
            disabled={
              submitting || !reason.trim()
            }
          >
            {submitting
              ? "Submitting..."
              : "Submit Revaluation"}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}