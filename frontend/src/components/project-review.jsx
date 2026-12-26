import { useState } from "react";
import { FileText, Loader2, RotateCw } from "lucide-react";
import api, { errorMessage } from "@/api";
import { Button } from "@/components/ui/button";
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogHeader,
	DialogTitle,
} from "@/components/ui/dialog";

// The review's statements by section, then its numbered papers
export function ReviewText({ review }) {
	const sections = [...new Set(review.statements.map((s) => s.section))];

	return (
		<div className="space-y-5">
			{sections.length === 0 && (
				<p className="text-sm text-muted-foreground">
					No statement passed the check. These papers may have too little in
					common.
				</p>
			)}
			{sections.map((section) => (
				<section key={section} className="space-y-1.5">
					<h3 className="text-sm font-bold">{section}</h3>
					{review.statements
						.filter((s) => s.section === section)
						.map((s, i) => (
							<p key={i} className="text-sm leading-relaxed">
								{s.text}{" "}
								<span className="hl font-semibold">
									[{s.papers.join(", ")}]
								</span>
							</p>
						))}
				</section>
			))}
			<ol className="list-decimal space-y-1 border-t pt-4 pl-5 text-sm text-muted-foreground">
				{review.papers.map((paper) => (
					<li key={paper.doi}>
						<a
							href={`https://doi.org/${encodeURI(paper.doi)}`}
							target="_blank"
							rel="noreferrer"
							className="underline-offset-4 hover:text-foreground hover:underline"
						>
							{paper.title}
						</a>
					</li>
				))}
			</ol>
		</div>
	);
}

// Button that writes a short literature review of the project's saved papers
export default function ProjectReview({ projectId, papers, onError }) {
	const [written, setWritten] = useState(null); // {review, of}
	const [open, setOpen] = useState(false);
	const [loading, setLoading] = useState(false);

	// A review is written once for the same papers
	const of = papers.map((paper) => paper.doi).join();
	const review = written?.review;
	const current = written?.of === of;

	const write = async () => {
		setOpen(false);
		setLoading(true);
		onError("");
		try {
			const { data } = await api.post(`/projects/${projectId}/review`);
			setWritten({ review: data, of });
			setOpen(true);
		} catch (err) {
			onError(errorMessage(err, "Could not write the review. Try again."));
		} finally {
			setLoading(false);
		}
	};

	return (
		<>
			<Button size="sm" disabled={loading} onClick={() => (current ? setOpen(true) : write())}>
				{loading ? <Loader2 className="animate-spin" /> : <FileText />}
				{loading ? "Writing" : current ? "Open review" : "Draft review"}
			</Button>
			<Dialog open={open} onOpenChange={setOpen}>
				<DialogContent className="max-h-[85svh] overflow-y-auto sm:max-w-2xl">
					<DialogHeader>
						<DialogTitle>Literature review draft</DialogTitle>
						<DialogDescription>
							Written by AI from abstracts only.{" "}
							{review?.checked
								? "A second AI check removed statements the abstracts do not support."
								: "The second AI check was unavailable, so verify each statement."}
							{review?.skipped > 0 &&
								` Covers the ${review.papers.length} newest papers; ${review.skipped} older ${review.skipped === 1 ? "one was" : "ones were"} left out.`}
						</DialogDescription>
					</DialogHeader>
					{review && <ReviewText review={review} />}
					<Button variant="outline" className="justify-self-start" onClick={write}>
						<RotateCw /> Write it again
					</Button>
				</DialogContent>
			</Dialog>
		</>
	);
}
