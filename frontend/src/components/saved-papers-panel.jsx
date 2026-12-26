import { useState } from "react";
import { Download, Loader2 } from "lucide-react";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import ProjectReview from "@/components/project-review";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { shortAuthors } from "@/lib/utils";

function ExportButton({ projectId, onError }) {
	const [busy, setBusy] = useState(false);

	const handleExport = async () => {
		setBusy(true);
		onError("");
		try {
			const { data } = await api.get(`/projects/${projectId}/export`, {
				responseType: "blob",
			});
			const link = document.createElement("a");
			link.href = URL.createObjectURL(data);
			link.download = "references.bib";
			link.click();
			URL.revokeObjectURL(link.href);
		} catch (err) {
			onError(errorMessage(err, "Could not export the papers. Try again."));
		} finally {
			setBusy(false);
		}
	};

	return (
		<Button variant="outline" size="sm" disabled={busy} onClick={handleExport}>
			{busy ? <Loader2 className="animate-spin" /> : <Download />}
			BibTeX
		</Button>
	);
}

export default function SavedPapersPanel({
	projectId,
	papers,
	loading,
	onOpen,
}) {
	const [error, setError] = useState("");

	return (
		<section aria-label="Saved papers" className="flex h-full flex-col">
			<div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5">
				<h2 className="mr-auto text-sm font-semibold">
					Saved papers{" "}
					<span className="font-normal text-muted-foreground tabular-nums">
						{papers.length}
					</span>
				</h2>
				{papers.length > 0 && (
					<ExportButton projectId={projectId} onError={setError} />
				)}
				{papers.length > 1 && (
					<ProjectReview
						projectId={projectId}
						papers={papers}
						onError={setError}
					/>
				)}
				<ErrorNote className="w-full">{error}</ErrorNote>
			</div>

			{loading ? (
				<div role="status" aria-label="Loading papers" className="space-y-2 p-4">
					{[1, 2, 3].map((n) => (
						<Skeleton key={n} className="h-14" />
					))}
				</div>
			) : papers.length === 0 ? (
				<p className="p-4 text-sm text-muted-foreground">
					Save a paper from your results to keep it here. With two or more you
					can draft a review.
				</p>
			) : (
				<ul className="flex-1 divide-y overflow-y-auto">
					{papers.map((paper) => (
						<li key={paper.doi}>
							<button
								type="button"
								onClick={() => onOpen(paper)}
								className="block w-full space-y-0.5 px-4 py-3 text-left -outline-offset-2 transition-colors hover:bg-background"
							>
								<span className="line-clamp-2 text-sm leading-snug font-semibold">
									{paper.title || "Untitled"}
								</span>
								<span className="block truncate text-sm text-muted-foreground">
									{[paper.author && shortAuthors(paper.author), paper.year]
										.filter(Boolean)
										.join(", ")}
								</span>
							</button>
						</li>
					))}
				</ul>
			)}
		</section>
	);
}
