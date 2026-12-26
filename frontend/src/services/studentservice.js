import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
    headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`
    }
});

const studentService = {

    getStudents: async () => {
        const response = await axios.get(
            `${API}/students`,
            getToken()
        );
        return response.data;
    },

    addStudent: async (data) => {
        const response = await axios.post(
            `${API}/students`,
            data,
            getToken()
        );
        return response.data;
    },

    updateStudent: async (id, data) => {
        const response = await axios.put(
            `${API}/students/${id}`,
            data,
            getToken()
        );
        return response.data;
    },

    deleteStudent: async (id) => {
        const response = await axios.delete(
            `${API}/students/${id}`,
            getToken()
        );
        return response.data;
    }

};

export default studentService;