import { useState, useEffect } from "react";
import { Box, Typography, Button } from "@mui/material";
import { toast } from "react-toastify";

import SubjectTable from "../../components/subject/subjecttable";
import SubjectSearchBar from "../../components/subject/subjectsearchbar";
import SubjectDialog from "../../components/subject/subjectdialog";
import DeleteSubjectDialog from "../../components/subject/deletesubjectdialog";

import subjectService from "../../services/subjectservice";
import departmentService from "../../services/departmentservice";
import teacherService from "../../services/teacherservice";

function Subjects() {
  const [search, setSearch] = useState("");

  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [selectedSubject, setSelectedSubject] = useState(null);

  const [subjects, setSubjects] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [teachers, setTeachers] = useState([]);

  // ==========================================
  // INITIAL FORM DATA
  // ==========================================

  const initialFormData = {
    subject_code: "",
    subject_name: "",
    department_id: "",
    semester: "",
    credits: "",
    teacher_id: "",
    type: "Theory",
    status: "Active",
  };

  const [formData, setFormData] = useState(initialFormData);

  // ==========================================
  // LOAD DATA
  // ==========================================

  useEffect(() => {
    loadSubjects();
    loadDepartments();
    loadTeachers();
  }, []);

  // ==========================================
  // LOAD SUBJECTS
  // ==========================================

  const loadSubjects = async () => {
    try {
      const data = await subjectService.getSubjects();

      console.log("SUBJECTS:", data);

      setSubjects(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD SUBJECTS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load subjects"
      );
    }
  };

  // ==========================================
  // LOAD DEPARTMENTS
  // ==========================================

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

  // ==========================================
  // LOAD TEACHERS
  // ==========================================

  const loadTeachers = async () => {
    try {
      const data = await teacherService.getTeachers();

      console.log("TEACHERS:", data);

      setTeachers(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error("LOAD TEACHERS ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to load teachers"
      );
    }
  };

  // ==========================================
  // SEARCH
  // ==========================================

  const filteredSubjects = subjects.filter((subject) =>
    (subject.subject_name || "")
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  // ==========================================
  // FORM CHANGE
  // ==========================================

  const handleChange = (e) => {
    const { name, value } = e.target;

    setFormData((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  // ==========================================
  // ADD SUBJECT
  // ==========================================

  const handleAddSubject = () => {
    setEditingId(null);

    setFormData({
      ...initialFormData,
    });

    setOpen(true);
  };

  // ==========================================
  // SAVE SUBJECT
  // ==========================================

  const handleSave = async () => {
    try {
      // ------------------------------
      // VALIDATION
      // ------------------------------

      if (!formData.subject_code?.trim()) {
        toast.error("Subject code is required");
        return;
      }

      if (!formData.subject_name?.trim()) {
        toast.error("Subject name is required");
        return;
      }

      if (!formData.department_id) {
        toast.error("Please select a department");
        return;
      }

      // ------------------------------
      // CREATE PAYLOAD
      // ------------------------------

      const payload = {
        subject_code: formData.subject_code.trim(),

        subject_name: formData.subject_name.trim(),

        department_id: Number(
          formData.department_id
        ),

        semester:
          formData.semester === ""
            ? null
            : Number(formData.semester),

        credits:
          formData.credits === ""
            ? null
            : Number(formData.credits),

        teacher_id:
          formData.teacher_id === ""
            ? null
            : Number(formData.teacher_id),

        type: formData.type || "Theory",

        status: formData.status || "Active",
      };

      console.log(
        "================================"
      );

      console.log(
        "SUBJECT PAYLOAD:",
        payload
      );

      console.log(
        "================================"
      );

      // ------------------------------
      // UPDATE
      // ------------------------------

      let response;

      if (editingId !== null) {
        response =
          await subjectService.updateSubject(
            editingId,
            payload
          );
      }

      // ------------------------------
      // ADD
      // ------------------------------

      else {
        response =
          await subjectService.addSubject(
            payload
          );
      }

      console.log(
        "SUBJECT RESPONSE:",
        response
      );

      // ------------------------------
      // SUCCESS
      // ------------------------------

      if (response?.success) {
        toast.success(
          response.message ||
            "Subject saved successfully"
        );

        await loadSubjects();

        setOpen(false);

        setEditingId(null);

        setFormData({
          ...initialFormData,
        });

        return;
      }

      // ------------------------------
      // BACKEND ERROR
      // ------------------------------

      toast.error(
        response?.message ||
          "Unable to save subject"
      );
    } catch (error) {
      console.error(
        "SAVE SUBJECT ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to save subject"
      );
    }
  };

  // ==========================================
  // EDIT SUBJECT
  // ==========================================

  const handleEdit = (subject) => {
    console.log(
      "EDIT SUBJECT:",
      subject
    );

    setEditingId(subject.id);

    setFormData({
      subject_code:
        subject.subject_code || "",

      subject_name:
        subject.subject_name || "",

      department_id:
        subject.department_id !== null &&
        subject.department_id !== undefined
          ? String(subject.department_id)
          : "",

      semester:
        subject.semester !== null &&
        subject.semester !== undefined
          ? String(subject.semester)
          : "",

      credits:
        subject.credits !== null &&
        subject.credits !== undefined
          ? String(subject.credits)
          : "",

      teacher_id:
        subject.teacher_id !== null &&
        subject.teacher_id !== undefined
          ? String(subject.teacher_id)
          : "",

      type:
        subject.type || "Theory",

      status:
        subject.status || "Active",
    });

    setOpen(true);
  };

  // ==========================================
  // DELETE CLICK
  // ==========================================

  const handleDeleteClick = (subject) => {
    setSelectedSubject(subject);

    setDeleteOpen(true);
  };

  // ==========================================
  // DELETE SUBJECT
  // ==========================================

  const handleDelete = async () => {
    if (!selectedSubject) {
      return;
    }

    try {
      const response =
        await subjectService.deleteSubject(
          selectedSubject.id
        );

      console.log(
        "DELETE RESPONSE:",
        response
      );

      if (response?.success) {
        toast.success(
          response.message ||
            "Subject deleted successfully"
        );

        await loadSubjects();
      } else {
        toast.error(
          response?.message ||
            "Unable to delete subject"
        );
      }
    } catch (error) {
      console.error(
        "DELETE SUBJECT ERROR:",
        error
      );

      toast.error(
        error.response?.data?.message ||
          error.response?.data?.error ||
          "Unable to delete subject"
      );
    } finally {
      setDeleteOpen(false);

      setSelectedSubject(null);
    }
  };

  // ==========================================
  // CLOSE SUBJECT DIALOG
  // ==========================================

  const handleClose = () => {
    setOpen(false);

    setEditingId(null);

    setFormData({
      ...initialFormData,
    });
  };

  // ==========================================
  // UI
  // ==========================================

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
          Subjects
        </Typography>

        <Button
          variant="contained"
          onClick={handleAddSubject}
        >
          Add Subject
        </Button>
      </Box>

      {/* SEARCH */}

      <SubjectSearchBar
        value={search}
        onChange={(e) =>
          setSearch(e.target.value)
        }
      />

      {/* SUBJECT TABLE */}

      <SubjectTable
        subjects={filteredSubjects}
        onEdit={handleEdit}
        onDelete={handleDeleteClick}
      />

      {/* SUBJECT DIALOG */}

      <SubjectDialog
        open={open}
        onClose={handleClose}
        formData={formData}
        onChange={handleChange}
        onSave={handleSave}
        editing={editingId !== null}
        departments={departments}
        teachers={teachers}
      />

      {/* DELETE DIALOG */}

      <DeleteSubjectDialog
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setSelectedSubject(null);
        }}
        onDelete={handleDelete}
      />
    </>
  );
}

export default Subjects;