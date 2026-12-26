import { useState } from "react";
import { ArrowUp, Loader2 } from "lucide-react";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

// One question with its answer and the quotes behind it
export function PaperAnswer({ turn }) {
	return (
		<div className="space-y-2.5 text-sm leading-relaxed">
			<p className="font-bold">{turn.question}</p>
			<p className="whitespace-pre-wrap">{turn.answer}</p>
			{turn.quotes.map((item, i) => (
				<blockquote key={i} className="text-muted-foreground">
					<span className="hl">“{item.quote}”</span>{" "}
					<span className="whitespace-nowrap">
						{item.page ? `page ${item.page}` : "abstract"}
					</span>
				</blockquote>
			))}
			{!turn.verified && (
				<p className="font-semibold">
					No matching quote was found in the paper. Check this answer yourself.
				</p>
			)}
			{turn.source === "abstract" && (
				<p className="text-muted-foreground">
					No open-access PDF could be read, so only the abstract was used.
				</p>
			)}
		</div>
	);
}

// Questions and answers about one paper. Kept only while the paper is open.
export default function PaperChat({ doi }) {
	const [question, setQuestion] = useState("");
	const [turns, setTurns] = useState([]);
	const [loading, setLoading] = useState(false);
	const [error, setError] = useState("");

	const handleAsk = async (e) => {
		e.preventDefault();
		const text = question.trim();
		if (!text || loading) return;

		setLoading(true);
		setError("");
		try {
			const { data } = await api.post("/papers/ask", {
				doi,
				question: text,
				history: turns.slice(-3).map((turn) => turn.question),
			});
			setTurns((prev) => [...prev, { question: text, ...data }]);
			setQuestion("");
		} catch (err) {
			setError(errorMessage(err, "Could not answer the question. Try again."));
		} finally {
			setLoading(false);
		}
	};

	return (
		<section aria-label="Ask this paper" className="space-y-3">
			<h3 className="text-sm font-bold">Ask this paper</h3>
			<div aria-live="polite" className="space-y-5 empty:hidden">
				{turns.map((turn, i) => (
					<PaperAnswer key={i} turn={turn} />
				))}
			</div>
			<form onSubmit={handleAsk} className="flex gap-2">
				<Input
					aria-label="Question about this paper"
					value={question}
					onChange={(e) => setQuestion(e.target.value)}
					maxLength={1000}
					readOnly={loading}
					placeholder="How many people took part?"
				/>
				<Button
					type="submit"
					size="icon"
					aria-label="Ask"
					disabled={loading || !question.trim()}
				>
					{loading ? <Loader2 className="animate-spin" /> : <ArrowUp />}
				</Button>
			</form>
			{loading && (
				<p role="status" className="text-sm text-muted-foreground">
					{turns.length === 0
						? "Reading the paper. The first question can take up to a minute."
						: "Looking for the answer."}
				</p>
			)}
			<ErrorNote>{error}</ErrorNote>
		</section>
	);
}
