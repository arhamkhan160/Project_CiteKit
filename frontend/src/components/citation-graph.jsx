import { useEffect, useMemo, useRef, useState } from "react";
import { Loader2, RotateCw } from "lucide-react";
import ForceGraph2D from "react-force-graph-2d";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const MAX_NODES = 50;
const INK = "#f1f1ee";

// The opened paper, the papers it links to, and the network around each of them
function buildGraph(paper, view, around) {
	const nodes = [
		{ ...paper, id: paper.paper_id, isMain: true, fx: 0, fy: 0, references: null, citations: null },
	];
	const seen = new Set([paper.paper_id]);
	for (const item of (paper[view] ?? []).slice(0, MAX_NODES)) {
		if (!item.paper_id || seen.has(item.paper_id)) continue;
		seen.add(item.paper_id);
		nodes.push({ ...item, id: item.paper_id });
	}
	const links = nodes
		.slice(1)
		.map((node) => ({ source: paper.paper_id, target: node.id, isTrunk: true }));
	const direct = nodes.length - 1;
	for (const item of around?.papers ?? []) {
		if (seen.has(item.paper_id)) continue;
		seen.add(item.paper_id);
		nodes.push({ ...item, id: item.paper_id, isOuter: true });
	}
	for (const [source, target] of around?.links ?? []) {
		if (seen.has(source) && seen.has(target) && target !== paper.paper_id)
			links.push({ source, target });
	}
	return { nodes, links, direct };
}

