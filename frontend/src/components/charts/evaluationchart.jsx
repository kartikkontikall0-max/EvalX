import { Paper, Typography } from "@mui/material";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";

function EvaluationChart({ reports = [] }) {
  const chartData = reports.slice(0, 12).map((r) => ({
    label: `${r.student_name?.split(" ")[0] || "Student"} (${r.subject_code || r.subject_name?.slice(0, 6) || ""})`,
    AI: Number(r.total_ai_marks || 0),
    Final: Number(r.total_final_marks || 0),
    Max: Number(r.total_max_marks || 0),
  }));

  if (!chartData.length) {
    return null;
  }

  return (
    <Paper sx={{ p: 3, mb: 3, borderRadius: 2 }}>
      <Typography variant="h6" fontWeight="bold" sx={{ mb: 2 }}>
        AI vs. Final Marks Overview
      </Typography>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="label" tick={{ fontSize: 11 }} />
          <YAxis />
          <Tooltip />
          <Legend />
          <Bar dataKey="AI" fill="#6366F1" radius={[4, 4, 0, 0]} />
          <Bar dataKey="Final" fill="#16A34A" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Paper>
  );
}

export default EvaluationChart;
