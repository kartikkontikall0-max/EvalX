import axios from "axios";

const API = "http://127.0.0.1:5000";

const getAuthHeaders = () => {
  const token = localStorage.getItem("token");
  return token ? { Authorization: `Bearer ${token}` } : {};
};

const questionPaperService = {
  getQuestionPapers: async () => {
    const response = await axios.get(`${API}/question-papers`, {
      headers: getAuthHeaders(),
    });
    return response.data;
  },

  getExamSubjects: async (examId) => {
    const response = await axios.get(`${API}/exams/${examId}/subjects`, {
      headers: getAuthHeaders(),
    });
    return response.data;
  },

  uploadQuestionPaper: async (formData) => {
    // Do NOT set Content-Type manually so Axios/browser sets multipart boundary automatically
    const response = await axios.post(`${API}/question-papers`, formData, {
      headers: getAuthHeaders(),
    });
    return response.data;
  },

  deleteQuestionPaper: async (id) => {
    const response = await axios.delete(`${API}/question-papers/${id}`, {
      headers: getAuthHeaders(),
    });
    return response.data;
  },

  openProtectedFile: async (relativePath) => {
    const clean = String(relativePath || "").replace(/^\/+/, "");
    const response = await axios.get(`${API}/files/${clean}`, {
      headers: getAuthHeaders(),
      responseType: "blob",
    });
    const url = window.URL.createObjectURL(response.data);
    window.open(url, "_blank", "noopener,noreferrer");
    setTimeout(() => window.URL.revokeObjectURL(url), 60000);
  },
};

export default questionPaperService;