// The papers this one cites, or that cite it. Click a dot to read about it.
export default function CitationGraph({ doi, pickedId, onPick }) {
	const [view, setView] = useState("references");
	const [paper, setPaper] = useState(null);
	const [around, setAround] = useState({}); // by view
	const [error, setError] = useState("");
	const [attempt, setAttempt] = useState(0);
	const [hovered, setHovered] = useState(null);
	const [size, setSize] = useState(null);
	const boxRef = useRef();
	const graphRef = useRef();

	useEffect(() => {
		const observer = new ResizeObserver(([entry]) =>
			setSize({
				width: entry.contentRect.width,
				height: entry.contentRect.height,
			}),
		);
		observer.observe(boxRef.current);
		return () => observer.disconnect();
	}, []);

	useEffect(() => {
		let current = true;
		api
			.get("/research-network/by-doi", { params: { doi } })
			.then(({ data }) => {
				if (!current) return;
				if (data.success) setPaper(data);
				else if (data.error === "Paper not found")
					setError("Semantic Scholar does not list this paper.");
				else setError("Semantic Scholar is busy. Try again in a minute.");
			})
			.catch((err) => {
				if (current) setError(errorMessage(err, "Could not load the map."));
			});
		return () => {
			current = false;
		};
	}, [doi, attempt]);

	// The wider network comes from a second request; without it the map still works
	useEffect(() => {
		const ids = [
			...new Set((paper?.[view] ?? []).map((item) => item.paper_id).filter(Boolean)),
		].slice(0, MAX_NODES);
		if (!paper || around[view]) return;
		let current = true;
		const done = (data) =>
			current && setAround((all) => ({ ...all, [view]: data }));
		if (ids.length === 0) done({});
		else
			api
				.post("/research-network/network", { paper_ids: ids })
				.then(({ data }) => done(data.success ? data : { failed: true }))
				.catch(() => done({ failed: true }));
		return () => {
			current = false;
		};
	}, [paper, view, around]);

	const graph = useMemo(
		() => paper && buildGraph(paper, view, around[view]),
		[paper, view, around],
	);

	useEffect(() => {
		graphRef.current?.zoomToFit(0, 48);
	}, [size]);

	const count = graph?.direct ?? 0;
	const focus = hovered?.id ?? pickedId;
	const touches = (link) => link.source.id === focus || link.target.id === focus;

	return (
		<section
			aria-label="Citation map"
			className="flex min-h-96 flex-1 flex-col border-t bg-background md:min-h-0 md:min-w-0 md:border-t-0"
		>
			<div className="flex items-center gap-1 p-3">
				{[
					["references", "Papers it cites"],
					["citations", "Papers citing it"],
				].map(([value, label]) => (
					<Button
						key={value}
						variant="ghost"
						size="sm"
						aria-pressed={view === value}
						className={cn(view === value && "bg-accent")}
						onClick={() => {
							setHovered(null);
							setView(value);
						}}
					>
						{label}
					</Button>
				))}
			</div>

			<div ref={boxRef} className="relative min-h-0 flex-1 overflow-hidden">
				{error && (
					<div className="p-3">
						<ErrorNote>{error}</ErrorNote>
						<Button
							variant="outline"
							size="sm"
							className="mt-3"
							onClick={() => {
								setError("");
								setAttempt(attempt + 1);
							}}
						>
							<RotateCw /> Try again
						</Button>
					</div>
				)}
				{!graph && !error && (
					<div role="status" aria-label="Loading citation map" className="p-3">
						<Skeleton className="h-64" />
					</div>
				)}
				{graph && count === 0 && (
					<p className="p-4 text-sm text-muted-foreground">
						Semantic Scholar lists none for this paper.
					</p>
				)}
				{graph && count > 0 && size?.width > 0 && (
					<ForceGraph2D
						// A new graph starts over, so that it is laid out and centred at once
						key={`${view} ${!!around[view]}`}
						ref={(instance) => {
							graphRef.current = instance;
							// Networks need room between them
							instance?.d3Force("charge").strength((node) => (node.isOuter ? -14 : -130));
							instance?.d3Force("link").distance((link) => (link.target.isOuter ? 14 : 70));
						}}
						graphData={graph}
						width={size.width}
						height={size.height}
						// Laid out before the first frame, so nothing jiggles
						warmupTicks={200}
						cooldownTicks={0}
						onEngineStop={() => graphRef.current?.zoomToFit(0, 48)}
						nodeLabel={() => ""}
						nodeCanvasObject={(node, ctx, zoom) => {
							// Divided by the zoom: dots keep their size on screen
							const active = node === hovered || node.id === pickedId;
							ctx.beginPath();
							ctx.arc(node.x, node.y, (node.isMain ? 12 : node.isOuter ? 2.5 : 6) / zoom, 0, 2 * Math.PI);
							ctx.fillStyle = node.isMain ? "#ffdf2b" : active ? INK : node.isOuter ? "#7d7d79" : "#c4c4c0";
							ctx.fill();
							if (node.isMain || active) {
								ctx.lineWidth = 2 / zoom;
								ctx.strokeStyle = INK;
								ctx.stroke();
							}
						}}
						nodePointerAreaPaint={(node, color, ctx, zoom) => {
							ctx.fillStyle = color;
							ctx.beginPath();
							ctx.arc(node.x, node.y, (node.isOuter ? 7 : 13) / zoom, 0, 2 * Math.PI);
							ctx.fill();
						}}
						linkColor={(link) =>
							touches(link) ? "#ffdf2b" : link.isTrunk ? "#6e6320" : "#333333"
						}
						linkWidth={(link) => (touches(link) ? 1.5 : 1)}
						onNodeHover={setHovered}
						onNodeClick={(node) => !node.isMain && onPick(node)}
					/>
				)}
				{count > 0 && !around[view] && (
					<p
						role="status"
						className="absolute top-1 left-4 flex items-center gap-2 text-sm text-muted-foreground"
					>
						<Loader2 className="size-4 animate-spin" /> Adding the papers around
						these
					</p>
				)}
				{around[view]?.failed && (
					<Button
						variant="outline"
						size="sm"
						className="absolute top-1 left-3"
						onClick={() => setAround({ ...around, [view]: undefined })}
					>
						<RotateCw /> Load the wider network
					</Button>
				)}
				{hovered && (
					<div className="pointer-events-none absolute bottom-3 left-3 max-w-xs rounded-md bg-foreground px-3 py-2 text-sm text-background">
						<p className="line-clamp-3 font-semibold">{hovered.title}</p>
						<p className="text-background/75">
							{[hovered.authors?.[0]?.name, hovered.year]
								.filter(Boolean)
								.join(", ")}
						</p>
					</div>
				)}
			</div>

			{/* The same papers for keyboards and screen readers */}
			{count > 0 && (
				<details className="border-t text-sm">
					<summary className="px-4 py-2.5 font-semibold">
						List of {count} {count === 1 ? "paper" : "papers"}
					</summary>
					<p className="px-4 pb-1.5 text-muted-foreground">
						The small dots are papers that these cite.
					</p>
					<ul className="max-h-48 overflow-y-auto px-2 pb-2">
						{graph.nodes.slice(1, count + 1).map((node) => (
							<li key={node.id}>
								<button
									type="button"
									onClick={() => onPick(node)}
									className="w-full rounded-md px-2 py-1.5 text-left hover:bg-accent"
								>
									{node.title}{" "}
									<span className="text-muted-foreground">{node.year}</span>
								</button>
							</li>
						))}
					</ul>
				</details>
			)}
		</section>
	);
}
