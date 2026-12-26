import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import LandingPage from "./pages/landing/LandingPage";
import {
	ForgotPasswordPage,
	LoginPage,
	ResetPasswordPage,
	SignupPage,
} from "./pages/auth/AuthPages";

const Dashboard = lazy(() => import("./pages/workspace/Dashboard"));
const Workstation = lazy(() => import("./pages/workspace/Workstation"));

const app = (page) => (
	<ProtectedRoute>
		<Suspense>{page}</Suspense>
	</ProtectedRoute>
);

export default function App() {
	return (
		<Routes>
			<Route path="/" element={<LandingPage />} />
			<Route path="/auth/login" element={<LoginPage />} />
			<Route path="/auth/signup" element={<SignupPage />} />
			<Route path="/auth/forgot-password" element={<ForgotPasswordPage />} />
			<Route path="/auth/reset-password" element={<ResetPasswordPage />} />
			<Route path="/dashboard" element={app(<Dashboard />)} />
			<Route path="/workspace/:projectId" element={app(<Workstation />)} />
			<Route path="*" element={<Navigate to="/" replace />} />
		</Routes>
	);
}
