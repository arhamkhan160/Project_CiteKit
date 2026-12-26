import { Navigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

export const ProtectedRoute = ({ children }) =>
	useAuth().user ? children : <Navigate to="/auth/login" replace />;
