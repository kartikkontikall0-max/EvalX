import React, { useEffect, useState } from "react";

import {
  Box,
  Typography,
  Grid,
  Card,
  CardContent,
  Button,
  Chip,
  CircularProgress,
  Alert,
  Table,
  TableHead,
  TableRow,
  TableCell,
  TableBody,
  TableContainer,
  Paper,
} from "@mui/material";

import VisibilityIcon from "@mui/icons-material/Visibility";
import PendingIcon from "@mui/icons-material/Pending";
import RateReviewIcon from "@mui/icons-material/RateReview";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";

import axios from "axios";
import { useNavigate } from "react-router-dom";

const API = "http://127.0.0.1:5000";

function TeacherRevaluation() {

  const navigate = useNavigate();

  const [requests, setRequests] = useState([]);

  const [summary, setSummary] = useState({
    pending: 0,
    students_applied: 0,
    under_review: 0,
    completed: 0,
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // =========================================================
  // GET TOKEN
  // =========================================================

  const getToken = () => {
    return localStorage.getItem("token");
  };

  // =========================================================
  // LOAD REVALUATION REQUESTS
  // =========================================================

  const loadRequests = async () => {

    try {

      const token = getToken();

      const response = await axios.get(
        `${API}/teacher/revaluation-requests`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      setRequests(
        Array.isArray(response.data)
          ? response.data
          : []
      );

    } catch (error) {

      console.error(
        "LOAD REVALUATION REQUESTS ERROR:",
        error
      );

      setError(
        error.response?.data?.message ||
        error.response?.data?.error ||
        "Unable to load revaluation requests"
      );

    }
  };

  // =========================================================
  // LOAD SUMMARY
  // =========================================================

  const loadSummary = async () => {

    try {

      const token = getToken();

      const response = await axios.get(
        `${API}/teacher/revaluation-summary`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      setSummary({
        pending: response.data?.pending || 0,
        students_applied:
          response.data?.students_applied || 0,
        under_review:
          response.data?.under_review || 0,
        completed:
          response.data?.completed || 0,
      });

    } catch (error) {

      console.error(
        "LOAD REVALUATION SUMMARY ERROR:",
        error
      );

    }
  };

  // =========================================================
  // LOAD PAGE
  // =========================================================

  const loadData = async () => {

    try {

      setLoading(true);
      setError("");

      await Promise.all([
        loadRequests(),
        loadSummary(),
      ]);

    } finally {

      setLoading(false);

    }
  };

  useEffect(() => {

    loadData();

  }, []);

  // =========================================================
  // STATUS CHIP
  // =========================================================

  const getStatusChip = (status) => {

    if (status === "Pending") {

      return (
        <Chip
          icon={<PendingIcon />}
          label="Pending"
          color="warning"
          size="small"
        />
      );

    }

    if (status === "Under Review") {

      return (
        <Chip
          icon={<RateReviewIcon />}
          label="Under Review"
          color="info"
          size="small"
        />
      );

    }

    if (status === "Completed") {

      return (
        <Chip
          icon={<CheckCircleIcon />}
          label="Completed"
          color="success"
          size="small"
        />
      );

    }

    if (status === "Rejected") {

      return (
        <Chip
          label="Rejected"
          color="error"
          size="small"
        />
      );

    }

    return (
      <Chip
        label={status || "Unknown"}
        size="small"
      />
    );
  };

  // =========================================================
  // VIEW COMPLETE PAPER
  // =========================================================

  const handleViewPaper = (request) => {

    navigate(
      `/teacher/revaluation/${request.id}`
    );

  };

  // =========================================================
  // LOADING
  // =========================================================

  if (loading) {

    return (
      <Box
        sx={{
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          minHeight: "400px",
        }}
      >
        <CircularProgress />
      </Box>
    );

  }

  // =========================================================
  // UI
  // =========================================================

  return (

    <Box sx={{ p: 3 }}>

      {/* =====================================================
          HEADER
      ===================================================== */}

      <Box sx={{ mb: 3 }}>

        <Typography
          variant="h4"
          fontWeight="bold"
        >
          Revaluation Requests
        </Typography>

        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ mt: 0.5 }}
        >
          Review student revaluation applications
          for your assigned subjects.
        </Typography>

      </Box>

      {/* =====================================================
          ERROR
      ===================================================== */}

      {error && (

        <Alert
          severity="error"
          sx={{ mb: 3 }}
        >
          {error}
        </Alert>

      )}

      {/* =====================================================
          SUMMARY CARDS
      ===================================================== */}

      <Grid
        container
        spacing={2}
        sx={{ mb: 3 }}
      >

        {/* Pending */}

        <Grid item xs={12} sm={6} md={3}>

          <Card>

            <CardContent>

              <Typography
                variant="body2"
                color="text.secondary"
              >
                Pending
              </Typography>

              <Typography
                variant="h4"
                fontWeight="bold"
                sx={{ mt: 1 }}
              >
                {summary.pending}
              </Typography>

              <Typography
                variant="caption"
                color="text.secondary"
              >
                Waiting for review
              </Typography>

            </CardContent>

          </Card>

        </Grid>

        {/* Students */}

        <Grid item xs={12} sm={6} md={3}>

          <Card>

            <CardContent>

              <Typography
                variant="body2"
                color="text.secondary"
              >
                Students Applied
              </Typography>

              <Typography
                variant="h4"
                fontWeight="bold"
                sx={{ mt: 1 }}
              >
                {summary.students_applied}
              </Typography>

              <Typography
                variant="caption"
                color="text.secondary"
              >
                Unique students
              </Typography>

            </CardContent>

          </Card>

        </Grid>

        {/* Under Review */}

        <Grid item xs={12} sm={6} md={3}>

          <Card>

            <CardContent>

              <Typography
                variant="body2"
                color="text.secondary"
              >
                Under Review
              </Typography>

              <Typography
                variant="h4"
                fontWeight="bold"
                sx={{ mt: 1 }}
              >
                {summary.under_review}
              </Typography>

              <Typography
                variant="caption"
                color="text.secondary"
              >
                Currently reviewing
              </Typography>

            </CardContent>

          </Card>

        </Grid>

        {/* Completed */}

        <Grid item xs={12} sm={6} md={3}>

          <Card>

            <CardContent>

              <Typography
                variant="body2"
                color="text.secondary"
              >
                Completed
              </Typography>

              <Typography
                variant="h4"
                fontWeight="bold"
                sx={{ mt: 1 }}
              >
                {summary.completed}
              </Typography>

              <Typography
                variant="caption"
                color="text.secondary"
              >
                Completed reviews
              </Typography>

            </CardContent>

          </Card>

        </Grid>

      </Grid>

      {/* =====================================================
          REQUEST TABLE
      ===================================================== */}

      <Card>

        <CardContent>

          <Typography
            variant="h6"
            fontWeight="bold"
            sx={{ mb: 2 }}
          >
            Student Revaluation Applications
          </Typography>

          {requests.length === 0 ? (

            <Alert severity="info">
              No revaluation requests found.
            </Alert>

          ) : (

            <TableContainer
              component={Paper}
              variant="outlined"
            >

              <Table>

                <TableHead>

                  <TableRow>

                    <TableCell>
                      <b>Student</b>
                    </TableCell>

                    <TableCell>
                      <b>USN</b>
                    </TableCell>

                    <TableCell>
                      <b>Exam</b>
                    </TableCell>

                    <TableCell>
                      <b>Subject</b>
                    </TableCell>

                    <TableCell>
                      <b>Original Marks</b>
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

                  {requests.map((request) => (

                    <TableRow
                      key={request.id}
                      hover
                    >

                      {/* Student */}

                      <TableCell>

                        <Typography
                          fontWeight="bold"
                        >
                          {request.student_name || "-"}
                        </Typography>

                      </TableCell>

                      {/* USN */}

                      <TableCell>
                        {request.usn || "-"}
                      </TableCell>

                      {/* Exam */}

                      <TableCell>

                        <Typography
                          fontWeight="bold"
                        >
                          {request.exam_code || "-"}
                        </Typography>

                        <Typography
                          variant="caption"
                          color="text.secondary"
                        >
                          {request.exam_name || "-"}
                        </Typography>

                      </TableCell>

                      {/* Subject */}

                      <TableCell>

                        <Typography
                          fontWeight="bold"
                        >
                          {request.subject_code || "-"}
                        </Typography>

                        <Typography
                          variant="caption"
                          color="text.secondary"
                        >
                          {request.subject_name || "-"}
                        </Typography>

                      </TableCell>

                      {/* Original Marks */}

                      <TableCell>

                        <Typography
                          fontWeight="bold"
                        >
                          {request.original_marks ?? "-"}
                        </Typography>

                      </TableCell>

                      {/* Status */}

                      <TableCell>

                        {getStatusChip(
                          request.status
                        )}

                      </TableCell>

                      {/* Action */}

                      <TableCell align="center">

                        <Button
                          variant="contained"
                          size="small"
                          startIcon={
                            <VisibilityIcon />
                          }
                          onClick={() =>
                            handleViewPaper(request)
                          }
                        >
                          View Paper
                        </Button>

                      </TableCell>

                    </TableRow>

                  ))}

                </TableBody>

              </Table>

            </TableContainer>

          )}

        </CardContent>

      </Card>

    </Box>
  );
}

export default TeacherRevaluation;