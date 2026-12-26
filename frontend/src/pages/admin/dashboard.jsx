import { Grid, Box } from "@mui/material";

import DashboardHeader from "../../components/dashboard/dashboardheader";
import StatsGrid from "../../components/dashboard/statsgrid";
import RecentActivity from "../../components/dashboard/recentactivity";
import QuickActions from "../../components/dashboard/quickactions";

function Dashboard() {
  return (
    <Box
      sx={{
        width: "100%",
        minHeight: "100%",
        p: 2,
        boxSizing: "border-box",
      }}
    >
      <DashboardHeader />

      <StatsGrid />

      <Grid container spacing={2} sx={{ mt: 1 }}>
        <Grid size={{ xs: 12, md: 8 }}>
          <RecentActivity />
        </Grid>

        <Grid size={{ xs: 12, md: 4 }}>
          <QuickActions />
        </Grid>
      </Grid>
    </Box>
  );
}

export default Dashboard;