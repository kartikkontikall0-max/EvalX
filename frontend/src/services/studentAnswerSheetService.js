import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
  headers: {
    Authorization: `Bearer ${localStorage.getItem("token")}`,
  },
});

const studentAnswerSheetService = {
  getAnswerSheets: async () => {
    const response = await axios.get(`${API}/student-answer-sheets`, getToken());
    return response.data;
  },

  uploadAnswerSheet: async (formData) => {
    const response = await axios.post(`${API}/student-answer-sheets`, formData, {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`,
        "Content-Type": "multipart/form-data",
      },
    });
    return response.data;
  },

  processOCR: async (id) => {
    const response = await axios.post(`${API}/student-answer-sheets/${id}/ocr`, {}, getToken());
    return response.data;
  },

  processAsync: async (id, options = {}) => {
    const response = await axios.post(`${API}/student-answer-sheets/${id}/process-async`, options, getToken());
    return response.data;
  },

  getJobStatus: async (jobUuid) => {
    const response = await axios.get(`${API}/jobs/${jobUuid}`, getToken());
    return response.data;
  },

  evaluateSheet: async (id) => {
    const response = await axios.post(`${API}/evaluate-sheet/${id}`, {}, getToken());
    return response.data;
  },

  deleteAnswerSheet: async (id) => {
    const response = await axios.delete(`${API}/student-answer-sheets/${id}`, getToken());
    return response.data;
  },

  getTeacherAnswers: async () => {
    const response = await axios.get(`${API}/teacher/dashboard`, getToken());
    return response.data;
  },

  getTeacherWorkspace: async () => {
    const response = await axios.get(`${API}/teacher/evaluation-workspace`, getToken());
    return response.data;
  },

  correctOCRText: async (answerId, correctedText, reEvaluate = true) => {
    const response = await axios.put(
      `${API}/teacher/answers/${answerId}/ocr-correction`,
      { corrected_text: correctedText, re_evaluate: reEvaluate },
      getToken()
    );
    return response.data;
  },

  teacherReview: async (answerId, data) => {
    const response = await axios.put(`${API}/teacher_review/${answerId}`, data, getToken());
    return response.data;
  },

  reviewDiagram: async (diagramId, data) => {
    const response = await axios.put(`${API}/teacher/diagrams/${diagramId}/review`, data, getToken());
    return response.data;
  },

  getAuditLog: async (answerId) => {
    const response = await axios.get(`${API}/teacher/answers/${answerId}/audit-log`, getToken());
    return response.data;
  },

  getEvaluationReports: async () => {
    const response = await axios.get(`${API}/admin/evaluation-reports`, getToken());
    return response.data;
  },
};

export default studentAnswerSheetService;
