import { Box, Card, CardContent, Chip, Stack, Typography } from "@mui/material";
import AdminPanelSettingsIcon from "@mui/icons-material/AdminPanelSettings";
import { useAuth } from "../../context/authcontext";

function DashboardHeader() {
  const { user } = useAuth();
  const displayName = user?.full_name || user?.name || "Administrator";

  return (
    <Card
      elevation={0}
      sx={{
        mb: 3,
        borderRadius: 3,
        background: "linear-gradient(135deg, #1E1B4B 0%, #3730A3 55%, #4F46E5 100%)",
        color: "#fff",
      }}
    >
      <CardContent sx={{ p: { xs: 2.5, md: 3.5 } }}>
        <Stack
          direction={{ xs: "column", sm: "row" }}
          spacing={2}
          alignItems={{ xs: "flex-start", sm: "center" }}
          justifyContent="space-between"
        >
          <Box>
            <Typography variant="overline" sx={{ opacity: 0.8, letterSpacing: 1.5 }}>
              ADMINISTRATION PORTAL
            </Typography>
            <Typography variant="h4" fontWeight={800}>
              Welcome back, {displayName}
            </Typography>
            <Typography variant="body2" sx={{ mt: 0.5, opacity: 0.85 }}>
              Manage departments, faculty, students, question papers, and AI evaluation workflows.
            </Typography>
          </Box>
          <Chip
            icon={<AdminPanelSettingsIcon sx={{ color: "#fff !important" }} />}
            label="Admin Active"
            sx={{ bgcolor: "rgba(255,255,255,0.16)", color: "#fff", fontWeight: 700 }}
          />
        </Stack>
      </CardContent>
    </Card>
  );
}

export default DashboardHeader;
