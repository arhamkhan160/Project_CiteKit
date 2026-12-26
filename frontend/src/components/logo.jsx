import { cn } from "@/lib/utils";

// A page with one highlighted line
export function Logo({ className }) {
	return (
		<span className={cn("inline-flex items-center gap-2", className)}>
			<svg viewBox="0 0 24 24" className="size-6 shrink-0" aria-hidden="true">
				<rect x="3" y="1.5" width="18" height="21" rx="3" fill="#161616" />
				<path d="M7 7h10M7 17h6" stroke="#fff" strokeWidth="1.75" />
				<rect x="6" y="9.75" width="12" height="4.5" fill="#ffdf2b" />
			</svg>
			<span className="text-base font-bold tracking-tight">CiteKit</span>
		</span>
	);
}
