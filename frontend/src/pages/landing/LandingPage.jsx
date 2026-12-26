import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowRight, Github, Plus } from "lucide-react";
import { Logo } from "@/components/logo";
import { PaperAnswer } from "@/components/paper-chat";
import { PaperRow } from "@/components/paper-row";
import { ReviewText } from "@/components/project-review";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";
// Real output of the app: one search, one question and one review. Only
// shortened: two of the review's six statements are left out
import demo from "./demo.json";

const CitationScene = lazy(() => import("./CitationScene"));

const wrap = "mx-auto w-full max-w-7xl px-5 md:px-8";
const heading =
	"text-3xl leading-[1.08] font-bold tracking-[-0.025em] md:text-[2.75rem]";
const lead = "max-w-[46ch] text-base leading-relaxed text-muted-foreground";
const frame = "rounded-xl border bg-card";

const REPO = "https://github.com/Muhtasim-Zawad/Project_CiteKit";
const NAV = [
	["#search", "Search"],
	["#ask", "Ask a paper"],
	["#review", "Review"],
	["#questions", "Questions"],
];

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
		<header className="sticky top-0 z-20 border-b bg-background">
			<div className={cn(wrap, "flex h-14 items-center gap-8")}>
				<Link to="/" aria-label="CiteKit home" className="flex h-11 items-center">
					<Logo />
				</Link>
				<nav aria-label="Page" className="hidden gap-1 md:flex">
					{NAV.map(([href, label]) => (
						<Button key={href} asChild variant="ghost" className="px-3 font-medium">
							<a href={href}>{label}</a>
						</Button>
					))}
				</nav>
				<div className="ml-auto flex gap-1">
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

function Hero() {
	return (
		<section className="relative flex min-h-[calc(100svh-3.5rem)] flex-col overflow-hidden">
			<div className={cn(wrap, "relative z-10 pt-10 md:pt-14")}>
				<h1 className="enter max-w-[15ch] text-[2.6rem] leading-[1.02] font-extrabold tracking-[-0.035em] md:text-7xl">
					Literature search that{" "}
					<span className="hl hl-enter">quotes its sources</span>
				</h1>
				<p
					className="enter mt-5 max-w-[50ch] text-base leading-relaxed md:text-lg"
					style={{ "--enter-delay": "60ms" }}
				>
					For students and researchers. Ask a question, get papers ranked by
					relevance, then question any paper. Quotes are matched against its
					text before you see them.
				</p>
				<div
					className="enter mt-6 flex flex-wrap gap-2"
					style={{ "--enter-delay": "110ms" }}
				>
					<StartButton />
					<Button asChild size="lg" variant="outline">
						<a href="#search">
							See a real search <ArrowDown />
						</a>
					</Button>
				</div>
			</div>
			<div
				role="img"
				aria-label="Index cards for the 39 papers cited by “Attention Is All You Need”, filed by year from 1993 to 2017, with lines for the citations between them"
				className="relative min-h-72 flex-1 md:absolute md:inset-x-0 md:bottom-0 md:h-[74%]"
			>
				<Suspense>
					<CitationScene />
				</Suspense>
			</div>
		</section>
	);
}

function Section({ id, className, children }) {
	return (
		<section id={id} className={cn("border-t py-16 md:py-24", className)}>
			<div className={wrap}>{children}</div>
		</section>
	);
}

function SearchSection() {
	return (
		<Section id="search">
			<div className="grid gap-10 *:min-w-0 lg:grid-cols-[4fr_7fr] lg:gap-16">
				<div className="space-y-5 lg:sticky lg:top-24 lg:self-start">
					<h2 className={heading}>Ranked papers, each with a reason</h2>
					<p className={lead}>
						This search ran on {demo.date} and took {demo.seconds} seconds.
						CiteKit turned one question into {demo.terms.length} searches, then
						scored every paper from 0 to 100.
					</p>
					<ul className="space-y-1.5 text-sm">
						{demo.terms.map((term) => (
							<li key={term} className="flex gap-2">
								<Plus
									className="mt-0.5 size-4 shrink-0 text-muted-foreground"
									aria-hidden="true"
								/>
								{term}
							</li>
						))}
					</ul>
				</div>
				<div className={frame}>
					<p className="border-b px-4 py-3.5 text-lg leading-snug font-bold">
						{demo.question}
					</p>
					<ol className="divide-y">
						{demo.results.map((paper) => (
							<PaperRow key={paper.doi} paper={paper} />
						))}
					</ol>
				</div>
			</div>
		</Section>
	);
}

// Grey bars stand for the rest of the page's text
function Bars({ widths }) {
	return widths.map((width, i) => (
		<div
			key={i}
			className="h-2 rounded-[1px] bg-secondary"
			style={{ width: `${width}%` }}
		/>
	));
}

