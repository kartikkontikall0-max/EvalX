import { Alert, Box, Button, CircularProgress, Grid } from "@mui/material";
import { useCallback, useEffect, useState } from "react";

import StatCard from "./statcard";
import adminService from "../../services/adminservice";

function StatsGrid() {
  const [stats, setStats] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setError("");
      const data = await adminService.getDashboard();
      if (!data || typeof data !== "object") {
        throw new Error("Invalid dashboard summary format received.");
      }

      setStats([
        { id: 1, title: "Total Users", value: data.total_users ?? 0, color: "primary.main" },
        { id: 2, title: "Students", value: data.total_students ?? 0, color: "success.main" },
        { id: 3, title: "Teachers", value: data.total_teachers ?? 0, color: "warning.main" },
        { id: 4, title: "Departments", value: data.total_departments ?? 0, color: "secondary.main" },
        { id: 5, title: "Subjects", value: data.total_subjects ?? 0, color: "info.main" },
        { id: 6, title: "Exams", value: data.total_exams ?? 0, color: "error.main" },
        { id: 7, title: "Questions", value: data.total_questions ?? 0, color: "primary.main" },
        { id: 8, title: "Answers", value: data.total_answers ?? 0, color: "success.main" },
      ]);
    } catch (err) {
      const msg =
        err?.response?.data?.message ||
        err?.response?.data?.error ||
        err?.message ||
        "Failed to load dashboard statistics.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  if (loading) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 4 }}>
        <CircularProgress size={32} />
      </Box>
    );
  }

  if (error) {
    return (
      <Alert
        severity="error"
        sx={{ mb: 2 }}
        action={
          <Button color="inherit" size="small" onClick={loadDashboard}>
            Retry
          </Button>
        }
      >
        {error}
      </Alert>
    );
  }

  return (
    <Grid container spacing={3}>
      {stats.map((item) => (
        <Grid key={item.id} size={{ xs: 12, sm: 6, md: 3 }}>
          <StatCard title={item.title} value={item.value} color={item.color} />
        </Grid>
      ))}
    </Grid>
  );
}

export default StatsGrid;
