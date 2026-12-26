import { createContext, useContext, useState } from "react";
import { authAPI, clearSession, saveSession } from "@/api";

const AuthContext = createContext();

function storedUser() {
	try {
		return localStorage.getItem("access_token")
			? JSON.parse(localStorage.getItem("user"))
			: null;
	} catch {
		clearSession();
		return null;
	}
}

export const AuthProvider = ({ children }) => {
	const [user, setUser] = useState(storedUser);

	const login = async (email, password) => {
		const { data } = await authAPI.login(email, password);
		saveSession(data);
		setUser(data.user);
	};

	// Returns false when the email address must be confirmed first
	const signup = async (email, password, name) => {
		const { data } = await authAPI.signup(email, password, name);
		if (!data.access_token) return false;
		saveSession(data);
		setUser(data.user);
		return true;
	};

	const logout = async () => {
		await authAPI.logout().catch(() => {}); // signed out here either way
		clearSession();
		window.location.href = import.meta.env.BASE_URL; // a full load, so nothing of this user stays
	};

	const renameUser = (name) => {
		const renamed = { ...user, name };
		localStorage.setItem("user", JSON.stringify(renamed));
		setUser(renamed);
	};

	return (
		<AuthContext.Provider value={{ user, login, signup, logout, renameUser }}>
			{children}
		</AuthContext.Provider>
	);
};

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
