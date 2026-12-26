import React from "react";
import ReactDOM from "react-dom/client";

import { ThemeProvider } from "@mui/material/styles";
import CssBaseline from "@mui/material/CssBaseline";

import App from "./App";
import theme from "./styles/theme";

import { AuthProvider } from "./context/authcontext";

import "react-toastify/dist/ReactToastify.css";
import "./styles/global.css";
import { ToastContainer } from "react-toastify";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <AuthProvider>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        <App />

        <ToastContainer
          position="top-right"
          autoClose={3000}
        />
      </ThemeProvider>
    </AuthProvider>
  </React.StrictMode>
);