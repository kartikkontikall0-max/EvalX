import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";

// Layouts
import AuthLayout from "../layouts/authlayout";
import DashboardLayout from "../components/layout/dashboardlayout";

// Authentication
import RegisterPage from "../pages/auth/RegisterPage";
import LoginPage from "../pages/auth/loginpage";
import ForgotPassword from "../pages/auth/forgotpassword";
import OTPVerification from "../pages/auth/otpverification";
import ResetPassword from "../pages/auth/resetpassword";

// Admin
import Dashboard from "../pages/admin/dashboard";
import TeacherRevaluation from "../pages/teacher/TeacherRevaluation";
import TeacherRevaluationDetails from "../pages/teacher/TeacherRevaluationDetails";
import StudentDashboard from "../pages/student/StudentDashboard";
import StudentExams from "../pages/student/StudentExams";
import StudentResults from "../pages/student/StudentResults";
import StudentRevaluation from "../pages/student/StudentRevaluation";

// Protected Route
import ProtectedRoute from "./protectedroute";

import Departments from "../pages/admin/departments";
import Teachers from "../pages/admin/teachers";
import Students from "../pages/admin/students";
import Subjects from "../pages/admin/subjects";
import Exams from "../pages/admin/exams";
import ExamDetails from "../pages/admin/ExamDetails";
import AddExamSubject from "../pages/admin/AddExamSubject";
import QuestionPapers from "../pages/admin/QuestionPapers";
import AnswerSheets from "../pages/admin/AnswerSheets";
import EvaluationReport from "../pages/admin/EvaluationReport";
import TeacherEvaluation from "../pages/teacher/TeacherEvaluation";

function HomePage() {
  return <Navigate to="/login" replace />;
}

function AppRoutes() {
  return (
    <BrowserRouter>
      <Routes>

        <Route path="/" element={<HomePage />} />

        {/* Authentication */}
        <Route element={<AuthLayout />}>
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/otp" element={<OTPVerification />} />
          <Route path="/reset-password" element={<ResetPassword />} />
        </Route>

        {/* Admin */}
        <Route
  path="/admin"
  element={
    <ProtectedRoute allowedRoles={["admin"]}>
      <DashboardLayout />
    </ProtectedRoute>
  }
>
  <Route index element={<Navigate to="dashboard" replace />} />
  <Route path="dashboard" element={<Dashboard />} />
  <Route path="departments" element={<Departments />} />
  <Route path="teachers" element={<Teachers />} />
  <Route path="students" element={<Students />} />
  <Route path="subjects" element={<Subjects />} />
  <Route path="exams" element={<Exams />} />
  <Route path="exams/details" element={<ExamDetails />}/>
  <Route path="exams/add-subject" element={<AddExamSubject />}/>
  <Route path="question-papers" element={<QuestionPapers />} />
  <Route path="answer-sheets" element={<AnswerSheets />} />
  <Route path="evaluation-report" element={<EvaluationReport />} />
</Route>


{/* Teacher */}
<Route
  path="/teacher"
  element={
    <ProtectedRoute allowedRoles={["teacher"]}>
      <DashboardLayout />
    </ProtectedRoute>
  }
>
  <Route index element={<Navigate to="evaluation" replace />} />
  <Route path="dashboard" element={<Navigate to="evaluation" replace />} />
  <Route
    path="evaluation"
    element={<TeacherEvaluation />}
  />

  <Route
    path="revaluation"
    element={<TeacherRevaluation />}
  />

  <Route
    path="revaluation/:requestId"
    element={<TeacherRevaluationDetails />}
  />
</Route>

<Route
  path="/student"
  element={
    <ProtectedRoute allowedRoles={["student"]}>
      <DashboardLayout />
    </ProtectedRoute>
  }
>
  <Route index element={<Navigate to="dashboard" replace />} />
  <Route
    path="dashboard"
    element={<StudentDashboard />}
  />

  <Route
    path="exams"
    element={<StudentExams />}
  />

  <Route
    path="results"
    element={<StudentResults />}
  />

  <Route
    path="revaluation"
    element={<StudentRevaluation />}
  />
</Route>

        <Route path="*" element={<Navigate to="/" replace />} />

      </Routes>

      
    </BrowserRouter>
  );
}

export default AppRoutes;