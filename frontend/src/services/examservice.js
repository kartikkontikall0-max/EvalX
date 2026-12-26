import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
    headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`
    }
});

const examService = {

    getExams: async () => {
        const response = await axios.get(
            `${API}/exams`,
            getToken()
        );
        return response.data;
    },

    addExam: async (data) => {
        const response = await axios.post(
            `${API}/exams`,
            data,
            getToken()
        );
        return response.data;
    },

    updateExam: async (id, data) => {
        const response = await axios.put(
            `${API}/exams/${id}`,
            data,
            getToken()
        );
        return response.data;
    },

    deleteExam: async (id) => {
        const response = await axios.delete(
            `${API}/exams/${id}`,
            getToken()
        );
        return response.data;
    }

};

export default examService;