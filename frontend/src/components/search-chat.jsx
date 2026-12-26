import { useEffect, useRef, useState } from "react";
import { ArrowUp, Bookmark, BookmarkCheck, Loader2, RotateCw } from "lucide-react";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { PaperRow } from "@/components/paper-row";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";

const EXAMPLES = [
	"How does poor sleep affect memory in older adults, since 2020?",
	"Do microplastics harm freshwater fish?",
	"Randomised trials of mindfulness for exam stress",
];

function SaveButton({ paper, saved, onSave }) {
	const [state, setState] = useState("idle");

	if (saved) {
		return (
			<span className="inline-flex h-8 items-center gap-1.5 text-sm font-semibold">
				<BookmarkCheck className="size-4 fill-mark" /> Saved
			</span>
		);
	}
	return (
		<Button
			variant="outline"
			size="sm"
			disabled={state === "busy"}
			onClick={async () => {
				setState("busy");
				try {
					await onSave(paper);
					setState("idle");
				} catch {
					setState("failed");
				}
			}}
		>
			{state === "busy" ? <Loader2 className="animate-spin" /> : <Bookmark />}
			{state === "failed" ? "Not saved, try again" : "Save"}
		</Button>
	);
}

function Results({ papers, savedDois, onSave, onOpen }) {
	if (papers.length === 0) {
		return (
			<p className="text-sm text-muted-foreground">
				No relevant papers found. Try broader words or a wider date range.
			</p>
		);
	}
	return (
		<div className="enter space-y-3">
			{papers.every((paper) => paper.score == null) && (
				<p role="status" className="text-sm">
					<span className="hl">Not checked for relevance.</span> The AI ranking
					was unavailable, so these papers are in search order. Try again in a
					minute.
				</p>
			)}
			<ol className="divide-y rounded-lg border">
				{papers.map((paper) => (
					<PaperRow
						key={paper.doi}
						paper={paper}
						onOpen={onOpen}
						actions={
							<div className="flex gap-2 pt-1.5">
								<SaveButton
									paper={paper}
									saved={savedDois.has(paper.doi.toLowerCase())}
									onSave={onSave}
								/>
								<Button variant="ghost" size="sm" onClick={() => onOpen(paper)}>
									Read and ask
								</Button>
							</div>
						}
					/>
				))}
			</ol>
		</div>
	);
}

