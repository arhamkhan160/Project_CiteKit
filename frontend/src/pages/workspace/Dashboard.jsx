import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import api, { errorMessage } from "@/api";
import { AppShell } from "@/components/app-shell";
import { ConfirmDelete } from "@/components/confirm-delete";
import { ErrorNote } from "@/components/error-note";
import { ProjectForm } from "@/components/project-form";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const PAGE_SIZE = 10; // the backend's

export default function Dashboard() {
	const [projects, setProjects] = useState([]);
	const [page, setPage] = useState(1);
	const [hasMore, setHasMore] = useState(false);
	const [loading, setLoading] = useState(true);
	const [error, setError] = useState("");
	const [toDelete, setToDelete] = useState(null);

	const load = useCallback(async (pageNumber) => {
		setPage(pageNumber);
		try {
			const { data } = await api.get("/projects/", {
				params: { page: pageNumber },
			});
			// Pages shift when a project is added or deleted, so skip repeats
			setProjects((prev) => {
				const known = new Set(prev.map((project) => project.project_id));
				return [...prev, ...data.filter((item) => !known.has(item.project_id))];
			});
			setHasMore(data.length === PAGE_SIZE);
			setError("");
		} catch (err) {
			setError(errorMessage(err, "Could not load your projects."));
		} finally {
			setLoading(false);
		}
	}, []);

	useEffect(() => {
		load(1);
	}, [load]);

	const loadPage = (pageNumber) => {
		setLoading(true);
		load(pageNumber);
	};

	return (
		<AppShell title="Projects">
			<div className="flex-1 space-y-4 overflow-y-auto p-4 md:p-6">
				{error && (
					<div className="flex flex-wrap items-center gap-3">
						<ErrorNote>{error}</ErrorNote>
						<Button variant="outline" onClick={() => loadPage(page)}>
							Try again
						</Button>
					</div>
				)}

				{!loading && !error && projects.length === 0 && (
					<div className="flex flex-col items-start gap-4 py-10">
						<div className="space-y-1">
							<h2 className="text-lg font-bold">No projects yet</h2>
							<p className="max-w-prose text-sm text-muted-foreground">
								Make one for each topic. Its searches and saved papers stay
								together.
							</p>
						</div>
						<ProjectForm>
							<Button>
								<Plus /> New project
							</Button>
						</ProjectForm>
					</div>
				)}

				<ul className="divide-y rounded-lg border empty:hidden">
					{projects.map((project) => (
						<li
							key={project.project_id}
							className="group relative flex items-center gap-4 px-4 py-3 transition-colors hover:bg-background"
						>
							<div className="min-w-0 flex-1">
								<Link
									to={`/workspace/${project.project_id}`}
									className="block truncate font-semibold after:absolute after:inset-0"
								>
									{project.title}
								</Link>
								{project.description && (
									<p className="truncate text-sm text-muted-foreground">
										{project.description}
									</p>
								)}
							</div>
							<time
								dateTime={project.updated_at}
								className="hidden text-sm text-muted-foreground sm:block"
							>
								{new Date(project.updated_at).toLocaleDateString(undefined, {
									dateStyle: "medium",
								})}
							</time>
							<Button
								variant="ghost"
								size="icon"
								className="relative"
								aria-label={`Delete ${project.title}`}
								onClick={() => setToDelete(project)}
							>
								<Trash2 />
							</Button>
						</li>
					))}
				</ul>

				{loading && (
					<div role="status" aria-label="Loading projects" className="space-y-2">
						{[1, 2, 3].map((n) => (
							<Skeleton key={n} className="h-16" />
						))}
					</div>
				)}
				{!loading && !error && hasMore && (
					<Button variant="outline" onClick={() => loadPage(page + 1)}>
						Load more projects
					</Button>
				)}
			</div>

			<ConfirmDelete
				item={toDelete}
				kind="project"
				warning="and all its searches will be removed."
				onConfirm={async (project) => {
					await api.delete(`/projects/${project.project_id}`);
					setProjects((prev) =>
						prev.filter((item) => item.project_id !== project.project_id),
					);
					load(page); // brings the project that moved up from the next page
				}}
				onClose={() => setToDelete(null)}
			/>
		</AppShell>
	);
}
