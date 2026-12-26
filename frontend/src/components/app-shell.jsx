import { AppSidebar } from "@/components/app-sidebar";
import {
	SidebarInset,
	SidebarProvider,
	SidebarTrigger,
} from "@/components/ui/sidebar";

export function AppShell({ title, actions, sidebar, children }) {
	return (
		<SidebarProvider className="h-svh" style={{ "--sidebar-width": "15rem" }}>
			<AppSidebar {...sidebar} />
			<SidebarInset className="min-w-0 overflow-hidden border bg-card">
				<header className="flex h-12 shrink-0 items-center gap-2 border-b px-3">
					<SidebarTrigger className="size-9" />
					<h1 className="min-w-0 truncate text-sm font-semibold">{title}</h1>
					<div className="ml-auto flex shrink-0 items-center gap-2">
						{actions}
					</div>
				</header>
				{children}
			</SidebarInset>
		</SidebarProvider>
	);
}
