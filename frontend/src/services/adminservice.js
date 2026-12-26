import axios from "axios";

const API = "http://127.0.0.1:5000";

const adminService = {

    getDashboard: async () => {
        const token = localStorage.getItem("token");

        const response = await axios.get(
            `${API}/admin/dashboard`,
            {
                headers: {
                    Authorization: `Bearer ${token}`,
                },
            }
        );

        return response.data;
    },

    getRecentActivity: async () => {

        const token = localStorage.getItem("token");

        const response = await axios.get(
            `${API}/admin/recent_activity`,
            {
                headers: {
                    Authorization: `Bearer ${token}`,
                },
            }
        );

        return response.data;
    }

};

export default adminService;