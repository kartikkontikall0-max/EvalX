import React, { useEffect, useState } from "react";
import {
  Box,
  Paper,
  Grid,
  Container,
  Typography,
  Stack,
  TextField,
  MenuItem,
  Button,
  Divider,
  Alert,
  CircularProgress,
} from "@mui/material";

import {
  PersonAdd,
  School,
  Badge,
  AdminPanelSettings,
  ArrowBack,
} from "@mui/icons-material";

import { useNavigate } from "react-router-dom";
import axios from "axios";
import { toast } from "react-toastify";

const API = "http://127.0.0.1:5000";

export default function RegisterPage() {
  const navigate = useNavigate();

  const [role, setRole] = useState("student");
  const [departments, setDepartments] = useState([]);
  const [loadingDepartments, setLoadingDepartments] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    phone: "",

    // Student
    usn: "",
    department_id: "",
    semester: "",
    section: "",
    admission_year: "",
    parent_name: "",
    parent_phone: "",

    // Teacher
    teacher_id: "",
    designation: "",
    experience: "",
  });

  const [error, setError] = useState("");

  // =========================================================
  // LOAD DEPARTMENTS
  // =========================================================

  useEffect(() => {
    const loadDepartments = async () => {
      if (role === "admin") return;

      try {
        setLoadingDepartments(true);

        /*
         * Public registration needs department data.
         *
         * Your current /departments GET route is admin-protected,
         * so this request will only work if you later make a
         * public department-list endpoint.
         *
         * For now we attempt the existing endpoint.
         */

        const response = await axios.get(`${API}/public/departments`)

        setDepartments(
            response.data.departments || []
        );

      } catch (err) {
        console.error(
          "DEPARTMENT LOAD ERROR:",
          err
        );

        setDepartments([]);
      } finally {
        setLoadingDepartments(false);
      }
    };

    loadDepartments();
  }, [role]);

  // =========================================================
  // INPUT CHANGE
  // =========================================================

  const handleChange = (event) => {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));

    setError("");
  };

  // =========================================================
  // ROLE CHANGE
  // =========================================================

  const handleRoleChange = (event) => {
    setRole(event.target.value);
    setError("");
  };

  // =========================================================
  // SUBMIT
  // =========================================================

  const handleSubmit = async (event) => {
    event.preventDefault();

    setError("");

    // -------------------------------------------------------
    // Common validation
    // -------------------------------------------------------

    if (!form.full_name.trim()) {
      setError("Full name is required.");
      return;
    }

    if (!form.email.trim()) {
      setError("Email is required.");
      return;
    }

    if (!form.password) {
      setError("Password is required.");
      return;
    }

    if (form.password.length < 6) {
      setError(
        "Password must contain at least 6 characters."
      );
      return;
    }

    // -------------------------------------------------------
    // Student validation
    // -------------------------------------------------------

    if (role === "student") {
      if (!form.usn.trim()) {
        setError("USN is required.");
        return;
      }

      if (!form.department_id) {
        setError("Department is required.");
        return;
      }
    }

    // -------------------------------------------------------
    // Teacher validation
    // -------------------------------------------------------

    if (role === "teacher") {
      if (!form.teacher_id.trim()) {
        setError("Teacher ID is required.");
        return;
      }

      if (!form.department_id) {
        setError("Department is required.");
        return;
      }
    }

    // =======================================================
    // PAYLOAD
    // =======================================================

    const payload = {
      full_name: form.full_name.trim(),
      email: form.email.trim().toLowerCase(),
      password: form.password,
      role,
      phone: form.phone.trim() || null,
    };

    if (role === "student") {
      payload.usn = form.usn.trim();
      payload.department_id = Number(
        form.department_id
      );
      payload.semester = form.semester
        ? Number(form.semester)
        : null;
      payload.section =
        form.section.trim() || null;
      payload.admission_year =
        form.admission_year
          ? Number(form.admission_year)
          : null;
      payload.parent_name =
        form.parent_name.trim() || null;
      payload.parent_phone =
        form.parent_phone.trim() || null;
    }

    if (role === "teacher") {
      payload.teacher_id =
        form.teacher_id.trim();
      payload.department_id = Number(
        form.department_id
      );
      payload.designation =
        form.designation.trim() || null;
      payload.experience =
        form.experience !== ""
          ? Number(form.experience)
          : null;
    }

    if (role === "admin") {
      payload.department_id = null;
    }

    // =======================================================
    // API
    // =======================================================

    try {
      setSubmitting(true);

      const response = await axios.post(
        `${API}/register`,
        payload
      );

      if (!response.data?.success) {
        setError(
          response.data?.message ||
            "Registration failed."
        );
        return;
      }

      toast.success(
        response.data.message ||
          "Registration successful!"
      );

      // Reset form
      setForm({
        full_name: "",
        email: "",
        password: "",
        phone: "",
        usn: "",
        department_id: "",
        semester: "",
        section: "",
        admission_year: "",
        parent_name: "",
        parent_phone: "",
        teacher_id: "",
        designation: "",
        experience: "",
      });

      // Go to login
      setTimeout(() => {
        navigate("/login");
      }, 800);

    } catch (err) {
      console.error(
        "REGISTRATION ERROR:",
        err
      );

      setError(
        err.response?.data?.message ||
          "Unable to complete registration."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Box
      sx={{
        minHeight: "100vh",
        py: 5,
        background:
          "linear-gradient(135deg,#eef7ff 0%,#f7fbff 50%,#e8f8f7 100%)",
      }}
    >
      <Container maxWidth="md">
        <Paper
          elevation={0}
          sx={{
            borderRadius: 5,
            overflow: "hidden",
            border:
              "1px solid rgba(21,101,192,.10)",
            boxShadow:
              "0 25px 70px rgba(21,101,192,.13)",
          }}
        >
          {/* Header */}
          <Box
            sx={{
              p: { xs: 3, md: 5 },
              color: "white",
              background:
                "linear-gradient(135deg,#0D47A1,#1565C0,#00ACC1)",
            }}
          >
            <Stack
              direction="row"
              spacing={2}
              alignItems="center"
            >
              <Box
                sx={{
                  width: 54,
                  height: 54,
                  borderRadius: 3,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  background:
                    "rgba(255,255,255,.15)",
                }}
              >
                <PersonAdd />
              </Box>

              <Box>
                <Typography
                  variant="h4"
                  fontWeight={800}
                >
                  Create Account
                </Typography>

                <Typography
                  sx={{
                    color:
                      "rgba(255,255,255,.82)",
                    mt: 0.5,
                  }}
                >
                  Register for the AI Evaluator
                  platform
                </Typography>
              </Box>
            </Stack>
          </Box>

          <Box
            component="form"
            onSubmit={handleSubmit}
            sx={{ p: { xs: 3, md: 5 } }}
          >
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

            {/* ROLE */}
            <Typography
              variant="h6"
              fontWeight={800}
              sx={{ mb: 2 }}
            >
              Account Type
            </Typography>

            <TextField
              fullWidth
              select
              label="Register As"
              value={role}
              onChange={handleRoleChange}
              sx={{ mb: 4 }}
            >
              <MenuItem value="student">
                <Stack
                  direction="row"
                  spacing={1}
                  alignItems="center"
                >
                  <School fontSize="small" />
                  <span>Student</span>
                </Stack>
              </MenuItem>

              <MenuItem value="teacher">
                <Stack
                  direction="row"
                  spacing={1}
                  alignItems="center"
                >
                  <Badge fontSize="small" />
                  <span>Teacher</span>
                </Stack>
              </MenuItem>

              <MenuItem value="admin">
                <Stack
                  direction="row"
                  spacing={1}
                  alignItems="center"
                >
                  <AdminPanelSettings fontSize="small" />
                  <span>Administrator</span>
                </Stack>
              </MenuItem>
            </TextField>

            <Divider sx={{ mb: 4 }} />

            {/* COMMON */}
            <Typography
              variant="h6"
              fontWeight={800}
              sx={{ mb: 2 }}
            >
              Personal Information
            </Typography>

            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  fullWidth
                  label="Full Name"
                  name="full_name"
                  value={form.full_name}
                  onChange={handleChange}
                  required
                />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  fullWidth
                  label="Email Address"
                  name="email"
                  type="email"
                  value={form.email}
                  onChange={handleChange}
                  required
                />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  fullWidth
                  label="Phone Number"
                  name="phone"
                  value={form.phone}
                  onChange={handleChange}
                />
              </Grid>

              <Grid size={{ xs: 12, md: 6 }}>
                <TextField
                  fullWidth
                  label="Password"
                  name="password"
                  type="password"
                  value={form.password}
                  onChange={handleChange}
                  required
                />
              </Grid>
            </Grid>

            {/* STUDENT */}
            {role === "student" && (
              <>
                <Divider sx={{ my: 4 }} />

                <Typography
                  variant="h6"
                  fontWeight={800}
                  sx={{ mb: 2 }}
                >
                  Student Information
                </Typography>

                <Grid container spacing={2}>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="USN"
                      name="usn"
                      value={form.usn}
                      onChange={handleChange}
                      required
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      select
                      label="Department"
                      name="department_id"
                      value={form.department_id}
                      onChange={handleChange}
                      required
                    >
                      {loadingDepartments ? (
                        <MenuItem disabled>
                          Loading departments...
                        </MenuItem>
                      ) : departments.length ? (
                        departments.map((d) => (
                          <MenuItem
                            key={d.id}
                            value={d.id}
                          >
                            {d.code} - {d.name}
                          </MenuItem>
                        ))
                      ) : (
                        <MenuItem disabled>
                          No departments available
                        </MenuItem>
                      )}
                    </TextField>
                  </Grid>

                  <Grid size={{ xs: 12, md: 4 }}>
                    <TextField
                      fullWidth
                      select
                      label="Semester"
                      name="semester"
                      value={form.semester}
                      onChange={handleChange}
                    >
                      {[1,2,3,4,5,6,7,8].map(
                        (sem) => (
                          <MenuItem
                            key={sem}
                            value={sem}
                          >
                            Semester {sem}
                          </MenuItem>
                        )
                      )}
                    </TextField>
                  </Grid>

                  <Grid size={{ xs: 12, md: 4 }}>
                    <TextField
                      fullWidth
                      label="Section"
                      name="section"
                      value={form.section}
                      onChange={handleChange}
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 4 }}>
                    <TextField
                      fullWidth
                      label="Admission Year"
                      name="admission_year"
                      type="number"
                      value={form.admission_year}
                      onChange={handleChange}
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="Parent Name"
                      name="parent_name"
                      value={form.parent_name}
                      onChange={handleChange}
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="Parent Phone"
                      name="parent_phone"
                      value={form.parent_phone}
                      onChange={handleChange}
                    />
                  </Grid>
                </Grid>
              </>
            )}

            {/* TEACHER */}
            {role === "teacher" && (
              <>
                <Divider sx={{ my: 4 }} />

                <Typography
                  variant="h6"
                  fontWeight={800}
                  sx={{ mb: 2 }}
                >
                  Teacher Information
                </Typography>

                <Grid container spacing={2}>
                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="Teacher ID"
                      name="teacher_id"
                      value={form.teacher_id}
                      onChange={handleChange}
                      required
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      select
                      label="Department"
                      name="department_id"
                      value={form.department_id}
                      onChange={handleChange}
                      required
                    >
                      {departments.map((d) => (
                        <MenuItem
                          key={d.id}
                          value={d.id}
                        >
                          {d.code} - {d.name}
                        </MenuItem>
                      ))}
                    </TextField>
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="Designation"
                      name="designation"
                      value={form.designation}
                      onChange={handleChange}
                    />
                  </Grid>

                  <Grid size={{ xs: 12, md: 6 }}>
                    <TextField
                      fullWidth
                      label="Experience (Years)"
                      name="experience"
                      type="number"
                      value={form.experience}
                      onChange={handleChange}
                    />
                  </Grid>
                </Grid>
              </>
            )}

            {/* ADMIN */}
            {role === "admin" && (
              <Box
                sx={{
                  mt: 4,
                  p: 2,
                  borderRadius: 3,
                  background: "#FFF8E1",
                  border:
                    "1px solid #FFE082",
                }}
              >
                <Typography
                  fontWeight={700}
                  color="#8D6E00"
                >
                  Administrator Account
                </Typography>

                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ mt: 0.5 }}
                >
                  Administrator accounts should
                  normally be created only by an
                  existing administrator.
                </Typography>
              </Box>
            )}

            {/* ACTIONS */}
            <Stack
              direction={{ xs: "column", sm: "row" }}
              spacing={2}
              sx={{ mt: 5 }}
            >
              <Button
                variant="outlined"
                startIcon={<ArrowBack />}
                onClick={() => navigate("/login")}
                sx={{
                  borderRadius: 2,
                  py: 1.3,
                  flex: 1,
                }}
              >
                Back to Login
              </Button>

              <Button
                type="submit"
                variant="contained"
                disabled={submitting}
                startIcon={
                  submitting ? (
                    <CircularProgress
                      size={18}
                      color="inherit"
                    />
                  ) : (
                    <PersonAdd />
                  )
                }
                sx={{
                  borderRadius: 2,
                  py: 1.3,
                  flex: 1,
                }}
              >
                {submitting
                  ? "Creating Account..."
                  : "Create Account"}
              </Button>
            </Stack>
          </Box>
        </Paper>
      </Container>
    </Box>
  );
}