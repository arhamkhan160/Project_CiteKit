import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
	ArrowLeft,
	ChevronsUpDown,
	FolderOpen,
	LogOut,
	MessageSquare,
	Plus,
	Trash2,
	UserRound,
} from "lucide-react";
import { ConfirmDelete } from "@/components/confirm-delete";
import { Logo } from "@/components/logo";
import { NewProject } from "@/components/new-project";
import { ProfileDialog } from "@/components/profile-dialog";
import { Button } from "@/components/ui/button";
import {
	DropdownMenu,
	DropdownMenuContent,
	DropdownMenuItem,
	DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
	Sidebar,
	SidebarContent,
	SidebarFooter,
	SidebarGroup,
	SidebarGroupLabel,
	SidebarHeader,
	SidebarMenu,
	SidebarMenuAction,
	SidebarMenuButton,
	SidebarMenuItem,
	SidebarMenuSkeleton,
	useSidebar,
} from "@/components/ui/sidebar";
import { useAuth } from "@/context/AuthContext";

function UserMenu() {
	const { user, logout } = useAuth();
	const navigate = useNavigate();
	const [profileOpen, setProfileOpen] = useState(false);

	return (
		<>
			<DropdownMenu>
				<DropdownMenuTrigger asChild>
					<SidebarMenuButton size="lg">
						<span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-foreground text-sm font-bold text-background uppercase">
							{(user?.name || user?.email || "?")[0]}
						</span>
						<span className="grid min-w-0 flex-1 leading-tight">
							<span className="truncate font-semibold">{user?.name}</span>
							<span className="truncate text-xs text-muted-foreground">
								{user?.email}
							</span>
						</span>
						<ChevronsUpDown className="ml-auto" />
					</SidebarMenuButton>
				</DropdownMenuTrigger>
				<DropdownMenuContent
					side="top"
					className="w-(--radix-dropdown-menu-trigger-width)"
				>
					<DropdownMenuItem onSelect={() => setProfileOpen(true)}>
						<UserRound /> Account
					</DropdownMenuItem>
					<DropdownMenuItem
						onSelect={async () => {
							await logout();
							navigate("/");
						}}
					>
						<LogOut /> Log out
					</DropdownMenuItem>
				</DropdownMenuContent>
			</DropdownMenu>
			<ProfileDialog open={profileOpen} onOpenChange={setProfileOpen} />
		</>
	);
}

// `chats` is given inside a project and null on the project list
export function AppSidebar({
	chats = null,
	loading = false,
	activeId = null,
	onSelect,
	onNewChat,
	onDelete,
}) {
	const { setOpenMobile } = useSidebar();
	const [toDelete, setToDelete] = useState(null);

	const choose = (action) => {
		action();
		setOpenMobile(false);
	};

	return (
		<Sidebar variant="inset">
			<SidebarHeader className="gap-3">
				<Link to="/dashboard" aria-label="CiteKit projects" className="p-1.5">
					<Logo />
				</Link>
				{chats ? (
					<Button onClick={() => choose(onNewChat)}>
						<Plus /> New search
					</Button>
				) : (
					<NewProject>
						<Button>
							<Plus /> New project
						</Button>
					</NewProject>
				)}
			</SidebarHeader>

			<SidebarContent>
				<SidebarGroup>
					<SidebarMenu>
						<SidebarMenuItem>
							<SidebarMenuButton asChild isActive={!chats}>
								<Link to="/dashboard">
									{chats ? <ArrowLeft /> : <FolderOpen />}
									<span>{chats ? "All projects" : "Projects"}</span>
								</Link>
							</SidebarMenuButton>
						</SidebarMenuItem>
					</SidebarMenu>
				</SidebarGroup>

				{chats && (
					<SidebarGroup>
						<SidebarGroupLabel>Searches</SidebarGroupLabel>
						<SidebarMenu>
							{loading && [1, 2, 3].map((n) => <SidebarMenuSkeleton key={n} />)}
							{!loading && chats.length === 0 && (
								<li className="px-2 text-sm text-muted-foreground">
									Your searches appear here.
								</li>
							)}
							{chats.map((chat) => {
								const title =
									chat.title ||
									`Search of ${new Date(chat.updated_at).toLocaleDateString()}`;
								return (
									<SidebarMenuItem key={chat.thread_id}>
										<SidebarMenuButton
											isActive={chat.thread_id === activeId}
											onClick={() => choose(() => onSelect(chat.thread_id))}
											title={title}
										>
											<MessageSquare />
											<span>{title}</span>
										</SidebarMenuButton>
										<SidebarMenuAction
											showOnHover
											aria-label={`Delete ${title}`}
											onClick={() => setToDelete({ ...chat, title })}
										>
											<Trash2 />
										</SidebarMenuAction>
									</SidebarMenuItem>
								);
							})}
						</SidebarMenu>
					</SidebarGroup>
				)}
			</SidebarContent>

			<SidebarFooter>
				<UserMenu />
			</SidebarFooter>

			<ConfirmDelete
				item={toDelete}
				kind="search"
				warning="and its results will be removed. Saved papers stay."
				onConfirm={(chat) => onDelete(chat.thread_id)}
				onClose={() => setToDelete(null)}
			/>
		</Sidebar>
	);
}
