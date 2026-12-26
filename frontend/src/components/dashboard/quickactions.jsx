import { Button, Card, CardContent, Stack, Typography } from "@mui/material";
import { useNavigate } from "react-router-dom";

function QuickActions() {
  const navigate = useNavigate();

  return (
    <Card sx={{ mt: 2, borderRadius: 3 }}>
      <CardContent>
        <Typography variant="h6" fontWeight={700} gutterBottom>
          Quick Actions
        </Typography>

        <Stack spacing={1.5}>
          <Button variant="contained" onClick={() => navigate("/admin/departments")}>
            Manage Departments
          </Button>
          <Button variant="contained" onClick={() => navigate("/admin/teachers")}>
            Manage Teachers
          </Button>
          <Button variant="contained" onClick={() => navigate("/admin/exams")}>
            Manage Exams
          </Button>
          <Button variant="outlined" onClick={() => navigate("/admin/question-papers")}>
            Upload Question Papers
          </Button>
          <Button variant="outlined" onClick={() => navigate("/admin/answer-sheets")}>
            Upload Answer Sheets
          </Button>
          <Button variant="outlined" onClick={() => navigate("/admin/evaluation-report")}>
            View Evaluation Reports
          </Button>
        </Stack>
      </CardContent>
    </Card>
  );
}

export default QuickActions;
