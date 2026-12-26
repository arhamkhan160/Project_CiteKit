import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import api, { errorMessage } from "@/api";
import { ErrorNote } from "@/components/error-note";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const MAX_NODES = 50;
const INK = "#161616";

function buildGraph(paper, view) {
	const nodes = [
		{ ...paper, id: paper.paper_id, isMain: true, fx: 0, fy: 0, references: null, citations: null },
	];
	const seen = new Set([paper.paper_id]);
	for (const item of (paper[view] ?? []).slice(0, MAX_NODES)) {
		if (!item.paper_id || seen.has(item.paper_id)) continue;
		seen.add(item.paper_id);
		nodes.push({ ...item, id: item.paper_id });
	}
	return {
		nodes,
		links: nodes
			.slice(1)
			.map((node) => ({ source: paper.paper_id, target: node.id })),
	};
}

// The papers this one cites, or that cite it. Click a dot to read about it.
export default function CitationGraph({ doi, pickedId, onPick }) {
	const [view, setView] = useState("references");
	const [paper, setPaper] = useState(null);
	const [error, setError] = useState("");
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
				else setError("Semantic Scholar has no citation data for this paper.");
			})
			.catch((err) => {
				if (current) setError(errorMessage(err, "Could not load the map."));
			});
		return () => {
			current = false;
		};
	}, [doi]);

	useEffect(() => {
		graphRef.current?.zoomToFit(0, 48);
	}, [size]);

	const graph = useMemo(() => paper && buildGraph(paper, view), [paper, view]);
	const count = graph ? graph.nodes.length - 1 : 0;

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
						onClick={() => setView(value)}
					>
						{label}
					</Button>
				))}
			</div>

			<div ref={boxRef} className="relative min-h-0 flex-1 overflow-hidden">
				{error && (
					<div className="p-3">
						<ErrorNote>{error}</ErrorNote>
					</div>
				)}
				{!paper && !error && (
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
						key={view}
						ref={graphRef}
						graphData={graph}
						width={size.width}
						height={size.height}
						// Laid out before the first frame, so nothing jiggles
						warmupTicks={120}
						cooldownTicks={0}
						onEngineStop={() => graphRef.current?.zoomToFit(0, 48)}
						nodeLabel={() => ""}
						nodeCanvasObject={(node, ctx, zoom) => {
							// Divided by the zoom: dots keep their size on screen
							const active = node === hovered || node.id === pickedId;
							ctx.beginPath();
							ctx.arc(node.x, node.y, (node.isMain ? 13 : 7) / zoom, 0, 2 * Math.PI);
							ctx.fillStyle = node.isMain ? "#ffdf2b" : active ? INK : "#8d8d89";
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
							ctx.arc(node.x, node.y, 14 / zoom, 0, 2 * Math.PI);
							ctx.fill();
						}}
						linkColor={(link) =>
							link.target === hovered || link.target.id === pickedId
								? INK
								: "#cfcfcb"
						}
						onNodeHover={setHovered}
						onNodeClick={(node) => !node.isMain && onPick(node)}
					/>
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
						List of {count} papers
					</summary>
					<ul className="max-h-48 overflow-y-auto px-2 pb-2">
						{graph.nodes.slice(1).map((node) => (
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
