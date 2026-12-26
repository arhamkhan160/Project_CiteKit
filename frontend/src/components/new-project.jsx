import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogHeader,
	DialogTitle,
	DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

export function NewProject({ children }) {
	const navigate = useNavigate();
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");

	const handleSubmit = async (e) => {
		e.preventDefault();
		const values = Object.fromEntries(new FormData(e.currentTarget));
		setError("");
		setBusy(true);
		try {
			const { data } = await api.post("/projects/", values);
			navigate(`/workspace/${data.project_id}`);
		} catch (err) {
			setError(errorMessage(err, "Could not create the project. Try again."));
			setBusy(false);
		}
	};

	return (
		<Dialog>
			<DialogTrigger asChild>{children}</DialogTrigger>
			<DialogContent className="sm:max-w-md">
				<DialogHeader>
					<DialogTitle>New project</DialogTitle>
					<DialogDescription>
						A project keeps the searches and saved papers of one topic.
					</DialogDescription>
				</DialogHeader>
				<form onSubmit={handleSubmit} className="space-y-4">
					<div className="space-y-1.5">
						<Label htmlFor="project-title">Title</Label>
						<Input
							id="project-title"
							name="title"
							placeholder="Sleep and memory in older adults"
							required
						/>
					</div>
					<div className="space-y-1.5">
						<Label htmlFor="project-description">Notes (optional)</Label>
						<Textarea id="project-description" name="description" />
					</div>
					<ErrorNote>{error}</ErrorNote>
					<Button type="submit" className="w-full" disabled={busy}>
						{busy ? "Creating" : "Create project"}
					</Button>
				</form>
			</DialogContent>
		</Dialog>
	);
}
