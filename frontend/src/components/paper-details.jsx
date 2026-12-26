import { lazy, Suspense, useState } from "react";
import {
	ArrowLeft,
	Bookmark,
	BookmarkMinus,
	ExternalLink,
	Loader2,
} from "lucide-react";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import PaperChat from "@/components/paper-chat";
import { Button } from "@/components/ui/button";
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogTitle,
} from "@/components/ui/dialog";
import { timesCited } from "@/lib/utils";

const CitationGraph = lazy(() => import("@/components/citation-graph"));

export default function PaperDetails({ paper, onClose, ...props }) {
	// The last paper stays on screen while the dialog fades out
	const [shown, setShown] = useState(paper);
	if (paper && paper !== shown) setShown(paper);

	return (
		<Dialog open={!!paper} onOpenChange={(open) => !open && onClose()}>
			<DialogContent className="flex h-[92svh] w-[96vw] max-w-6xl flex-col gap-0 overflow-y-auto p-0 sm:max-w-6xl md:flex-row md:overflow-hidden">
				{shown && <Details key={shown.doi} opened={shown} {...props} />}
			</DialogContent>
		</Dialog>
	);
}

function Details({ opened, savedDois, onSave, onRemove }) {
	// A paper picked in the map replaces the opened one until "Back"
	const [picked, setPicked] = useState(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");

	const paper = picked ?? opened;
	const saved = !!paper.doi && savedDois.has(paper.doi.toLowerCase());
	const link =
		paper.download_url ||
		(paper.doi && `https://doi.org/${encodeURI(paper.doi)}`);

	const pick = async (node) => {
		setError("");
		const summary = {
			...node,
			author: node.authors?.map((a) => a.name).join(", "),
		};
		setPicked(summary);
		try {
			const { data } = await api.get("/research-network/reference-details", {
				params: { paper_id: node.paper_id },
			});
			if (!data.success) return;
			// Ignore the reply when another paper was picked meanwhile
			setPicked((now) =>
				now?.paper_id === node.paper_id
					? {
							...summary,
							author:
								summary.author ?? data.authors?.map((a) => a.name).join(", "),
							abstract: data.abstract,
							cited: data.citations_count,
							doi: data.doi ?? summary.doi,
						}
					: now,
			);
		} catch {
			// The title, authors and year from the map still show
		}
	};

	const run = async (action) => {
		setBusy(true);
		setError("");
		try {
			await action(paper);
		} catch (err) {
			setError(errorMessage(err, "That did not work. Try again."));
		} finally {
			setBusy(false);
		}
	};

	const facts = [
		paper.year,
		paper.venue,
		paper.cited != null && timesCited(paper.cited),
	].filter(Boolean);

	return (
		<>
			<div className="flex flex-col md:order-2 md:w-[26rem] md:shrink-0 md:border-l">
				<div className="space-y-5 p-5 md:flex-1 md:overflow-y-auto">
					<div className="space-y-2 pr-8">
						{picked && (
							<Button
								variant="ghost"
								size="sm"
								className="-ml-3"
								onClick={() => setPicked(null)}
							>
								<ArrowLeft /> Back to the first paper
							</Button>
						)}
						<DialogTitle className="text-lg leading-snug font-bold">
							{paper.title || "Untitled"}
						</DialogTitle>
						<DialogDescription>
							{paper.author || "Unknown author"}
						</DialogDescription>
						{facts.length > 0 && (
							<p className="text-sm text-muted-foreground">
								{facts.join(", ")}
							</p>
						)}
					</div>

					{paper.critic_reasoning && (
						<p className="text-sm leading-relaxed">
							<strong>
								{paper.score != null &&
									`Relevance ${Math.round(paper.score)} of 100. `}
							</strong>
							{paper.critic_reasoning}
						</p>
					)}

					{/* Hidden, not removed: its answers are kept */}
					<div hidden={!!picked}>
						<PaperChat doi={opened.doi} />
					</div>

					<section className="space-y-1.5">
						<h3 className="text-sm font-bold">Abstract</h3>
						<p className="text-sm leading-relaxed text-muted-foreground">
							{paper.abstract || "No abstract available."}
						</p>
					</section>
					{paper.doi && (
						<p className="font-mono text-xs break-all text-muted-foreground">
							{paper.doi}
						</p>
					)}
				</div>

				<div className="flex flex-wrap items-center gap-2 border-t p-3">
					{paper.doi && (
						<Button
							variant={saved ? "outline" : "default"}
							disabled={busy}
							onClick={() => run(saved ? onRemove : onSave)}
						>
							{busy ? (
								<Loader2 className="animate-spin" />
							) : saved ? (
								<BookmarkMinus />
							) : (
								<Bookmark />
							)}
							{saved ? "Remove from project" : "Save to project"}
						</Button>
					)}
					{link && (
						<Button variant="outline" asChild>
							<a href={link} target="_blank" rel="noreferrer">
								<ExternalLink /> Open paper
							</a>
						</Button>
					)}
					<ErrorNote className="w-full">{error}</ErrorNote>
				</div>
			</div>

			<Suspense>
				<CitationGraph
					doi={opened.doi}
					pickedId={picked?.paper_id}
					onPick={pick}
				/>
			</Suspense>
		</>
	);
}
