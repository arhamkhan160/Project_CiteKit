import { useState } from "react";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogHeader,
	DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";

export function ProfileDialog({ open, onOpenChange }) {
	const { user, renameUser } = useAuth();
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");

	const handleSubmit = async (e) => {
		e.preventDefault();
		const name = new FormData(e.currentTarget).get("name").trim();
		if (!name) return setError("Enter your name.");
		setError("");
		setBusy(true);
		try {
			await api.put("/users/me", { name });
			renameUser(name);
			onOpenChange(false);
		} catch (err) {
			setError(errorMessage(err, "Could not save your name. Try again."));
		} finally {
			setBusy(false);
		}
	};

	return (
		<Dialog open={open} onOpenChange={onOpenChange}>
			<DialogContent className="sm:max-w-sm">
				<DialogHeader>
					<DialogTitle>Your account</DialogTitle>
					<DialogDescription>Signed in as {user?.email}</DialogDescription>
				</DialogHeader>
				<form onSubmit={handleSubmit} className="space-y-4">
					<div className="space-y-1.5">
						<Label htmlFor="profile-name">Name</Label>
						<Input
							id="profile-name"
							name="name"
							defaultValue={user?.name}
							maxLength={100}
							required
						/>
					</div>
					<ErrorNote>{error}</ErrorNote>
					<Button type="submit" className="w-full" disabled={busy}>
						{busy ? "Saving" : "Save name"}
					</Button>
				</form>
			</DialogContent>
		</Dialog>
	);
}
