import { Box, Typography, List, ListItemButton, ListItemIcon, ListItemText, Divider, Avatar, Drawer } from "@mui/material";
import { NavLink } from "react-router-dom";
import { Dashboard, Business, Groups, School, MenuBook, EventNote, Description, FactCheck, RateReview, Assessment, Logout } from "@mui/icons-material";
import { useAuth } from "../../context/authcontext";
import colors from "../../styles/colors";

const adminMenuItems = [
  ["Dashboard", "/admin/dashboard", Dashboard],
  ["Departments", "/admin/departments", Business],
  ["Teachers", "/admin/teachers", Groups],
  ["Students", "/admin/students", School],
  ["Subjects", "/admin/subjects", MenuBook],
  ["Exams", "/admin/exams", EventNote],
  ["Question Papers", "/admin/question-papers", Description],
  ["Answer Sheets", "/admin/answer-sheets", FactCheck],
  ["Evaluation Report", "/admin/evaluation-report", Assessment],
];
const teacherMenuItems = [
  ["Evaluation", "/teacher/evaluation", FactCheck],
  ["Revaluation", "/teacher/revaluation", RateReview],
];
const studentMenuItems = [
  ["Dashboard", "/student/dashboard", Dashboard],
  ["My Exams", "/student/exams", EventNote],
  ["My Results", "/student/results", Assessment],
  ["Revaluation", "/student/revaluation", RateReview],
];

function SidebarContent({ onNavigate }) {
  const { user, logout } = useAuth();
  const role = user?.role?.toLowerCase();
  const items = role === "admin" ? adminMenuItems : role === "teacher" ? teacherMenuItems : studentMenuItems;
  const roleLabel = role ? role.charAt(0).toUpperCase() + role.slice(1) : "User";

  return (
    <Box sx={{ height: "100%", display: "flex", flexDirection: "column", color: "#fff", p: 2.25 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, px: 1, py: 1.25, mb: 1 }}>
        <Avatar sx={{ width: 40, height: 40, bgcolor: "#4F46E5", fontWeight: 800, fontSize: 15 }}>EX</Avatar>
        <Box>
          <Typography fontWeight={800} lineHeight={1.15}>EvalX</Typography>
          <Typography variant="caption" sx={{ color: "#94A3B8" }}>AI Answer Evaluation</Typography>
        </Box>
      </Box>
      <Divider sx={{ borderColor: "rgba(255,255,255,0.08)", mb: 2 }} />
      <Typography variant="overline" sx={{ color: "#94A3B8", px: 1.5, mb: 0.75, letterSpacing: 1.2, fontSize: 11 }}>
        Workspace
      </Typography>
      <List disablePadding sx={{ flex: 1 }}>
        {items.map(([text, path, Icon]) => (
          <ListItemButton
            key={path}
            component={NavLink}
            to={path}
            onClick={onNavigate}
            sx={{
              color: "#CBD5E1",
              borderRadius: 2,
              mb: 0.6,
              minHeight: 44,
              px: 1.5,
              "&:hover": { bgcolor: colors.sidebarHover, color: "#fff" },
              "&.active": {
                bgcolor: "#4F46E5",
                color: "#fff",
              },
              "&.active .MuiListItemIcon-root": { color: "#fff" },
            }}
          >
            <ListItemIcon sx={{ minWidth: 36, color: "#94A3B8" }}>
              <Icon fontSize="small" />
            </ListItemIcon>
            <ListItemText
              primary={text}
              primaryTypographyProps={{ fontSize: 14, fontWeight: 600 }}
            />
          </ListItemButton>
        ))}
      </List>
      <Box sx={{ mt: 2, p: 1.5, borderRadius: 2.5, bgcolor: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.08)" }}>
        <Typography variant="caption" sx={{ color: "#94A3B8" }}>Signed in as</Typography>
        <Typography fontWeight={700} noWrap>{user?.full_name || user?.name || "User"}</Typography>
        <Typography variant="caption" sx={{ color: "#94A3B8" }}>{roleLabel}</Typography>
        <ListItemButton
          onClick={logout}
          sx={{ px: 0.5, py: 0.5, mt: 1, minHeight: 34, color: "#FDA4AF", borderRadius: 1.5 }}
        >
          <ListItemIcon sx={{ minWidth: 28, color: "inherit" }}>
            <Logout fontSize="small" />
          </ListItemIcon>
          <ListItemText
            primary="Sign out"
            primaryTypographyProps={{ fontSize: 13, fontWeight: 600 }}
          />
        </ListItemButton>
      </Box>
    </Box>
  );
}

export default function Sidebar({ mobileOpen, onClose, mobile }) {
  if (mobile) return <Drawer open={mobileOpen} onClose={onClose} PaperProps={{ sx: { width: { xs: 260, sm: 280 }, maxWidth: "85vw", bgcolor: colors.sidebar, color: "#fff" } }}><SidebarContent onNavigate={onClose} /></Drawer>;
  return <Box component="aside" sx={{ width: { md: 230, lg: 250, xl: 260 }, minWidth: { md: 230, lg: 250, xl: 260 }, minHeight: "100vh", bgcolor: colors.sidebar, position: "sticky", top: 0, height: "100vh", flexShrink: 0, overflowY: "auto" }}><SidebarContent /></Box>;
}
