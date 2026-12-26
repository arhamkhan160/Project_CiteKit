import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowRight, Github, Plus } from "lucide-react";
import { Logo } from "@/components/logo";
import { PaperAnswer } from "@/components/paper-chat";
import { PaperRow } from "@/components/paper-row";
import { ReviewText } from "@/components/project-review";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { useTitle } from "@/hooks/use-title";
import { cn } from "@/lib/utils";
// Real output of the app: one search, one question and one review. Only
// shortened: two of the review's six statements are left out
import demo from "./demo.json";

const CitationScene = lazy(() => import("./CitationScene"));

const wrap = "mx-auto w-full max-w-7xl px-5 md:px-8";
const heading =
	"text-3xl leading-[1.08] font-bold tracking-[-0.025em] md:text-[2.75rem]";
const lead = "max-w-[42ch] text-base leading-relaxed text-pretty text-muted-foreground";

const REPO = "https://github.com/Muhtasim-Zawad/Project_CiteKit";

function StartButton({ className, variant, children = "Create an account" }) {
	const { user } = useAuth();
	return (
		<Button asChild size="lg" variant={variant} className={className}>
			<Link to={user ? "/dashboard" : "/auth/signup"}>
				{user ? "Open your projects" : children} <ArrowRight />
			</Link>
		</Button>
	);
}

function Header() {
	const { user } = useAuth();
	return (
		<header className="sticky top-0 z-20 bg-background">
			<div className={cn(wrap, "flex h-14 items-center gap-8")}>
				<Link to="/" aria-label="CiteKit home" className="flex h-11 items-center">
					<Logo />
				</Link>
				<div className="ml-auto flex items-center gap-2">
					{user ? (
						<Button asChild className="h-10">
							<Link to="/dashboard">Open projects</Link>
						</Button>
					) : (
						<>
							<Button asChild variant="ghost" className="h-10">
								<Link to="/auth/login">Log in</Link>
							</Button>
							<Button asChild className="h-10">
								<Link to="/auth/signup">Sign up</Link>
							</Button>
						</>
					)}
				</div>
			</div>
		</header>
	);
}

const STEPS = [
	{ id: "network", key: "Network" },
	{
		id: "search",
		key: "Search",
		title: "Ranked papers, each with a reason",
		text: `One question became ${demo.terms.length} searches. In ${demo.seconds} seconds, every paper had a score from 0 to 100.`,
		detail: (
			<>
				<p>{demo.question}</p>
				<ol>
					{demo.results.map((paper) => (
						<PaperRow key={paper.doi} paper={paper} />
					))}
				</ol>
			</>
		),
	},
	{
		id: "ask",
		key: "Ask",
		title: "Answers with the page number",
		text: "CiteKit reads the open-access PDF and quotes the lines it used. A quote that is not in the paper is dropped.",
		detail: <PaperAnswer turn={demo.answer} />,
	},
	{
		id: "review",
		key: "Review",
		title: "A review draft from your saved papers",
		text: "Each statement is numbered to its papers, and a second AI pass removes what the abstracts do not support. Export the list as BibTeX.",
		detail: <ReviewText review={demo.review} />,
	},
];

function Intro() {
	return (
		<>
			<h1 className="enter max-w-[15ch] text-[2.5rem] max-[359px]:text-[2.1rem] leading-[1.02] font-extrabold tracking-[-0.035em] md:text-7xl">
				Literature search that{" "}
				<span className="hl hl-enter">quotes its sources</span>
			</h1>
			<p
				className="enter mt-5 max-w-[42ch] text-base leading-relaxed text-pretty text-muted-foreground md:text-lg"
				style={{ "--enter-delay": "60ms" }}
			>
				For students and researchers. Ask a question, get ranked papers, then
				question any of them.
			</p>
			<div
				className="enter mt-6 flex flex-wrap gap-3"
				style={{ "--enter-delay": "110ms" }}
			>
				<StartButton />
				<Button asChild size="lg" variant="outline">
					<a href="#search">
						See how <ArrowDown />
					</a>
				</Button>
			</div>
		</>
	);
}

