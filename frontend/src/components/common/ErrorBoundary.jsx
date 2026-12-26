import React from "react";
import { Alert, Box, Button, Card, CardContent, Stack, Typography } from "@mui/material";

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || "An unexpected rendering error occurred.",
    };
  }

  componentDidCatch(error, info) {
    console.error("UI ErrorBoundary caught error:", error, info);
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: "" });
    window.location.reload();
  };

  handleGoLogin = () => {
    this.setState({ hasError: false, errorMessage: "" });
    window.location.assign("/login");
  };

  render() {
    if (this.state.hasError) {
      return (
        <Box
          sx={{
            minHeight: "60vh",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            p: 3,
          }}
        >
          <Card sx={{ maxWidth: 520, width: "100%", borderRadius: 3, boxShadow: 4 }}>
            <CardContent sx={{ p: 4 }}>
              <Stack spacing={2} alignItems="flex-start">
                <Alert severity="error" sx={{ width: "100%" }}>
                  Unable to render this view
                </Alert>
                <Typography variant="body2" color="text.secondary">
                  {this.state.errorMessage}
                </Typography>
                <Stack direction="row" spacing={1.5} pt={1}>
                  <Button variant="contained" onClick={this.handleReset}>
                    Reload Page
                  </Button>
                  <Button variant="outlined" onClick={this.handleGoLogin}>
                    Back to Login
                  </Button>
                </Stack>
              </Stack>
            </CardContent>
          </Card>
        </Box>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
