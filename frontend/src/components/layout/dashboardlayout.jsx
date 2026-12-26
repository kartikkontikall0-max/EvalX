import { useState } from "react";
import { Box, useMediaQuery, useTheme } from "@mui/material";
import { Outlet } from "react-router-dom";
import Sidebar from "./sidebar";
import Navbar from "./navbar";
import ErrorBoundary from "../common/ErrorBoundary";

function DashboardLayout() {
  const theme = useTheme();
  const mobile = useMediaQuery(theme.breakpoints.down("md"));
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", width: "100%", maxWidth: "100%", overflowX: "clip", bgcolor: "background.default" }}>
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} mobile={mobile} />
      <Box sx={{ flex: 1, minWidth: 0, width: "100%", maxWidth: "100%", display: "flex", flexDirection: "column" }}>
        <Navbar onMenu={() => setMobileOpen(true)} mobile={mobile} />
        <Box
          component="main"
          sx={{
            flex: 1,
            width: "100%",
            maxWidth: "100%",
            minWidth: 0,
            p: { xs: 1.5, sm: 2, lg: 2.5 },
            overflowX: "clip",
            boxSizing: "border-box",
          }}
        >
          <ErrorBoundary>
            <Outlet />
          </ErrorBoundary>
        </Box>
      </Box>
    </Box>
  );
}

export default DashboardLayout;
