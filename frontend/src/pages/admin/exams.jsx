import { useState, useEffect } from "react";
import { Box, Typography, Button } from "@mui/material";
import { toast } from "react-toastify";
import { useNavigate } from "react-router-dom";

import ExamTable from "../../components/exam/examtable";
import ExamSearchBar from "../../components/exam/examsearchbar";
import ExamDialog from "../../components/exam/examdialog";
import DeleteExamDialog from "../../components/exam/deleteexamdialog";

import examService from "../../services/examservice";

function Exams() {
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  const navigate = useNavigate();

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selectedExam, setSelectedExam] = useState(null);

  const [exams, setExams] = useState([]);
  const [departments, setDepartments] = useState([]);

  // =========================
  // FORM DATA
  // =========================

  const [formData, setFormData] = useState({
    code: "",
    name: "",
    department: "",
    semester: "",
    totalMarks: "",
    passMarks: "",
    status: "Upcoming",
  });

  // =========================
  // LOAD DATA
  // =========================

  useEffect(() => {
    loadExams();
    loadDepartments();
  }, []);

  // =========================
  // LOAD EXAMS
  // =========================

  const loadExams = async () => {
    try {
      const data = await examService.getExams();

      setExams(data);
    } catch (error) {
      console.error("LOAD EXAMS ERROR:", error);

      toast.error("Unable to load exams");
    }
  };

  // =========================
  // LOAD DEPARTMENTS
  // =========================

  const loadDepartments = async () => {
    try {
      const token = localStorage.getItem("token");

      const response = await fetch(
        "http://127.0.0.1:5000/departments",
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      setDepartments(data);
    } catch (error) {
      console.error("LOAD DEPARTMENTS ERROR:", error);
    }
  };

  // =========================
  // SEARCH
  // =========================

  const filteredExams = exams.filter((exam) =>
    (exam.exam_name || "")
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  // =========================
  // FORM CHANGE
  // =========================

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
  };

  // =========================
  // OPEN EXAM
  // =========================

  const handleOpen = (exam) => {
    navigate("/admin/exams/details", {
      state: {
        exam: exam,
      },
    });
  };

  // =========================
  // DELETE CLICK
  // =========================

  const handleDeleteClick = (exam) => {
    setSelectedExam(exam);
    setDeleteOpen(true);
  };

  // =========================
  // SAVE EXAM
  // =========================

  const handleSave = async () => {
    try {
      const payload = {
        exam_code: formData.code,
        exam_name: formData.name,
        exam_type: "Theory",

        semester: formData.semester,
        department_id: formData.department,

        total_marks: formData.totalMarks,
        pass_marks: formData.passMarks,

        status: formData.status,
      };

      console.log("EXAM PAYLOAD:", payload);

      let response;

      if (editingId) {
        response = await examService.updateExam(
          editingId,
          payload
        );
      } else {
        response = await examService.addExam(
          payload
        );
      }

      if (response.success) {
        toast.success(response.message);

        await loadExams();

        setOpen(false);
        setEditingId(null);

        resetForm();
      }
    } catch (error) {
      console.error("SAVE EXAM ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to save exam"
      );
    }
  };

  // =========================
  // EDIT EXAM
  // =========================

  const handleEdit = (exam) => {
    setEditingId(exam.id);

    setFormData({
      code: exam.exam_code || "",
      name: exam.exam_name || "",
      department: exam.department_id || "",
      semester: exam.semester || "",
      totalMarks: exam.total_marks || exam.totalMarks || "",
      passMarks: exam.pass_marks || exam.passMarks || "",
      status: exam.status || "Upcoming",
    });

    setOpen(true);
  };

  // =========================
  // DELETE EXAM
  // =========================

  const handleDelete = async () => {
    if (!selectedExam) {
      return;
    }

    try {
      const response =
        await examService.deleteExam(
          selectedExam.id
        );

      if (response.success) {
        toast.success(response.message);

        await loadExams();
      }
    } catch (error) {
      console.error("DELETE EXAM ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to delete exam"
      );
    }

    setDeleteOpen(false);
    setSelectedExam(null);
  };

  // =========================
  // RESET FORM
  // =========================

  const resetForm = () => {
    setFormData({
      code: "",
      name: "",
      department: "",
      semester: "",
      totalMarks: "",
      passMarks: "",
      status: "Upcoming",
    });
  };

  // =========================
  // UI
  // =========================

  return (
    <>
      {/* =========================
          HEADER
      ========================= */}

      <Box
        sx={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          mb: 2,
        }}
      >
        <Typography
          variant="h4"
          fontWeight="bold"
        >
          Exams
        </Typography>

        <Button
          variant="contained"
          onClick={() => {
            setEditingId(null);
            resetForm();
            setOpen(true);
          }}
        >
          Add Exam
        </Button>
      </Box>

      {/* =========================
          SEARCH
      ========================= */}

      <ExamSearchBar
        value={search}
        onChange={(e) =>
          setSearch(e.target.value)
        }
      />

      {/* =========================
          EXAM TABLE
      ========================= */}

      <ExamTable
        exams={filteredExams}
        onOpen={handleOpen}
        onEdit={handleEdit}
        onDelete={handleDeleteClick}
      />

      {/* =========================
          ADD / EDIT EXAM
      ========================= */}

      <ExamDialog
        open={open}
        onClose={() => setOpen(false)}
        formData={formData}
        onChange={handleChange}
        onSave={handleSave}
        editing={editingId !== null}
        departments={departments}
      />

      {/* =========================
          DELETE EXAM
      ========================= */}

      <DeleteExamDialog
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setSelectedExam(null);
        }}
        onDelete={handleDelete}
      />
    </>
  );
}

export default Exams;