export default function SearchChat({
	projectId,
	threadId,
	onThreadCreated,
	savedDois,
	onSave,
	onOpen,
}) {
	const [input, setInput] = useState("");
	const [turns, setTurns] = useState([]); // {id, query, papers | error}
	const [loadingThread, setLoadingThread] = useState(false);
	const [error, setError] = useState("");
	const [searching, setSearching] = useState(false);
	// The thread whose turns are on screen
	const shownThread = useRef(null);
	const latestTurn = useRef(null);
	// Searches still running, by thread, so that one can be left and reopened
	const running = useRef(new Map());

	// Show the newest question on top, with its best match right under it
	useEffect(() => {
		latestTurn.current?.scrollIntoView({ block: "start" });
	}, [turns]);

	useEffect(() => {
		if (threadId === shownThread.current) return;
		shownThread.current = threadId;
		// eslint-disable-next-line react-hooks/set-state-in-effect -- clears the old thread
		setTurns([]);
		setError("");
		setSearching(false);
		setLoadingThread(!!threadId);
		if (!threadId) return;

		api
			.get(`/chat/${threadId}`)
			.then(({ data }) => {
				if (shownThread.current !== threadId) return;
				const stored = data.map((chat) => ({
					id: chat.id,
					query: chat.query,
					papers: chat.results || [],
				}));
				const live = running.current.get(threadId);
				setTurns(live ? [...stored, live] : stored);
				setSearching(!!live);
			})
			.catch((err) => {
				if (shownThread.current !== threadId) return;
				setError(errorMessage(err, "Could not load this search."));
			})
			.finally(() => {
				if (shownThread.current === threadId) setLoadingThread(false);
			});
	}, [threadId]);

	const search = async (query) => {
		const id = crypto.randomUUID();
		let thread = shownThread.current;
		setInput("");
		setError("");
		setSearching(true);
		setTurns((prev) => [...prev, { id, query }]);

		const finish = (result) => {
			running.current.delete(thread);
			// Another thread was opened meanwhile: this one is stored by the server
			if (shownThread.current !== thread) return;
			setTurns((prev) =>
				prev.map((turn) => (turn.id === id ? { ...turn, ...result } : turn)),
			);
			setSearching(false);
		};

		try {
			if (!thread) {
				const { data } = await api.post("/threads/", {
					project_id: projectId,
					title: query.slice(0, 80),
				});
				if (shownThread.current === thread) {
					shownThread.current = data.thread_id;
					onThreadCreated(data.thread_id);
				}
				thread = data.thread_id;
			}
			running.current.set(thread, { id, query });
			const { data } = await api.post("/chat/", { thread_id: thread, query });
			finish({ papers: data.results || [] });
		} catch (err) {
			finish({ error: errorMessage(err, "The search failed. Try again.") });
		}
	};

	const handleSubmit = (e) => {
		e.preventDefault();
		const query = input.trim();
		if (query && !searching) search(query);
	};

	return (
		<div className="flex h-full flex-col">
			<div className="min-h-0 flex-1 overflow-y-auto">
				<div className="mx-auto flex w-full max-w-3xl flex-col gap-8 p-4 md:p-6">
					<ErrorNote>{error}</ErrorNote>

					{loadingThread && (
						<div role="status" aria-label="Loading search" className="space-y-2">
							<Skeleton className="h-6 w-2/3" />
							<Skeleton className="h-40" />
						</div>
					)}

					{!loadingThread && !error && turns.length === 0 && (
						<div className="space-y-4 pt-[12vh]">
							<h2 className="text-2xl font-bold tracking-tight">
								What do you want to find out?
							</h2>
							<p className="max-w-prose text-sm text-muted-foreground">
								Write a full question. You can name a period, such as “since
								2020”.
							</p>
							<ul className="space-y-2">
								{EXAMPLES.map((example) => (
									<li key={example}>
										<Button
											variant="outline"
											className="h-auto min-h-10 py-2 text-left font-normal whitespace-normal"
											onClick={() => search(example)}
										>
											{example}
										</Button>
									</li>
								))}
							</ul>
						</div>
					)}

					{turns.map((turn, i) => (
						<section
							key={turn.id}
							ref={i === turns.length - 1 ? latestTurn : null}
							className="scroll-mt-4 space-y-3 last:min-h-[60svh]"
						>
							<h2 className="text-lg leading-snug font-bold">{turn.query}</h2>
							{turn.error && (
								<div className="space-y-3">
									<ErrorNote>{turn.error}</ErrorNote>
									<Button
										variant="outline"
										size="sm"
										disabled={searching}
										onClick={() => {
											setTurns((prev) => prev.filter((t) => t !== turn));
											search(turn.query);
										}}
									>
										<RotateCw /> Try again
									</Button>
								</div>
							)}
							{turn.papers && (
								<Results
									papers={turn.papers}
									savedDois={savedDois}
									onSave={onSave}
									onOpen={onOpen}
								/>
							)}
							{!turn.papers && !turn.error && (
								<div role="status" className="space-y-3">
									<p className="flex items-center gap-2 text-sm text-muted-foreground">
										<Loader2 className="size-4 animate-spin" />
										Searching and ranking. This takes 10 to 20 seconds.
									</p>
									<Skeleton className="h-24" />
									<Skeleton className="h-24" />
								</div>
							)}
						</section>
					))}
				</div>
			</div>

			<form
				onSubmit={handleSubmit}
				className="mx-auto w-full max-w-3xl px-4 pt-2 pb-4 md:px-6"
			>
				<div className="relative">
					<Textarea
						aria-label="Research question"
						value={input}
						rows={1}
						maxLength={1000}
						placeholder="Ask a research question"
						className="max-h-40 min-h-12 resize-none rounded-lg bg-card py-3 pr-14"
						onChange={(e) => setInput(e.target.value)}
						onKeyDown={(e) => {
							if (
								e.key === "Enter" &&
								!e.shiftKey &&
								!e.nativeEvent.isComposing
							) {
								e.preventDefault();
								e.currentTarget.form.requestSubmit();
							}
						}}
					/>
					<Button
						type="submit"
						size="icon"
						aria-label="Search"
						disabled={searching || !input.trim()}
						className="absolute right-1.5 bottom-1.5"
					>
						<ArrowUp />
					</Button>
				</div>
			</form>
		</div>
	);
}
