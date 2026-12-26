import { lazy, Suspense, useEffect } from "react";
import { Route, Routes, useLocation } from "react-router-dom";
import api from "./api";
import { GuestRoute, ProtectedRoute } from "./components/ProtectedRoute";
import LandingPage from "./pages/landing/LandingPage";
import {
	ForgotPasswordPage,
	LoginPage,
	NotFoundPage,
	ResetPasswordPage,
	SignupPage,
} from "./pages/auth/AuthPages";

const loadDashboard = () => import("./pages/workspace/Dashboard");
const loadWorkstation = () => import("./pages/workspace/Workstation");
const Dashboard = lazy(loadDashboard);
const Workstation = lazy(loadWorkstation);

const app = (page) => (
	<ProtectedRoute>
		<Suspense>{page}</Suspense>
	</ProtectedRoute>
);

export default function App() {
	const onLanding = useLocation().pathname === "/";

	// A free server sleeps when unused: wake it before the visitor needs it
	useEffect(() => {
		api.get("/health").catch(() => {});
	}, []);

	// Past the landing page both app pages are likely next: have them ready.
	// A failed download is tried again when its page opens.
	useEffect(() => {
		if (onLanding) return;
		loadDashboard().catch(() => {});
		loadWorkstation().catch(() => {});
	}, [onLanding]);

	return (
		<Routes>
			<Route path="/" element={<LandingPage />} />
			<Route path="/auth/login" element={<GuestRoute><LoginPage /></GuestRoute>} />
			<Route path="/auth/signup" element={<GuestRoute><SignupPage /></GuestRoute>} />
			<Route path="/auth/forgot-password" element={<ForgotPasswordPage />} />
			<Route path="/auth/reset-password" element={<ResetPasswordPage />} />
			<Route path="/dashboard" element={app(<Dashboard />)} />
			<Route path="/workspace/:projectId" element={app(<Workstation />)} />
			<Route path="*" element={<NotFoundPage />} />
		</Routes>
	);
}
