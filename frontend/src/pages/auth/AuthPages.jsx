import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { authAPI, errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import { useTitle } from "@/hooks/use-title";

const textLink = "font-semibold underline underline-offset-4";

function AuthPage({ title, children, footer }) {
	useTitle(title);
	return (
		<main className="flex min-h-svh flex-col items-center justify-center gap-6 px-4 py-10">
			<Link to="/" aria-label="CiteKit home" className="py-2">
				<Logo />
			</Link>
			<div className="w-full max-w-sm rounded-xl border bg-card p-6">
				<h1 className="mb-5 text-xl font-bold tracking-tight">{title}</h1>
				{children}
			</div>
			{footer && <p className="text-sm text-muted-foreground">{footer}</p>}
		</main>
	);
}

function Field({ label, aside, ...props }) {
	return (
		<div className="space-y-1.5">
			<div className="flex items-center justify-between">
				<Label htmlFor={props.name}>{label}</Label>
				{aside}
			</div>
			<Input id={props.name} required className="h-10" {...props} />
		</div>
	);
}

// A form that shows its own progress and error. `onSubmit` gets the values.
function AuthForm({ onSubmit, action, busyLabel, fallback, children }) {
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [slow, setSlow] = useState(false);

	const handleSubmit = async (e) => {
		e.preventDefault();
		setError("");
		setBusy(true);
		const timer = setTimeout(() => setSlow(true), 4000);
		try {
			await onSubmit(Object.fromEntries(new FormData(e.currentTarget)));
		} catch (err) {
			setError(err.isAxiosError ? errorMessage(err, fallback) : err.message);
		} finally {
			clearTimeout(timer);
			setSlow(false);
			setBusy(false);
		}
	};

	return (
		<form onSubmit={handleSubmit} className="space-y-4">
			{children}
			<ErrorNote>{error}</ErrorNote>
			{slow && (
				<p role="status" className="text-sm text-muted-foreground">
					The server is starting. This can take a minute.
				</p>
			)}
			<Button type="submit" className="h-10 w-full" disabled={busy}>
				{busy ? busyLabel : action}
			</Button>
		</form>
	);
}

const passwordRules = {
	type: "password",
	minLength: 6,
	autoComplete: "new-password",
};

export function LoginPage() {
	const { login } = useAuth();
	const { state } = useLocation();
	// Set when opened from the emailed confirmation link
	const [link] = useState(
		() => new URLSearchParams(window.location.hash.slice(1)),
	);
	useEffect(() => {
		// The link carries a session, which should not stay in the address
		if (window.location.hash)
			window.history.replaceState(
				window.history.state,
				"",
				window.location.pathname,
			);
	}, []);
	return (
		<AuthPage
			title="Log in to CiteKit"
			footer={
				<>
					New here?{" "}
					<Link to="/auth/signup" state={state} className={textLink}>
						Create an account
					</Link>
				</>
			}
		>
			{link.has("access_token") && (
				<p role="status" className="mb-4 text-sm font-semibold">
					Your email is confirmed. Log in to start.
				</p>
			)}
			<ErrorNote className="mb-4">
				{link.has("error") &&
					"This link was already used or has expired. Try logging in."}
			</ErrorNote>
			<AuthForm
				action="Log in"
				busyLabel="Logging in"
				fallback="Could not log in. Try again."
				onSubmit={({ email, password }) => login(email, password)}
			>
				<Field label="Email" name="email" type="email" autoComplete="email" />
				<Field
					label="Password"
					name="password"
					type="password"
					autoComplete="current-password"
					aside={
						<Link
							to="/auth/forgot-password"
							className="text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
						>
							Forgot password?
						</Link>
					}
				/>
			</AuthForm>
		</AuthPage>
	);
}

export function SignupPage() {
	const { signup } = useAuth();
	const { state } = useLocation();
	const [unconfirmed, setUnconfirmed] = useState(null);

	if (unconfirmed) {
		return (
			<AuthPage
				title="Confirm your email"
				footer={
					<Link to="/auth/login" className={textLink}>
						Go to log in
					</Link>
				}
			>
				<p className="mb-5 text-sm text-muted-foreground">
					We sent a link to {unconfirmed}. Open it, then log in.
				</p>
				<SendAgain send={() => authAPI.resendConfirmation(unconfirmed)} />
			</AuthPage>
		);
	}

	return (
		<AuthPage
			title="Create your account"
			footer={
				<>
					Have an account?{" "}
					<Link to="/auth/login" state={state} className={textLink}>
						Log in
					</Link>
				</>
			}
		>
			<AuthForm
				action="Create account"
				busyLabel="Creating account"
				fallback="Could not create the account. Try again."
				onSubmit={async ({ name, email, password }) => {
					if (!name.trim()) throw new Error("Enter your name.");
					if (!(await signup(email, password, name.trim())))
						setUnconfirmed(email);
				}}
			>
				<Field label="Name" name="name" autoComplete="name" maxLength={100} />
				<Field label="Email" name="email" type="email" autoComplete="email" />
				<Field
					label="Password (6 characters or more)"
					name="password"
					{...passwordRules}
				/>
			</AuthForm>
		</AuthPage>
	);
}

function SendAgain({ send }) {
	const [state, setState] = useState("idle");
	const [error, setError] = useState("");
	return (
		<>
			<Button
				variant="outline"
				className="h-10 w-full"
				disabled={state === "busy" || state === "sent"}
				onClick={async () => {
					setState("busy");
					setError("");
					try {
						await send();
						setState("sent");
					} catch (err) {
						setState("failed");
						setError(
							errorMessage(err, "Could not send it. Wait a minute and try again."),
						);
					}
				}}
			>
				{state === "sent" ? "Link sent" : "Send the link again"}
			</Button>
			<ErrorNote className="mt-3">{error}</ErrorNote>
		</>
	);
}

export function ForgotPasswordPage() {
	const [sentTo, setSentTo] = useState(null);
	return (
		<AuthPage
			title={sentTo ? "Check your email" : "Reset your password"}
			footer={
				<Link to="/auth/login" className={textLink}>
					Back to log in
				</Link>
			}
		>
			{sentTo ? (
				<p className="text-sm text-muted-foreground">
					If {sentTo} has an account, a reset link is on its way.
				</p>
			) : (
				<AuthForm
					action="Send reset link"
					busyLabel="Sending"
					fallback="Could not send the link. Try again."
					onSubmit={async ({ email }) => {
						await authAPI.resetPassword(email);
						setSentTo(email);
					}}
				>
					<Field label="Email" name="email" type="email" autoComplete="email" />
				</AuthForm>
			)}
		</AuthPage>
	);
}

export function NotFoundPage() {
	return (
		<AuthPage title="This page does not exist">
			<Button asChild className="h-10 w-full">
				<Link to="/">Go to CiteKit</Link>
			</Button>
		</AuthPage>
	);
}

// Opened from the emailed link, which carries the session in the address hash
export function ResetPasswordPage() {
	const [token] = useState(() =>
		new URLSearchParams(window.location.hash.slice(1)).get("access_token"),
	);
	const [done, setDone] = useState(false);

	if (done || !token) {
		return (
			<AuthPage title={done ? "Password changed" : "This link has expired"}>
				<Button asChild className="h-10 w-full">
					{done ? (
						<Link to="/auth/login">Log in</Link>
					) : (
						<Link to="/auth/forgot-password">Request a new link</Link>
					)}
				</Button>
			</AuthPage>
		);
	}

	return (
		<AuthPage title="Choose a new password">
			<AuthForm
				action="Save password"
				busyLabel="Saving"
				fallback="Could not save the password. Try again."
				onSubmit={async ({ password }) => {
					await authAPI.updatePassword(password, token);
					window.history.replaceState(null, "", window.location.pathname);
					setDone(true);
				}}
			>
				<Field
					label="New password (6 characters or more)"
					name="password"
					{...passwordRules}
				/>
			</AuthForm>
		</AuthPage>
	);
}
