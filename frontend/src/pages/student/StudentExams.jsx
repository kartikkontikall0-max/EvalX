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
  Stack,
  Divider,
} from "@mui/material";

import {
  MenuBook,
  CalendarMonth,
  ArrowForward,
  EventAvailable,
  Person,
  AccessTime,
  Subject,
} from "@mui/icons-material";

import axios from "axios";
import { useNavigate } from "react-router-dom";

const API = "http://127.0.0.1:5000";

export default function StudentExams() {
  const nav = useNavigate();

  const [exams, setExams] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const loadExams = async () => {
      try {
        const response = await axios.get(
          `${API}/student/exams`,
          {
            headers: {
              Authorization: `Bearer ${localStorage.getItem("token")}`,
            },
          }
        );

        console.log("STUDENT EXAMS RESPONSE:", response.data);

        // Backend returns:
        // { success: true, exams: [...] }

        if (response.data?.success) {
          setExams(
            Array.isArray(response.data.exams)
              ? response.data.exams
              : []
          );
        } else {
          setExams([]);
          setError(
            response.data?.message ||
              "Unable to load your exams."
          );
        }

      } catch (e) {
        console.error("STUDENT EXAMS ERROR:", e);

        setError(
          e.response?.data?.message ||
            "Unable to load your exams."
        );
      } finally {
        setLoading(false);
      }
    };

    loadExams();
  }, []);

  const formatDate = (date) => {
    if (!date) return "-";

    try {
      return new Date(date).toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
    } catch {
      return date;
    }
  };

  const formatTime = (time) => {
    if (!time) return "-";

    // Handles "10:30:00"
    const parts = String(time).split(":");

    if (parts.length < 2) {
      return String(time);
    }

    let hour = parseInt(parts[0], 10);
    const minute = parts[1];

    const ampm = hour >= 12 ? "PM" : "AM";

    hour = hour % 12;
    hour = hour || 12;

    return `${hour}:${minute} ${ampm}`;
  };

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

  return (
    <Box
      sx={{
        p: { xs: 2, md: 4 },
        background: "#f7f9fc",
        minHeight: "100vh",
      }}
    >
      {/* Header */}
      <Typography variant="h4" fontWeight={800}>
        My Exams
      </Typography>

      <Typography
        color="text.secondary"
        sx={{ mt: 0.5, mb: 4 }}
      >
        Your examinations and assigned subjects.
      </Typography>

      {/* Error */}
      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      {/* Empty */}
      {!error && !exams.length && (
        <Card sx={{ borderRadius: 4 }}>
          <CardContent
            sx={{
              p: 5,
              textAlign: "center",
            }}
          >
            <MenuBook
              sx={{
                fontSize: 55,
                color: "#90a4ae",
              }}
            />

            <Typography
              variant="h6"
              fontWeight={700}
              sx={{ mt: 2 }}
            >
              No exams available
            </Typography>

            <Typography color="text.secondary">
              Your assigned examinations will appear here.
            </Typography>
          </CardContent>
        </Card>
      )}

      {/* Exams */}
      <Grid container spacing={3}>
        {exams.map((exam) => (
          <Grid
            size={{ xs: 12, md: 6, lg: 4 }}
            key={`${exam.exam_id}-${exam.subject_id}`}
          >
            <Card
              sx={{
                height: "100%",
                borderRadius: 4,
                border: "1px solid #e5eaf0",
                boxShadow:
                  "0 8px 30px rgba(25,50,80,.06)",
                overflow: "hidden",
              }}
            >
              {/* Top bar */}
              <Box
                sx={{
                  height: 7,
                  background:
                    "linear-gradient(90deg,#1565c0,#00acc1)",
                }}
              />

              <CardContent sx={{ p: 3 }}>
                {/* Exam heading */}
                <Stack
                  direction="row"
                  justifyContent="space-between"
                  alignItems="flex-start"
                >
                  <Box>
                    <Typography
                      variant="overline"
                      color="primary"
                      fontWeight={800}
                    >
                      {exam.exam_code || "EXAM"}
                    </Typography>

                    <Typography
                      variant="h6"
                      fontWeight={800}
                    >
                      {exam.exam_name || "-"}
                    </Typography>
                  </Box>

                  <Chip
                    label={exam.status || "Scheduled"}
                    size="small"
                    color={
                      exam.status === "Upcoming"
                        ? "warning"
                        : "primary"
                    }
                  />
                </Stack>

                <Divider sx={{ my: 2.5 }} />

                {/* Subject */}
                <Stack spacing={1.5}>
                  <Info
                    icon={<Subject />}
                    label="Subject"
                    text={`${exam.subject_code || "-"} - ${
                      exam.subject_name || "-"
                    }`}
                  />

                  {/* Teacher */}
                  <Info
                    icon={<Person />}
                    label="Teacher"
                    text={exam.teacher_name || "-"}
                  />

                  {/* Date */}
                  <Info
                    icon={<CalendarMonth />}
                    label="Exam Date"
                    text={formatDate(exam.exam_date)}
                  />

                  {/* Time */}
                  <Info
                    icon={<AccessTime />}
                    label="Time"
                    text={`${formatTime(
                      exam.start_time
                    )} - ${formatTime(exam.end_time)}`}
                  />

                  {/* Semester */}
                  <Info
                    icon={<EventAvailable />}
                    label="Semester"
                    text={exam.semester ?? "-"}
                  />
                </Stack>

                {/* Marks */}
                <Box
                  sx={{
                    mt: 2.5,
                    p: 1.5,
                    borderRadius: 2,
                    background: "#f5f8fc",
                  }}
                >
                  <Typography
                    variant="body2"
                    color="text.secondary"
                  >
                    Total Marks
                  </Typography>

                  <Typography
                    fontWeight={800}
                    color="primary"
                  >
                    {exam.total_marks ?? 0}
                  </Typography>
                </Box>

                {/* Button */}
                <Button
                  fullWidth
                  variant="contained"
                  endIcon={<ArrowForward />}
                  sx={{
                    mt: 3,
                    borderRadius: 2,
                    py: 1.2,
                  }}
                  onClick={() =>
                    nav("/student/results", {
                      state: {
                        exam,
                      },
                    })
                  }
                >
                  View Result
                </Button>
              </CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>
    </Box>
  );
}

function Info({ icon, label, text }) {
  return (
    <Stack
      direction="row"
      spacing={1.2}
      alignItems="center"
    >
      <Box
        sx={{
          color: "#607d8b",
          display: "flex",
        }}
      >
        {icon}
      </Box>

      <Box>
        <Typography
          variant="caption"
          color="text.secondary"
          display="block"
        >
          {label}
        </Typography>

        <Typography
          variant="body2"
          fontWeight={600}
        >
          {text}
        </Typography>
      </Box>
    </Stack>
  );
}