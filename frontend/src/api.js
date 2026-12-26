import axios from "axios";

const api = axios.create({
	baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
});

export function saveSession({ access_token, refresh_token, user }) {
	localStorage.setItem("access_token", access_token);
	localStorage.setItem("refresh_token", refresh_token);
	if (user) localStorage.setItem("user", JSON.stringify(user));
}

export function clearSession() {
	["access_token", "refresh_token", "user"].forEach((key) =>
		localStorage.removeItem(key),
	);
}

// The message to show for a failed request
export function errorMessage(error, fallback) {
	const detail = error.response?.data?.detail;
	if (typeof detail === "string") return detail;
	return error.response
		? fallback
		: "Could not reach the CiteKit server. Check your connection and try again.";
}

api.interceptors.request.use((config) => {
	const token = localStorage.getItem("access_token");
	if (token && !config.headers.Authorization) {
		config.headers.Authorization = `Bearer ${token}`;
	}
	return config;
});

// Requests that expire together share one refresh
let refreshing = null;

function refreshSession() {
	refreshing ??= api
		.post("/auth/refresh", {
			refresh_token: localStorage.getItem("refresh_token"),
		})
		.then(({ data }) => {
			saveSession(data);
			return data.access_token;
		})
		.finally(() => {
			refreshing = null;
		});
	return refreshing;
}

api.interceptors.response.use(
	(response) => response,
	async (error) => {
		const request = error.config;
		if (
			error.response?.status !== 401 ||
			request._retry ||
			request.url.startsWith("/auth/") ||
			!localStorage.getItem("refresh_token")
		) {
			return Promise.reject(error);
		}

		request._retry = true;
		try {
			request.headers.Authorization = `Bearer ${await refreshSession()}`;
		} catch (refreshError) {
			// Keep the session when the server is only unreachable or busy
			if (refreshError.response?.status === 401) {
				clearSession();
				window.location.href = `${import.meta.env.BASE_URL}auth/login`;
			}
			return Promise.reject(error);
		}
		return api(request);
	},
);

export const authAPI = {
	signup: (email, password, name) =>
		api.post("/auth/signup", { email, password, name }),
	login: (email, password) => api.post("/auth/login", { email, password }),
	logout: () => api.post("/auth/logout"),
	resetPassword: (email) => api.post("/auth/reset-password", { email }),
	resendConfirmation: (email) =>
		api.post("/auth/resend-confirmation", { email }),
	// `token` comes from the emailed reset link
	updatePassword: (password, token) =>
		api.post(
			"/auth/update-password",
			{ password },
			{ headers: { Authorization: `Bearer ${token}` } },
		),
};

export default api;
