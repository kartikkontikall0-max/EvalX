import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
    headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`
    }
});

const teacherService = {

    getTeachers: async () => {
        const response = await axios.get(
            `${API}/teachers`,
            getToken()
        );
        return response.data;
    },

    addTeacher: async (data) => {
        const response = await axios.post(
            `${API}/teachers`,
            data,
            getToken()
        );
        return response.data;
    },

    updateTeacher: async (id, data) => {
        const response = await axios.put(
            `${API}/teachers/${id}`,
            data,
            getToken()
        );
        return response.data;
    },

    deleteTeacher: async (id) => {
        const response = await axios.delete(
            `${API}/teachers/${id}`,
            getToken()
        );
        return response.data;
    }

};

export default teacherService;