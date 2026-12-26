import { AppBar, Toolbar, Typography, IconButton, Box, Avatar, Chip } from "@mui/material";
import { Menu, NotificationsNone, AutoAwesome } from "@mui/icons-material";
import { useLocation } from "react-router-dom";
import { useAuth } from "../../context/authcontext";

const titles = {
  "/admin/dashboard": "Admin Dashboard", "/admin/departments": "Departments", "/admin/teachers": "Teachers", "/admin/students": "Students", "/admin/subjects": "Subjects", "/admin/exams": "Examinations", "/admin/question-papers": "Question Papers", "/admin/answer-sheets": "Answer Sheets", "/admin/evaluation-report": "Evaluation Report",
  "/teacher/evaluation": "Answer Evaluation", "/teacher/revaluation": "Revaluation Requests", "/student/dashboard": "Student Dashboard", "/student/exams": "My Exams", "/student/results": "My Results", "/student/revaluation": "My Revaluation",
};

export default function Navbar({ onMenu, mobile }) {
  const { user } = useAuth();
  const location = useLocation();
  const title = Object.entries(titles).find(([path]) => location.pathname === path || location.pathname.startsWith(path + "/"))?.[1] || "AI Evaluator";
  return <AppBar position="sticky" color="inherit" elevation={0} sx={{ bgcolor: "rgba(255,255,255,.9)", backdropFilter: "blur(14px)", borderBottom: "1px solid", borderColor: "divider", zIndex: 1100 }}>
    <Toolbar sx={{ minHeight: "72px !important", gap: 1.5 }}>
      {mobile && <IconButton onClick={onMenu} sx={{ mr: .5 }}><Menu /></IconButton>}
      <Box sx={{ flex: 1, minWidth: 0 }}><Typography variant="h6" fontWeight={800} noWrap>{title}</Typography><Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>Manage your academic workflow with AI-powered evaluation</Typography></Box>
      <Chip icon={<AutoAwesome sx={{ "&.MuiChip-icon": { color: "#6366F1" } }} />} label="AI Powered" size="small" sx={{ display: { xs: "none", sm: "flex" }, bgcolor: "#EEF2FF", color: "#4338CA", border: 0 }} />
      <IconButton sx={{ bgcolor: "#F2F4F7", ml: .5 }}><NotificationsNone fontSize="small" /></IconButton>
      <Avatar sx={{ width: 38, height: 38, ml: .5, bgcolor: "#4F46E5", fontSize: 14, fontWeight: 800 }}>{(user?.full_name || user?.name || "U").slice(0,1).toUpperCase()}</Avatar>
    </Toolbar>
  </AppBar>;
}
