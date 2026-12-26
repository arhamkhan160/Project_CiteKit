import { TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

export function ErrorNote({ children, className }) {
	if (!children) return null;
	return (
		<p
			role="alert"
			className={cn(
				"flex items-start gap-2 rounded-md border border-foreground/40 bg-card px-3 py-2 text-sm",
				className,
			)}
		>
			<TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
			{children}
		</p>
	);
}
