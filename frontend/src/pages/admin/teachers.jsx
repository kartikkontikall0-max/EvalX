import { useState, useEffect } from "react";
import { Box, Typography, Button } from "@mui/material";
import { toast } from "react-toastify";

import TeacherTable from "../../components/teacher/teachertable";
import TeacherSearchBar from "../../components/teacher/teachersearchbar";
import TeacherDialog from "../../components/teacher/teacherdialog";
import DeleteTeacherDialog from "../../components/teacher/deleteteacherdialog";

import teacherService from "../../services/teacherservice";
import departmentService from "../../services/departmentservice";

function Teachers() {
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selectedTeacher, setSelectedTeacher] = useState(null);

  const [teachers, setTeachers] = useState([]);
  const [departments, setDepartments] = useState([]);

  // =========================================================
  // INITIAL FORM
  // =========================================================

  const initialFormData = {
    teacher_id: "",
    full_name: "",
    email: "",
    phone: "",
    department: "",
    designation: "",
    qualification: "",
    experience: "",
    status: "Active",
  };

  const [formData, setFormData] =
    useState(initialFormData);

  // =========================================================
  // LOAD DATA
  // =========================================================

  useEffect(() => {
    loadTeachers();
    loadDepartments();
  }, []);

  const loadTeachers = async () => {
    try {
      const data = await teacherService.getTeachers();

      setTeachers(data);
    } catch (error) {
      console.error("LOAD TEACHERS ERROR:", error);

      toast.error("Unable to load teachers");
    }
  };

  const loadDepartments = async () => {
    try {
      const data =
        await departmentService.getDepartments();

      setDepartments(data);
    } catch (error) {
      console.error(
        "LOAD DEPARTMENTS ERROR:",
        error
      );

      toast.error("Unable to load departments");
    }
  };

  // =========================================================
  // SEARCH
  // =========================================================

  const filteredTeachers = teachers.filter(
    (teacher) =>
      (teacher.full_name || "")
        .toLowerCase()
        .includes(search.toLowerCase())
  );

  // =========================================================
  // FORM CHANGE
  // =========================================================

  const handleChange = (e) => {
    setFormData((prev) => ({
      ...prev,
      [e.target.name]: e.target.value,
    }));
  };

  // =========================================================
  // DELETE CLICK
  // =========================================================

  const handleDeleteClick = (teacher) => {
    setSelectedTeacher(teacher);
    setDeleteOpen(true);
  };

  // =========================================================
  // SAVE TEACHER
  // =========================================================

  const handleSave = async () => {
    try {
      const payload = {
        // IMPORTANT:
        // This is the teacher's displayed ID.
        // It is NOT teachers.id.
        teacher_id:
          formData.teacher_id === ""
            ? null
            : Number(formData.teacher_id),

        full_name:
          formData.full_name.trim(),

        email:
          formData.email.trim().toLowerCase(),

        phone:
          formData.phone.trim() || null,

        department_id:
          Number(formData.department),

        designation:
          formData.designation.trim() || null,

        qualification:
          formData.qualification.trim() || null,

        experience:
          formData.experience === ""
            ? null
            : Number(formData.experience),

        status:
          formData.status,
      };

      let response;

      // =====================================================
      // UPDATE
      // =====================================================

      if (editingId !== null) {
        response =
          await teacherService.updateTeacher(
            editingId,
            payload
          );
      }

      // =====================================================
      // ADD
      // =====================================================

      else {
        response =
          await teacherService.addTeacher(
            payload
          );
      }

      if (response.success) {
        toast.success(response.message);

        await loadTeachers();

        setOpen(false);

        setEditingId(null);

        setFormData({
          ...initialFormData,
        });
      }
    } catch (error) {
      console.error(
        "SAVE TEACHER ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          "Unable to save teacher"
      );
    }
  };

  // =========================================================
  // EDIT TEACHER
  // =========================================================

  const handleEdit = (teacher) => {
    setEditingId(teacher.id);

    setFormData({
      teacher_id:
        teacher.teacher_id !== null &&
        teacher.teacher_id !== undefined
          ? String(teacher.teacher_id)
          : "",

      full_name:
        teacher.full_name || "",

      email:
        teacher.email || "",

      phone:
        teacher.phone || "",

      department:
        teacher.department_id !== null &&
        teacher.department_id !== undefined
          ? String(teacher.department_id)
          : "",

      designation:
        teacher.designation || "",

      qualification:
        teacher.qualification || "",

      experience:
        teacher.experience !== null &&
        teacher.experience !== undefined
          ? String(teacher.experience)
          : "",

      status:
        teacher.status || "Active",
    });

    setOpen(true);
  };

  // =========================================================
  // DELETE TEACHER
  // =========================================================

  const handleDelete = async () => {
    if (!selectedTeacher) {
      return;
    }

    try {
      const response =
        await teacherService.deleteTeacher(
          selectedTeacher.id
        );

      if (response.success) {
        toast.success(response.message);

        await loadTeachers();
      }
    } catch (error) {
      console.error(
        "DELETE TEACHER ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          "Unable to delete teacher"
      );
    } finally {
      setDeleteOpen(false);
      setSelectedTeacher(null);
    }
  };

  // =========================================================
  // ADD TEACHER
  // =========================================================

  const handleAddTeacher = () => {
    setEditingId(null);

    setFormData({
      ...initialFormData,
    });

    setOpen(true);
  };

  // =========================================================
  // UI
  // =========================================================

  return (
    <>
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
          Teachers
        </Typography>

        <Button
          variant="contained"
          onClick={handleAddTeacher}
        >
          Add Teacher
        </Button>
      </Box>

      <TeacherSearchBar
        value={search}
        onChange={(e) =>
          setSearch(e.target.value)
        }
      />

      <TeacherTable
        teachers={filteredTeachers}
        onEdit={handleEdit}
        onDelete={handleDeleteClick}
      />

      <TeacherDialog
        open={open}
        onClose={() => setOpen(false)}
        formData={formData}
        onChange={handleChange}
        onSave={handleSave}
        editing={editingId !== null}
        departments={departments}
      />

      <DeleteTeacherDialog
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setSelectedTeacher(null);
        }}
        onDelete={handleDelete}
      />
    </>
  );
}

export default Teachers;