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

// Makes a project, or edits `project` when one is given
export function ProjectForm({ project, onSaved, children }) {
	const navigate = useNavigate();
	const [open, setOpen] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");

	const handleSubmit = async (e) => {
		e.preventDefault();
		const values = Object.fromEntries(new FormData(e.currentTarget));
		if (!values.title.trim()) return setError("Enter a title.");
		setError("");
		setBusy(true);
		try {
			if (project) {
				const { data } = await api.patch(
					`/projects/${project.project_id}`,
					values,
				);
				onSaved(data);
				setOpen(false);
			} else {
				const { data } = await api.post("/projects/", values);
				navigate(`/workspace/${data.project_id}`);
			}
		} catch (err) {
			setError(errorMessage(err, "Could not save the project. Try again."));
		} finally {
			setBusy(false);
		}
	};

	return (
		<Dialog open={open} onOpenChange={setOpen}>
			<DialogTrigger asChild>{children}</DialogTrigger>
			<DialogContent className="sm:max-w-md">
				<DialogHeader>
					<DialogTitle>{project ? "Edit project" : "New project"}</DialogTitle>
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
							defaultValue={project?.title}
							maxLength={200}
							required
						/>
					</div>
					<div className="space-y-1.5">
						<Label htmlFor="project-description">Notes (optional)</Label>
						<Textarea
							id="project-description"
							name="description"
							defaultValue={project?.description ?? ""}
							maxLength={2000}
							className="max-h-48"
						/>
					</div>
					<ErrorNote>{error}</ErrorNote>
					<Button type="submit" className="w-full" disabled={busy}>
						{busy ? "Saving" : project ? "Save changes" : "Create project"}
					</Button>
				</form>
			</DialogContent>
		</Dialog>
	);
}
