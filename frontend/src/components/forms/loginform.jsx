import { Box, Checkbox, FormControlLabel, Link } from "@mui/material";
import { useForm } from "react-hook-form";

import TextInput from "../common/textinput";
import PasswordInput from "../common/passwordinput";
import PrimaryButton from "../common/primarybutton";

import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";

import authService from "../../services/authservice";
import { useAuth } from "../../context/authcontext";

function LoginForm() {
  const {
    register,
    handleSubmit,
  } = useForm();

  const navigate = useNavigate();
  const { login } = useAuth();

  const onSubmit = async (data) => {
    try {
      const response = await authService.login(data);

      console.log("LOGIN RESPONSE:", response);
      console.log("LOGIN USER:", response?.user);
      console.log("LOGIN ROLE:", response?.user?.role);

      if (!response.success) {
        toast.error(response.message || "Login Failed");
        return;
      }

      localStorage.setItem("token", response.token);

      const role = response.user?.role?.toLowerCase();

      console.log("NORMALIZED ROLE:", role);

      login({
        id: response.user?.id,
        full_name: response.user?.full_name,
        name: response.user?.full_name,
        email: response.user?.email,
        role: role,
      });

      toast.success("Login Successful");

      if (role === "admin") {
        navigate("/admin/dashboard");
      } else if (role === "teacher") {
        navigate("/teacher/evaluation");
      } else if (role === "student") {
        navigate("/student/dashboard");
      } else {
        toast.error("Unknown user role: " + response.user?.role);
      }

    } catch (error) {
      console.log("LOGIN ERROR:", error);

      toast.error(
        error.response?.data?.message ||
        "Login Failed"
      );
    }
  };

  return (
    <Box component="form" onSubmit={handleSubmit(onSubmit)}>

      <TextInput
        label="Email Address"
        {...register("email")}
      />

      <PasswordInput
        label="Password"
        {...register("password")}
      />

      <Box
        sx={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <FormControlLabel
          control={<Checkbox />}
          label="Remember Me"
        />

        <Link href="/forgot-password">
          Forgot Password?
        </Link>
      </Box>

      <PrimaryButton type="submit">
        Login
      </PrimaryButton>

      {/* REGISTER LINK */}
      <Box
        sx={{
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          mt: 2,
          gap: 1,
        }}
      >
        <Box component="span">
          Don't have an account?
        </Box>

        <Link
          component="button"
          type="button"
          onClick={() => navigate("/register")}
          sx={{
            border: "none",
            background: "none",
            cursor: "pointer",
            fontWeight: 600,
            textDecoration: "none",
          }}
        >
          Register Now
        </Link>
      </Box>

    </Box>
  );
}

export default LoginForm;