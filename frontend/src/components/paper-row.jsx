import { shortAuthors, timesCited } from "@/lib/utils";

// One search result. `actions` sit under the text; the landing page has none.
export function PaperRow({ paper, onOpen, actions }) {
	const cited = paper.dimensions_metrics?.times_cited;
	const facts = [
		paper.author && shortAuthors(paper.author),
		paper.year,
		cited != null && timesCited(cited),
	].filter(Boolean);
	const title = paper.title || "Untitled";

	return (
		<li className="flex gap-3 sm:gap-4 px-4 py-3.5">
			<div className="min-w-0 flex-1 space-y-1">
				<h3 className="text-[0.9375rem] leading-snug font-semibold text-pretty">
					{onOpen ? (
						<button
							type="button"
							onClick={() => onOpen(paper)}
							className="text-left wrap-anywhere decoration-1 underline-offset-4 hover:underline"
						>
							{title}
						</button>
					) : (
						title
					)}
				</h3>
				<p className="text-sm text-muted-foreground">{facts.join(", ")}</p>
				{paper.critic_reasoning && (
					<p className="text-sm">{paper.critic_reasoning}</p>
				)}
				{actions}
			</div>
			{paper.score != null && (
				<p className="shrink-0 text-right text-lg leading-tight font-bold tabular-nums">
					{Math.round(paper.score)}
					<span className="block text-xs font-normal text-muted-foreground">
						relevance
					</span>
				</p>
			)}
		</li>
	);
}
