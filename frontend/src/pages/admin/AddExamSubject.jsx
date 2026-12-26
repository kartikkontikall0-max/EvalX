import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import axios from "axios";
import {
  Box,
  Paper,
  Typography,
  TextField,
  Button,
  MenuItem,
} from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import { toast } from "react-toastify";

function AddExamSubject() {
  const location = useLocation();
  const navigate = useNavigate();

  const exam = location.state?.exam;

  const [subjects, setSubjects] = useState([]);
  const [teachers, setTeachers] = useState([]);

  const [formData, setFormData] = useState({
    subject_id: "",
    teacher_id: "",
    exam_date: "",
    start_time: "",
    end_time: "",
  });

  useEffect(() => {
    loadSubjects();
    loadTeachers();
  }, []);

  const getToken = () => {
    return localStorage.getItem("token");
  };

  // =========================
  // LOAD SUBJECTS
  // =========================

  const loadSubjects = async () => {
    try {
      const response = await axios.get(
        "http://127.0.0.1:5000/subjects",
        {
          headers: {
            Authorization: `Bearer ${getToken()}`,
          },
        }
      );

      setSubjects(response.data);
    } catch (error) {
      console.error(
        "SUBJECTS ERROR:",
        error.response?.data || error.message
      );

      toast.error("Unable to load subjects");
    }
  };

  // =========================
  // LOAD TEACHERS
  // =========================

  const loadTeachers = async () => {
    try {
      const response = await axios.get(
        "http://127.0.0.1:5000/teachers",
        {
          headers: {
            Authorization: `Bearer ${getToken()}`,
          },
        }
      );

      setTeachers(response.data);
    } catch (error) {
      console.error(
        "TEACHERS ERROR:",
        error.response?.data || error.message
      );

      toast.error("Unable to load teachers");
    }
  };

  // =========================
  // CHANGE
  // =========================

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  // =========================
  // SAVE
  // =========================

  const handleSave = async () => {
    if (!formData.subject_id) {
      toast.error("Please select a subject");
      return;
    }

    if (!formData.teacher_id) {
      toast.error("Please select a teacher");
      return;
    }

    if (!formData.exam_date) {
      toast.error("Please select exam date");
      return;
    }

    if (!formData.start_time || !formData.end_time) {
      toast.error("Please select exam time");
      return;
    }

    try {
      const response = await axios.post(
        `http://127.0.0.1:5000/exams/${exam.id}/subjects`,
        {
          subject_id: formData.subject_id,
          teacher_id: formData.teacher_id,
          exam_date: formData.exam_date,
          start_time: formData.start_time,
          end_time: formData.end_time,
        },
        {
          headers: {
            Authorization: `Bearer ${getToken()}`,
          },
        }
      );

      console.log("ADD EXAM SUBJECT:", response.data);

      toast.success(
        response.data.message || "Subject added successfully"
      );

      navigate("/admin/exams/details", {
        state: {
          exam: exam,
        },
      });

    } catch (error) {
      console.error(
        "ADD EXAM SUBJECT ERROR:",
        error.response?.data || error.message
      );

      toast.error(
        error.response?.data?.message ||
        "Unable to add subject"
      );
    }
  };

  // =========================
  // EXAM NOT FOUND
  // =========================

  if (!exam) {
    return (
      <Box sx={{ p: 3 }}>
        <Typography variant="h5">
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

  // =========================
  // PAGE
  // =========================

  return (
    <Box sx={{ p: 3 }}>

      <Button
        startIcon={<ArrowBackIcon />}
        onClick={() =>
          navigate("/admin/exams/details", {
            state: { exam: exam },
          })
        }
        sx={{ mb: 3 }}
      >
        Back to Exam
      </Button>

      <Typography
        variant="h4"
        fontWeight="bold"
        sx={{ mb: 3 }}
      >
        Add Subject
      </Typography>

      <Paper
        elevation={3}
        sx={{
          p: 4,
          borderRadius: 3,
          maxWidth: 800,
        }}
      >

        <Typography
          variant="h6"
          fontWeight="bold"
          sx={{ mb: 3 }}
        >
          {exam.exam_name}
        </Typography>

        <Typography
          color="text.secondary"
          sx={{ mb: 3 }}
        >
          Exam Code: {exam.exam_code} | Semester: {exam.semester} |{" "}
          Department: {exam.department}
        </Typography>

        {/* SUBJECT */}

        <TextField
          select
          fullWidth
          label="Subject"
          name="subject_id"
          value={formData.subject_id}
          onChange={handleChange}
          sx={{ mb: 3 }}
        >
          {subjects.map((subject) => (
            <MenuItem
              key={subject.id}
              value={subject.id}
            >
              {subject.subject_name}
            </MenuItem>
          ))}
        </TextField>

        {/* TEACHER */}

        <TextField
          select
          fullWidth
          label="Teacher"
          name="teacher_id"
          value={formData.teacher_id}
          onChange={handleChange}
          sx={{ mb: 3 }}
        >
          {teachers.map((teacher) => (
            <MenuItem
              key={teacher.id}
              value={teacher.id}
            >
              {teacher.full_name}
            </MenuItem>
          ))}
        </TextField>

        {/* DATE */}

        <TextField
          fullWidth
          type="date"
          label="Exam Date"
          name="exam_date"
          value={formData.exam_date}
          onChange={handleChange}
          InputLabelProps={{
            shrink: true,
          }}
          sx={{ mb: 3 }}
        />

        {/* START TIME */}

        <TextField
          fullWidth
          type="time"
          label="Start Time"
          name="start_time"
          value={formData.start_time}
          onChange={handleChange}
          InputLabelProps={{
            shrink: true,
          }}
          sx={{ mb: 3 }}
        />

        {/* END TIME */}

        <TextField
          fullWidth
          type="time"
          label="End Time"
          name="end_time"
          value={formData.end_time}
          onChange={handleChange}
          InputLabelProps={{
            shrink: true,
          }}
          sx={{ mb: 3 }}
        />

        {/* SAVE */}

        <Box
          sx={{
            display: "flex",
            gap: 2,
            justifyContent: "flex-end",
          }}
        >

          <Button
            variant="outlined"
            onClick={() =>
              navigate("/admin/exams/details", {
                state: { exam: exam },
              })
            }
          >
            Cancel
          </Button>

          <Button
            variant="contained"
            onClick={handleSave}
          >
            Add Subject
          </Button>

        </Box>

      </Paper>
    </Box>
  );
}

export default AddExamSubject;