// Page 7 of the paper. The quotes get highlighted when it comes into view.
function PaperPage() {
	const ref = useRef(null);
	const [drawn, setDrawn] = useState(false);

	useEffect(() => {
		const observer = new IntersectionObserver(
			([entry]) => {
				if (!entry.isIntersecting) return;
				setDrawn(true);
				observer.disconnect();
			},
			{ threshold: 0.45 },
		);
		observer.observe(ref.current);
		return () => observer.disconnect();
	}, []);

	const [hardware, base, big] = demo.answer.quotes.map(({ quote }, i) => (
		<span
			key={quote}
			className="hl text-[0.9375rem] leading-relaxed"
			data-drawn={drawn}
			style={{ "--hl-delay": `${i * 350}ms` }}
		>
			{quote}
		</span>
	));

	return (
		<div
			ref={ref}
			className="mx-auto flex w-full max-w-lg flex-col gap-3 border bg-card px-7 py-9 shadow-[0_18px_40px_-24px_rgb(0_0_0/0.35)] md:px-11"
		>
			<p className="mb-3 text-center text-sm font-bold">
				Attention Is All You Need
			</p>
			<Bars widths={[100, 97, 100, 62]} />
			<p className="mt-3 text-sm font-bold">5.2 Hardware and Schedule</p>
			<p>{hardware}</p>
			<Bars widths={[100, 94]} />
			<p>{base}</p>
			<Bars widths={[98, 71]} />
			<p>{big}</p>
			<div className="h-3" />
			<Bars widths={[34, 100, 96, 100, 88, 100, 47]} />
			<p className="mt-4 text-center text-sm text-muted-foreground tabular-nums">
				7
			</p>
		</div>
	);
}

function AskSection() {
	return (
		<Section id="ask" className="bg-secondary">
			<div className="grid items-center gap-10 *:min-w-0 lg:grid-cols-2 lg:gap-16">
				<PaperPage />
				<div className="space-y-6 max-lg:order-first">
					<h2 className={heading}>Answers with the page number</h2>
					<p className={lead}>
						CiteKit reads the open-access PDF and quotes the lines it used. A
						quote that is not in the paper is dropped, and an answer left
						without one carries a warning.
					</p>
					<div className={cn(frame, "p-5")}>
						<PaperAnswer turn={demo.answer} />
					</div>
				</div>
			</div>
		</Section>
	);
}

// From the export of the same papers, without the author and ISSN lines
const BIBTEX = `@article{Lam_2021,
  title={Sleep-Dependent Memory in Older
    People With and Without MCI: The
    Relevance of Sleep Microarchitecture,
    OSA, Hippocampal Subfields, and
    Episodic Memory},
  journal={Cerebral Cortex},
  volume={31}, number={6},
  DOI={10.1093/cercor/bhaa406},
  year={2021}
}`;

function ReviewSection() {
	return (
		<Section id="review">
			<div className="grid gap-10 *:min-w-0 lg:grid-cols-[7fr_4fr] lg:gap-16">
				<div className={cn(frame, "p-5 md:p-7 max-lg:order-last")}>
					<ReviewText review={demo.review} />
				</div>
				<div className="space-y-5">
					<h2 className={heading}>A review draft from your saved papers</h2>
					<p className={lead}>
						Findings, disagreements, methods and open questions, each statement
						numbered to its papers. A second AI pass removes what the abstracts
						do not support.
					</p>
					<p className={lead}>
						Take the list with you as BibTeX for LaTeX, Zotero or Mendeley.
					</p>
					<pre className={cn(frame, "overflow-x-auto p-4 font-mono text-xs leading-relaxed")}>
						{BIBTEX}
					</pre>
				</div>
			</div>
		</Section>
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
		<Section id="questions">
			<div className="grid gap-8 lg:grid-cols-[4fr_7fr] lg:gap-16">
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
		</Section>
	);
}

function Close() {
	return (
		<footer className="bg-foreground text-background">
			<div className={cn(wrap, "flex flex-col gap-24 pt-20 pb-8 md:pt-28")}>
				<div className="flex flex-col items-start gap-8 md:flex-row md:items-end md:justify-between">
					<h2 className="max-w-[16ch] text-4xl leading-[1.05] font-bold tracking-[-0.03em] md:text-6xl">
						Your next search, with <span className="hl">evidence</span>
					</h2>
					<StartButton className="bg-mark text-foreground hover:bg-background" />
				</div>
				<div className="flex flex-wrap items-center justify-between gap-4 border-t border-background/25 pt-6 text-sm">
					<p>CiteKit</p>
					<a
						href={REPO}
						target="_blank"
						rel="noreferrer"
						className="inline-flex min-h-11 items-center gap-2 underline-offset-4 outline-background hover:underline"
					>
						<Github className="size-4" /> Source code on GitHub
					</a>
				</div>
			</div>
		</footer>
	);
}

export default function LandingPage() {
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
				<Hero />
				<SearchSection />
				<AskSection />
				<ReviewSection />
				<Questions />
			</main>
			<Close />
		</>
	);
}
