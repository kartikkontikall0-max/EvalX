import { useState, useEffect } from "react";
import { Box, Typography, Button } from "@mui/material";
import { toast } from "react-toastify";

import StudentTable from "../../components/student/studenttable";
import StudentSearchBar from "../../components/student/studentsearchbar";
import StudentDialog from "../../components/student/studentdialog";
import DeleteStudentDialog from "../../components/student/deletestudentdialog";

import departmentService from "../../services/departmentservice";
import studentService from "../../services/studentservice";

function Students() {
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selectedStudent, setSelectedStudent] = useState(null);

  const [students, setStudents] = useState([]);
  const [departments, setDepartments] = useState([]);

  const initialFormData = {
    usn: "",
    name: "",
    email: "",
    phone: "",
    password: "",
    department: "",
    semester: "",
    section: "",
    admissionYear: "",
    parentName: "",
    parentPhone: "",
    status: "Active",
  };

  const [formData, setFormData] = useState(initialFormData);

  // ==============================
  // LOAD DATA
  // ==============================

  useEffect(() => {
    loadStudents();
    loadDepartments();
  }, []);

  const loadStudents = async () => {
    try {
      const data = await studentService.getStudents();

      console.log("STUDENTS:", data);

      setStudents(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD STUDENTS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load students"
      );
    }
  };

  const loadDepartments = async () => {
    try {
      const data = await departmentService.getDepartments();

      console.log("DEPARTMENTS:", data);

      setDepartments(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD DEPARTMENTS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load departments"
      );
    }
  };

  // ==============================
  // SEARCH
  // ==============================

  const filteredStudents = students.filter((student) =>
    (student.full_name || "")
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  // ==============================
  // FORM CHANGE
  // ==============================

  const handleChange = (e) => {
    setFormData((prev) => ({
      ...prev,
      [e.target.name]: e.target.value,
    }));
  };

  // ==============================
  // ADD STUDENT
  // ==============================

  const handleAddStudent = () => {
    setEditingId(null);
    setFormData({ ...initialFormData });
    setOpen(true);
  };

  // ==============================
  // SAVE STUDENT
  // ==============================

  const handleSave = async () => {
    try {
      if (!formData.name.trim()) {
        toast.error("Student name is required");
        return;
      }

      if (!formData.email.trim()) {
        toast.error("Email is required");
        return;
      }

      if (!formData.department) {
        toast.error("Please select a department");
        return;
      }

      if (editingId === null) {
        if (!formData.password) {
          toast.error("Password is required for a new student");
          return;
        }
        if (formData.password.length < 6) {
          toast.error("Password must be at least 6 characters");
          return;
        }
      }

      const payload = {
        usn: formData.usn.trim(),

        full_name: formData.name.trim(),

        email: formData.email.trim().toLowerCase(),

        phone: formData.phone.trim(),

        department_id: Number(formData.department),

        semester:
          formData.semester === ""
            ? null
            : Number(formData.semester),

        section: formData.section.trim(),

        admission_year:
          formData.admissionYear === ""
            ? null
            : Number(formData.admissionYear),

        parent_name: formData.parentName.trim(),

        parent_phone: formData.parentPhone.trim(),

        status: formData.status,
      };

      if (editingId === null) {
        payload.password = formData.password;
      }

      let response;

      if (editingId !== null) {
        response = await studentService.updateStudent(
          editingId,
          payload
        );
      } else {
        response = await studentService.addStudent(
          payload
        );
      }

      console.log("STUDENT RESPONSE:", response);

      if (response.success) {
        toast.success(response.message);

        await loadStudents();

        setOpen(false);
        setEditingId(null);
        setFormData({ ...initialFormData });
      } else {
        toast.error(
          response.message ||
            "Unable to save student"
        );
      }
    } catch (error) {
      console.error("SAVE STUDENT ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to save student"
      );
    }
  };

  // ==============================
  // EDIT STUDENT
  // ==============================

  const handleEdit = (student) => {
    console.log("EDIT STUDENT:", student);

    setEditingId(student.id);

    setFormData({
      usn: student.usn || "",

      name: student.full_name || "",

      email: student.email || "",

      phone: student.phone || "",

      password: "",

      // IMPORTANT:
      // Select needs department ID, not department name
      department:
        student.department_id !== null &&
        student.department_id !== undefined
          ? String(student.department_id)
          : "",

      semester:
        student.semester !== null &&
        student.semester !== undefined
          ? String(student.semester)
          : "",

      section: student.section || "",

      admissionYear:
        student.admission_year !== null &&
        student.admission_year !== undefined
          ? String(student.admission_year)
          : "",

      parentName: student.parent_name || "",

      parentPhone: student.parent_phone || "",

      status: student.status || "Active",
    });

    setOpen(true);
  };

  // ==============================
  // DELETE CLICK
  // ==============================

  const handleDeleteClick = (student) => {
    setSelectedStudent(student);
    setDeleteOpen(true);
  };

  // ==============================
  // DELETE STUDENT
  // ==============================

  const handleDelete = async () => {
    if (!selectedStudent) {
      return;
    }

    try {
      const response =
        await studentService.deleteStudent(
          selectedStudent.id
        );

      if (response.success) {
        toast.success(response.message);

        await loadStudents();
      } else {
        toast.error(
          response.message ||
            "Unable to delete student"
        );
      }
    } catch (error) {
      console.error("DELETE STUDENT ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to delete student"
      );
    } finally {
      setDeleteOpen(false);
      setSelectedStudent(null);
    }
  };

  // ==============================
  // UI
  // ==============================

  return (
    <>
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
          variant="h4"
          fontWeight="bold"
        >
          Students
        </Typography>

        <Button
          variant="contained"
          onClick={handleAddStudent}
        >
          Add Student
        </Button>
      </Box>

      {/* SEARCH */}

      <StudentSearchBar
        value={search}
        onChange={(e) =>
          setSearch(e.target.value)
        }
      />

      {/* TABLE */}

      <StudentTable
        students={filteredStudents}
        onEdit={handleEdit}
        onDelete={handleDeleteClick}
      />

      {/* ADD / EDIT DIALOG */}

      <StudentDialog
        open={open}
        onClose={() => {
          setOpen(false);
          setEditingId(null);
          setFormData({ ...initialFormData });
        }}
        formData={formData}
        onChange={handleChange}
        onSave={handleSave}
        editing={editingId !== null}
        departments={departments}
      />

      {/* DELETE DIALOG */}

      <DeleteStudentDialog
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setSelectedStudent(null);
        }}
        onDelete={handleDelete}
      />
    </>
  );
}

export default Students;