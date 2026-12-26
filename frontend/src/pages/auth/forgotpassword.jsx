import { useState } from "react";
import {
  Typography,
  Container,
  TextField,
  Button,
  Box,
} from "@mui/material";
import { toast } from "react-toastify";
import axios from "axios";
import { useNavigate } from "react-router-dom";

function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);

  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!email.trim()) {
      toast.error("Please enter your email");
      return;
    }

    try {
      setLoading(true);

      const response = await axios.post(
        "http://127.0.0.1:5000/forgot-password",
        {
          email: email.trim().toLowerCase(),
        }
      );

      if (response.data.success) {
        toast.success(
          response.data.message || "OTP sent successfully"
        );

        navigate("/otpverification", {
          state: {
            email: email.trim().toLowerCase(),
          },
        });
      } else {
        toast.error(
          response.data.message || "Unable to send OTP"
        );
      }
    } catch (error) {
      console.error("FORGOT PASSWORD ERROR:", error);

      toast.error(
        error.response?.data?.message ||
          "Unable to process forgot password"
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Container maxWidth="sm" sx={{ mt: 10 }}>
      <Box
        component="form"
        onSubmit={handleSubmit}
        sx={{
          p: 4,
          borderRadius: 2,
          boxShadow: 3,
        }}
      >
        <Typography
          variant="h4"
          fontWeight="bold"
          gutterBottom
        >
          Forgot Password
        </Typography>

        <Typography
          variant="body1"
          sx={{ mb: 3 }}
        >
          Enter your registered email address to receive
          an OTP.
        </Typography>

        <TextField
          fullWidth
          label="Email Address"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          sx={{ mb: 3 }}
        />

        <Button
          fullWidth
          type="submit"
          variant="contained"
          disabled={loading}
        >
          {loading ? "Sending..." : "Send OTP"}
        </Button>

        <Button
          fullWidth
          sx={{ mt: 1 }}
          onClick={() => navigate("/login")}
        >
          Back to Login
        </Button>
      </Box>
    </Container>
  );
}

export default ForgotPassword;