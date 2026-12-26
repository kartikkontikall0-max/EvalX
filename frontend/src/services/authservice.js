import axios from "axios";

const API = "http://127.0.0.1:5000";

const authService = {

    login: async (data) => {

        const response = await axios.post(
            `${API}/login`,
            data
        );

        return response.data;
    },

    logout: async () => {
        localStorage.removeItem("token");
        localStorage.removeItem("user");
    },

    forgotPassword: async (email) => {
        return axios.post(`${API}/forgot-password`, {
            email,
        });
    },

    verifyOTP: async (data) => {
        return axios.post(`${API}/verify-otp`, data);
    },

    resetPassword: async (data) => {
        return axios.post(`${API}/reset-password`, data);
    },

};

export default authService;