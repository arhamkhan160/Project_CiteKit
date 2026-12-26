import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

export function ProtectedRoute({ children }) {
	const { user } = useAuth();
	const from = useLocation();
	return user ? (
		children
	) : (
		<Navigate to="/auth/login" replace state={{ from }} />
	);
}

// Log in and sign up. Once signed in, on to the page that was asked for.
export function GuestRoute({ children }) {
	const { user } = useAuth();
	const { state } = useLocation();
	return user ? <Navigate to={state?.from ?? "/dashboard"} replace /> : children;
}
