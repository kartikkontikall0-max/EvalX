import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
    headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`
    }
});

const subjectService = {

    getSubjects: async () => {
        const response = await axios.get(
            `${API}/subjects`,
            getToken()
        );
        return response.data;
    },

    addSubject: async (data) => {
        const response = await axios.post(
            `${API}/subjects`,
            data,
            getToken()
        );
        return response.data;
    },

    updateSubject: async (id, data) => {
        const response = await axios.put(
            `${API}/subjects/${id}`,
            data,
            getToken()
        );
        return response.data;
    },

    deleteSubject: async (id) => {
        const response = await axios.delete(
            `${API}/subjects/${id}`,
            getToken()
        );
        return response.data;
    }

};

export default subjectService;