// Four scroll steps over one pinned 3D stage. Without WebGL, or on
// a very short screen, the same steps are plain sections that show their content as text.
function Story() {
	const track = useRef(null);
	const control = useRef(null);
	const [step, setStep] = useState(0);
	const [flat, setFlat] = useState(
		() => matchMedia("(max-height: 540px)").matches, // a phone on its side
	);
	const fail = useCallback(() => setFlat(true), []);

	// The page loads after the browser has looked for the link's target
	useEffect(() => {
		if (location.hash)
			document
				.getElementById(location.hash.slice(1))
				?.scrollIntoView({ behavior: "instant" });
	}, []);

	useEffect(() => {
		if (flat) return;
		let current = 0;
		const read = () => {
			const { top, height } = track.current.getBoundingClientRect();
			const last = STEPS.length - 1;
			const at = Math.min(
				Math.max(((56 - top) / height) * STEPS.length, 0),
				last,
			);
			// The next step clicks in just past halfway, and holds a little on the way back
			if (Math.abs(at - current) > 0.54) current = Math.round(at);
			setStep(current);
			control.current?.(current, at - current);
		};
		const root = document.documentElement;
		root.classList.add("steps");
		read();
		addEventListener("scroll", read, { passive: true });
		addEventListener("resize", read);
		return () => {
			root.classList.remove("steps");
			removeEventListener("scroll", read);
			removeEventListener("resize", read);
		};
	}, [flat]);

	return (
		<div ref={track} className="relative">
			{!flat && (
				<div className="absolute inset-0">
					<div className="sticky top-14 h-[calc(100svh-3.5rem)] overflow-hidden">
						<div aria-hidden="true" className="absolute inset-0">
							<Suspense>
								<CitationScene control={control} onFail={fail} />
							</Suspense>
						</div>
						<nav
							aria-label="Steps"
							className="absolute inset-x-0 bottom-5 z-20 mx-auto flex w-fit gap-1.5 rounded-lg border bg-background p-1.5 pb-2.5"
						>
							{STEPS.map(({ id, key }, i) => (
								<a
									key={id}
									href={`#${id}`}
									aria-current={i === step ? "step" : undefined}
									className="key key-quiet flex h-11 min-w-16 items-center justify-center rounded-md bg-secondary px-3 text-sm font-semibold hover:bg-[#333] aria-[current=step]:bg-mark aria-[current=step]:text-ink md:h-9"
								>
									{key}
								</a>
							))}
						</nav>
					</div>
				</div>
			)}
			{STEPS.map(({ id, title, text, detail }, i) => (
				<section
					key={id}
					id={id}
					className={cn(
						"pointer-events-none relative z-10",
						flat ? "py-14" : "step h-[calc(100svh-3.5rem)] overflow-hidden",
					)}
				>
					<div
						className={cn(
							wrap,
							"transition-opacity duration-200",
							!flat && i !== step && "opacity-0",
							!flat && "h-full pt-8 md:pt-12",
							!flat && title &&
								"beside:flex beside:flex-col beside:justify-center beside:pt-0 beside:pb-20",
						)}
					>
						<div className="pointer-events-auto w-fit max-w-full">
							{title ? (
								<div className="space-y-4 beside:max-w-[min(24rem,34vw)]">
									<h2 className={heading}>{title}</h2>
									<p className={lead}>{text}</p>
								</div>
							) : (
								<Intro />
							)}
						</div>
						{detail && (
							<div className={flat ? "mt-8 max-w-3xl rounded-xl border bg-card p-5" : "sr-only"}>
								{detail}
							</div>
						)}
					</div>
				</section>
			))}
		</div>
	);
}

const QUESTIONS = [
	[
		"Where do the papers come from?",
		"Searches run on OpenAlex. CORE supplies links to open PDFs, Dimensions the citation counts, and Semantic Scholar the citation map.",
	],
	[
		"Does it read the whole paper?",
		"Yes, when an open-access PDF can be downloaded. Many papers have none. Then the answer comes from the abstract alone, and CiteKit says so.",
	],
	[
		"Can the answers be wrong?",
		"Yes. Quotes are matched against the paper by code, but the sentences around them, the relevance scores and the review drafts are written by an AI model. Open the page and check before you cite.",
	],
	[
		"What does it cost?",
		"There are no paid plans, and nothing asks for a card. The code is public on GitHub.",
	],
];

function Questions() {
	return (
		<section id="questions" className="relative border-t bg-background py-16 md:py-20">
			<div className={cn(wrap, "grid gap-8 lg:grid-cols-[4fr_7fr] lg:gap-16")}>
				<h2 className={heading}>Sources, limits and cost</h2>
				<div className="divide-y border-y">
					{QUESTIONS.map(([question, answer]) => (
						<details key={question} className="group">
							<summary className="flex list-none items-center justify-between gap-4 py-4 font-semibold [&::-webkit-details-marker]:hidden">
								{question}
								<Plus
									className="size-5 shrink-0 transition-transform duration-200 group-open:rotate-45"
									aria-hidden="true"
								/>
							</summary>
							<p className="max-w-[65ch] pb-5 leading-relaxed text-muted-foreground">
								{answer}
							</p>
						</details>
					))}
				</div>
			</div>
		</section>
	);
}

function Close() {
	return (
		<footer className="border-t">
			<div className={cn(wrap, "flex flex-col gap-14 pt-16 pb-6 md:pt-20")}>
				<div className="flex flex-col items-start gap-8 md:flex-row md:items-end md:justify-between">
					<h2 className="max-w-[16ch] text-4xl leading-[1.05] font-bold tracking-[-0.03em] md:text-6xl">
						Your next search, with <span className="hl">evidence</span>
					</h2>
					<StartButton />
				</div>
				<div className="flex flex-wrap items-center justify-between gap-4 border-t pt-4 text-sm text-muted-foreground">
					<p>CiteKit</p>
					<a
						href={REPO}
						target="_blank"
						rel="noreferrer"
						className="inline-flex min-h-11 items-center gap-2 underline-offset-4 hover:text-foreground hover:underline"
					>
						<Github className="size-4" /> Source code on GitHub
					</a>
				</div>
			</div>
		</footer>
	);
}

export default function LandingPage() {
	useTitle();
	return (
		<>
			<a
				href="#main"
				className="fixed top-2 left-2 z-30 -translate-y-20 rounded-md bg-foreground px-4 py-3 text-sm font-semibold text-background focus:translate-y-0"
			>
				Skip to content
			</a>
			<Header />
			<main id="main">
				<Story />
				<Questions />
			</main>
			<Close />
		</>
	);
}
