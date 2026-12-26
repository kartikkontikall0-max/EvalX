import axios from "axios";

const API = "http://127.0.0.1:5000";

const getToken = () => ({
    headers: {
        Authorization: `Bearer ${localStorage.getItem("token")}`
    }
});

const departmentService = {

    getDepartments: async () => {
        const response = await axios.get(
            `${API}/departments`,
            getToken()
        );
        return response.data;
    },

    addDepartment: async (data) => {
        const response = await axios.post(
            `${API}/departments`,
            data,
            getToken()
        );
        return response.data;
    },

    updateDepartment: async (id, data) => {
        const response = await axios.put(
            `${API}/departments/${id}`,
            data,
            getToken()
        );
        return response.data;
    },

    deleteDepartment: async (id) => {
        const response = await axios.delete(
            `${API}/departments/${id}`,
            getToken()
        );
        return response.data;
    }

};

export default departmentService;