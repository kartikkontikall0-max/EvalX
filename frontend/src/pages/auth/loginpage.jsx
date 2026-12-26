import {
  Box,
  Paper,
  Grid,
  Container,
  Typography,
  Stack,
  Divider,
} from "@mui/material";

import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import PsychologyIcon from "@mui/icons-material/Psychology";
import FactCheckIcon from "@mui/icons-material/FactCheck";
import SecurityIcon from "@mui/icons-material/Security";

import Logo from "../../components/common/logo";
import PageTitle from "../../components/common/pagetitle";
import LoginForm from "../../components/forms/loginform";

function LoginPage() {

  return (
    <Box
      sx={{
        minHeight: "100vh",
        background:
          "linear-gradient(135deg, #eef7ff 0%, #f7fbff 45%, #e8f8f7 100%)",
        display: "flex",
        alignItems: "center",
        py: 4,
      }}
    >

      <Container maxWidth="lg">

        <Paper
          elevation={0}
          sx={{
            width: "100%",
            minHeight: 620,
            borderRadius: 5,
            overflow: "hidden",
            border: "1px solid rgba(21,101,192,0.10)",
            boxShadow:
              "0 25px 70px rgba(21,101,192,0.15)",
          }}
        >

          <Grid container sx={{ minHeight: 620 }}>

            {/* =================================================
                LEFT SIDE
            ================================================= */}

            <Grid
              size={{ xs: 12, md: 6 }}
              sx={{
                position: "relative",
                overflow: "hidden",
                background:
                  "linear-gradient(145deg, #0D47A1 0%, #1565C0 45%, #00ACC1 100%)",
                color: "#fff",
                p: {
                  xs: 4,
                  md: 6,
                },
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
              }}
            >

              {/* Decorative circles */}

              <Box
                sx={{
                  position: "absolute",
                  width: 280,
                  height: 280,
                  borderRadius: "50%",
                  background:
                    "rgba(255,255,255,0.08)",
                  top: -100,
                  right: -100,
                }}
              />

              <Box
                sx={{
                  position: "absolute",
                  width: 220,
                  height: 220,
                  borderRadius: "50%",
                  background:
                    "rgba(255,255,255,0.06)",
                  bottom: -80,
                  left: -80,
                }}
              />

              <Box sx={{ position: "relative", zIndex: 1 }}>

                {/* Logo */}

                <Box
                  sx={{
                    mb: 4,
                    "& img": {
                      maxWidth: 180,
                    },
                  }}
                >
                  <Logo />
                </Box>

                {/* AI badge */}

                <Box
                  sx={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 1,
                    px: 2,
                    py: 1,
                    borderRadius: 10,
                    background:
                      "rgba(255,255,255,0.14)",
                    border:
                      "1px solid rgba(255,255,255,0.18)",
                    mb: 2,
                  }}
                >

                  <AutoAwesomeIcon
                    sx={{ fontSize: 18 }}
                  />

                  <Typography
                    variant="body2"
                    fontWeight={600}
                  >
                    AI Powered Evaluation
                  </Typography>

                </Box>

                {/* Heading */}

                <Typography
                  variant="h2"
                  fontWeight={800}
                  sx={{
                    fontSize: {
                      xs: "2.3rem",
                      md: "3.1rem",
                    },
                    lineHeight: 1.1,
                    mb: 2,
                  }}
                >
                  Smart Evaluation.
                  <br />
                  Better Results.
                </Typography>

                <Typography
                  sx={{
                    fontSize: "1.05rem",
                    lineHeight: 1.7,
                    maxWidth: 470,
                    color:
                      "rgba(255,255,255,0.86)",
                    mb: 4,
                  }}
                >
                  A modern AI-powered platform for
                  managing examinations, evaluating
                  answer sheets, and delivering
                  accurate academic results.
                </Typography>

                {/* Features */}

                <Stack spacing={2.2}>

                  <Feature
                    icon={<PsychologyIcon />}
                    title="AI Answer Evaluation"
                    text="Intelligent analysis of student answers."
                  />

                  <Feature
                    icon={<FactCheckIcon />}
                    title="Smart Examination"
                    text="Manage exams, subjects and question papers."
                  />

                  <Feature
                    icon={<SecurityIcon />}
                    title="Secure & Role Based"
                    text="Separate access for Admin, Teacher and Student."
                  />

                </Stack>

              </Box>

            </Grid>

            {/* =================================================
                RIGHT SIDE
            ================================================= */}

            <Grid
              size={{ xs: 12, md: 6 }}
              sx={{
                p: {
                  xs: 4,
                  sm: 6,
                  md: 7,
                },
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
                background: "#fff",
              }}
            >

              <Box
                sx={{
                  width: "100%",
                  maxWidth: 440,
                  mx: "auto",
                }}
              >

                {/* Welcome */}

                <Typography
                  variant="overline"
                  sx={{
                    color: "#1565C0",
                    fontWeight: 700,
                    letterSpacing: 1.5,
                  }}
                >
                  SECURE PORTAL
                </Typography>

                <Typography
                  variant="h3"
                  fontWeight={800}
                  sx={{
                    mt: 0.5,
                    mb: 1,
                    color: "#172B4D",
                  }}
                >
                  Welcome Back
                </Typography>

                <Typography
                  color="text.secondary"
                  sx={{
                    mb: 4,
                    fontSize: "1rem",
                  }}
                >
                  Sign in to access your examination
                  dashboard.
                </Typography>

                {/* Login form */}

                <LoginForm />

                {/* Divider */}

                <Divider sx={{ my: 4 }}>
                  <Typography
                    variant="caption"
                    color="text.secondary"
                  >
                    AI EVALUATOR
                  </Typography>
                </Divider>

                {/* Security message */}

                <Box
                  sx={{
                    display: "flex",
                    alignItems: "center",
                    gap: 1.5,
                    p: 2,
                    borderRadius: 3,
                    background: "#F5F9FF",
                    border:
                      "1px solid #E3EEFA",
                  }}
                >

                  <SecurityIcon
                    sx={{
                      color: "#1565C0",
                    }}
                  />

                  <Typography
                    variant="body2"
                    color="text.secondary"
                  >
                    Your account is protected with
                    secure role-based authentication.
                  </Typography>

                </Box>

              </Box>

            </Grid>

          </Grid>

        </Paper>

      </Container>

    </Box>
  );
}


/* =============================================================
   FEATURE COMPONENT
============================================================= */

function Feature({
  icon,
  title,
  text,
}) {

  return (

    <Box
      sx={{
        display: "flex",
        alignItems: "center",
        gap: 2,
      }}
    >

      <Box
        sx={{
          width: 44,
          height: 44,
          borderRadius: 2.5,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          background:
            "rgba(255,255,255,0.14)",
          border:
            "1px solid rgba(255,255,255,0.16)",
        }}
      >
        {icon}
      </Box>

      <Box>

        <Typography
          fontWeight={700}
        >
          {title}
        </Typography>

        <Typography
          variant="body2"
          sx={{
            color:
              "rgba(255,255,255,0.72)",
          }}
        >
          {text}
        </Typography>

      </Box>

    </Box>

  );
}

export default LoginPage;