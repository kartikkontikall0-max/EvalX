import { Navigate } from "react-router-dom";
import { useAuth } from "../context/authcontext";

function ProtectedRoute({ children, allowedRoles }) {
  const { user } = useAuth();
  const token = localStorage.getItem("token");

  if (!user || !token) {
    return <Navigate to="/login" replace />;
  }

  if (Array.isArray(allowedRoles) && allowedRoles.length > 0) {
    const role = String(user.role || "").toLowerCase();
    if (!allowedRoles.includes(role)) {
      if (role === "admin") return <Navigate to="/admin/dashboard" replace />;
      if (role === "teacher") return <Navigate to="/teacher/evaluation" replace />;
      return <Navigate to="/student/dashboard" replace />;
    }
  }

  return children;
}

export default ProtectedRoute;
