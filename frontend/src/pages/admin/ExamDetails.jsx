import { useLocation, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import axios from "axios";

import {
  Box,
  Typography,
  Paper,
  Button,
  Chip,
  Divider,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  IconButton,
} from "@mui/material";

import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import AddIcon from "@mui/icons-material/Add";
import EditIcon from "@mui/icons-material/Edit";
import DeleteIcon from "@mui/icons-material/Delete";

import { toast } from "react-toastify";

function ExamDetails() {
  const location = useLocation();
  const navigate = useNavigate();

  const exam = location.state?.exam;

  const [examSubjects, setExamSubjects] = useState([]);
  const [loading, setLoading] = useState(true);

  // ==========================================
  // LOAD SUBJECTS
  // ==========================================

  useEffect(() => {
    if (exam?.id) {
      loadExamSubjects();
    }
  }, [exam]);

  const loadExamSubjects = async () => {
    try {
      const token = localStorage.getItem("token");

      const response = await axios.get(
        `http://127.0.0.1:5000/exams/${exam.id}/subjects`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      console.log("EXAM SUBJECTS:", response.data);

      console.log("EXAM SUBJECTS API RESPONSE:", response.data);

response.data.forEach((item) => {
  console.log("SUBJECT:", item.subject_name);
  console.log("TEACHER:", item.teacher);
  console.log("DATE:", item.exam_date);
  console.log("DATE FORMAT:", item.date);
  console.log("START:", item.start_time);
  console.log("START FORMAT:", item.startTime);
  console.log("END:", item.end_time);
  console.log("END FORMAT:", item.endTime);
});

setExamSubjects(response.data);
    } catch (error) {
      console.error(
        "Exam subjects error:",
        error.response?.data || error.message
      );

      setExamSubjects([]);
    } finally {
      setLoading(false);
    }
  };

  // ==========================================
  // EXAM NOT FOUND
  // ==========================================

  if (!exam) {
    return (
      <Box sx={{ p: 3 }}>
        <Typography variant="h5" fontWeight="bold">
          Exam not found
        </Typography>

        <Button
          sx={{ mt: 2 }}
          variant="contained"
          onClick={() => navigate("/admin/exams")}
        >
          Back to Exams
        </Button>
      </Box>
    );
  }

  // ==========================================
  // ADD SUBJECT
  // ==========================================

  const handleAddSubject = () => {
    navigate("/admin/exams/add-subject", {
      state: {
        exam: exam,
      },
    });
  };

  // ==========================================
  // EDIT SUBJECT
  // ==========================================

  const handleEditSubject = (subject) => {
    navigate("/admin/exams/add-subject", {
      state: {
        exam: exam,
        editSubject: subject,
      },
    });
  };

// ==========================================
// OPEN QUESTION PAPER
// ==========================================

  const handleQuestionPaper = (subject) => {
    navigate("/admin/question-papers", {
      state: {
        exam: exam,
        subject: subject,
      },
    });
  };

  // ==========================================
  // DELETE SUBJECT
  // ==========================================

  const handleDeleteSubject = async (subject) => {
    const confirmDelete = window.confirm(
      `Are you sure you want to remove "${subject.subject_name}" from this exam?`
    );

    if (!confirmDelete) {
      return;
    }

    try {
      const token = localStorage.getItem("token");

      const response = await axios.delete(
        `http://127.0.0.1:5000/exams/${exam.id}/subjects/${subject.subject_id}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (response.data.success) {
        toast.success(
          response.data.message || "Subject removed successfully"
        );

        loadExamSubjects();
      }
    } catch (error) {
      console.error(
        "Delete subject error:",
        error.response?.data || error.message
      );

      toast.error(
        error.response?.data?.message ||
          "Unable to delete subject"
      );
    }
  };

  // ==========================================
  // PAGE
  // ==========================================

  return (
    <Box sx={{ p: 3 }}>

      {/* BACK */}

      <Button
        startIcon={<ArrowBackIcon />}
        onClick={() => navigate("/admin/exams")}
        sx={{ mb: 3 }}
      >
        Back to Exams
      </Button>


      {/* EXAM NAME */}

      <Typography
        variant="h4"
        fontWeight="bold"
        sx={{ mb: 3 }}
      >
        {exam.exam_name}
      </Typography>


      {/* ======================================
          EXAM INFORMATION
      ====================================== */}

      <Paper
        elevation={3}
        sx={{
          p: 3,
          borderRadius: 3,
          mb: 3,
        }}
      >

        <Typography
          variant="h6"
          fontWeight="bold"
        >
          Exam Information
        </Typography>

        <Divider sx={{ my: 2 }} />

        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: {
              xs: "1fr",
              md: "1fr 1fr",
            },
            gap: 3,
          }}
        >

          <Box>
            <Typography color="text.secondary">
              Exam Code
            </Typography>

            <Typography fontWeight="bold">
              {exam.exam_code || "-"}
            </Typography>
          </Box>


          <Box>
            <Typography color="text.secondary">
              Exam Name
            </Typography>

            <Typography fontWeight="bold">
              {exam.exam_name || "-"}
            </Typography>
          </Box>


          <Box>
            <Typography color="text.secondary">
              Semester
            </Typography>

            <Typography fontWeight="bold">
              {exam.semester || "-"}
            </Typography>
          </Box>


          <Box>
            <Typography color="text.secondary">
              Department
            </Typography>

            <Typography fontWeight="bold">
              {exam.department || "-"}
            </Typography>
          </Box>

        </Box>

      </Paper>


      {/* ======================================
          SUBJECTS
      ====================================== */}

      <Paper
        elevation={3}
        sx={{
          p: 3,
          borderRadius: 3,
        }}
      >

        {/* HEADER */}

        <Box
          sx={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            mb: 2,
          }}
        >

          <Typography
            variant="h6"
            fontWeight="bold"
          >
            Subjects
          </Typography>

          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={handleAddSubject}
          >
            Add Subject
          </Button>

        </Box>

        <Divider sx={{ mb: 2 }} />


        {/* LOADING */}

        {loading && (
          <Typography sx={{ py: 3 }}>
            Loading subjects...
          </Typography>
        )}


        {/* NO SUBJECT */}

        {!loading && examSubjects.length === 0 && (
          <Box
            sx={{
              py: 5,
              textAlign: "center",
            }}
          >

            <Typography
              variant="h6"
              color="text.secondary"
            >
              No subjects added to this exam
            </Typography>

            <Typography
              color="text.secondary"
              sx={{ mt: 1 }}
            >
              Click "Add Subject" to add subjects.
            </Typography>

          </Box>
        )}


        {/* ======================================
            SUBJECT TABLE
        ====================================== */}

        {!loading && examSubjects.length > 0 && (

          <TableContainer>

            <Table>

              <TableHead>

                <TableRow>

                  <TableCell>
                    <b>Subject Code</b>
                  </TableCell>

                  <TableCell>
                    <b>Subject</b>
                  </TableCell>

                  <TableCell>
                    <b>Teacher</b>
                  </TableCell>

                  <TableCell>
                    <b>Date</b>
                  </TableCell>

                  <TableCell>
                    <b>Time</b>
                  </TableCell>

                  <TableCell>
                    <b>Question Paper</b>
                  </TableCell>

                  <TableCell align="center">
                    <b>Actions</b>
                  </TableCell>

                </TableRow>

              </TableHead>


              <TableBody>

            {examSubjects.map((subject) => (

              <TableRow key={subject.id}>

                {/* SUBJECT CODE */}

                <TableCell>
                  {subject.subject_code || "-"}
                </TableCell>


                {/* SUBJECT */}

                <TableCell>
                  <Typography fontWeight="bold">
                    {subject.subject_name || "-"}
                  </Typography>
                </TableCell>


                {/* TEACHER */}

                <TableCell>
                  {subject.teacher || "Not Assigned"}
                </TableCell>


                {/* DATE */}

                <TableCell>
                  {subject.date
                    ? new Date(
                        `${subject.date}T00:00:00`
                      ).toLocaleDateString()
                    : "-"}
                </TableCell>


                {/* TIME */}

                <TableCell>
                  {subject.startTime && subject.endTime
                    ? `${subject.startTime} - ${subject.endTime}`
                    : "-"}
                </TableCell>


                {/* QUESTION PAPER */}

                <TableCell>

                  <Chip
                    label={
                      subject.question_paper_status === "Added"
                        ? "Added"
                        : "Not Added"
                    }
                    color={
                      subject.question_paper_status === "Added"
                        ? "success"
                        : "warning"
                    }
                    size="small"
                    onClick={() => handleQuestionPaper(subject)}
                    clickable
                    sx={{
                      cursor: "pointer",
                    }}
                  />

                </TableCell>


                {/* ACTIONS */}

                <TableCell align="center">

                  <IconButton
                    color="primary"
                    onClick={() =>
                      handleEditSubject(subject)
                    }
                  >
                    <EditIcon />
                  </IconButton>

                  <IconButton
                    color="error"
                    onClick={() =>
                      handleDeleteSubject(subject)
                    }
                  >
                    <DeleteIcon />
                  </IconButton>

                </TableCell>

              </TableRow>

            ))}

              </TableBody>

            </Table>

          </TableContainer>

        )}

      </Paper>

    </Box>
  );
}

export default ExamDetails;