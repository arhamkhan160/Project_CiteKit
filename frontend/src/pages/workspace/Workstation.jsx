import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Pencil } from "lucide-react";
import { Group, Panel, Separator } from "react-resizable-panels";
import api, { errorMessage } from "@/api";
import { AppShell } from "@/components/app-shell";
import { ErrorNote } from "@/components/error-note";
import PaperDetails from "@/components/paper-details";
import { ProjectForm } from "@/components/project-form";
import SavedPapersPanel from "@/components/saved-papers-panel";
import SearchChat from "@/components/search-chat";
import { Button } from "@/components/ui/button";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";

export default function Workstation() {
	const { projectId } = useParams();
	// A new project starts with fresh state
	return <Workspace key={projectId} projectId={projectId} />;
}

function Workspace({ projectId }) {
	const isMobile = useIsMobile();
	const [project, setProject] = useState(null);
	const [error, setError] = useState("");
	const [chats, setChats] = useState([]);
	const [chatsLoading, setChatsLoading] = useState(true);
	// In the address, so reload, back and bookmarks keep the open search
	const [params, setParams] = useSearchParams();
	const threadId = params.get("search");
	const setThreadId = (id, options) =>
		setParams(id ? { search: id } : {}, options);
	const [openPaper, setOpenPaper] = useState(null);
	const [tab, setTab] = useState("search");

	const loadProject = useCallback(async () => {
		try {
			setProject((await api.get(`/projects/${projectId}`)).data);
			setError("");
		} catch (err) {
			setError(errorMessage(err, "Could not load this project."));
		}
	}, [projectId]);

	const loadChats = useCallback(async () => {
		try {
			setChats((await api.get(`/threads/project/${projectId}`)).data);
		} catch (err) {
			setError(errorMessage(err, "Could not load your searches."));
		} finally {
			setChatsLoading(false);
		}
	}, [projectId]);

	useEffect(() => {
		loadProject();
		loadChats();
	}, [loadProject, loadChats]);

	// The citation map's code is large, so fetch it before a paper is opened
	useEffect(() => {
		const timer = setTimeout(
			() => import("@/components/citation-graph").catch(() => {}),
			1500,
		);
		return () => clearTimeout(timer);
	}, []);

	const saved = project?.references ?? [];
	const savedDois = new Set(saved.map((paper) => paper.doi.toLowerCase()));

	const savePaper = async (paper) => {
		await api.post(`/projects/${projectId}/references`, {
			doi: paper.doi,
			title: paper.title || "Untitled",
			author: paper.author,
			abstract: paper.abstract,
			year: paper.year,
		});
		await loadProject();
	};

	const removePaper = async (paper) => {
		await api.delete(
			`/projects/${projectId}/references/${encodeURI(paper.doi)}`,
		);
		await loadProject();
	};

	const deleteChat = async (id) => {
		await api.delete(`/threads/${id}`);
		if (id === threadId) setThreadId(null, { replace: true });
		await loadChats();
	};

	const search = (
		<SearchChat
			projectId={projectId}
			threadId={threadId}
			onThreadCreated={(id) => {
				setThreadId(id, { replace: true });
				loadChats();
			}}
			savedDois={savedDois}
			onSave={savePaper}
			onOpen={setOpenPaper}
		/>
	);
	const savedPanel = (
		<SavedPapersPanel
			projectId={projectId}
			papers={saved}
			loading={!project && !error}
			onOpen={setOpenPaper}
		/>
	);

	return (
		<AppShell
			title={project?.title ?? "Project"}
			sidebar={{
				chats,
				loading: chatsLoading,
				activeId: threadId,
				onSelect: (id) => {
					setThreadId(id);
					setTab("search");
				},
				onNewChat: () => {
					setThreadId(null);
					setTab("search");
				},
				onDelete: deleteChat,
			}}
			actions={
				<>
					{project && (
						<ProjectForm project={project} onSaved={setProject}>
							<Button variant="ghost" size="icon" aria-label="Edit project">
								<Pencil />
							</Button>
						</ProjectForm>
					)}
					{isMobile && (
						<div role="group" aria-label="View" className="flex gap-1">
							{[
								["search", "Search"],
								["saved", `Saved (${saved.length})`],
							].map(([value, label]) => (
								<Button
									key={value}
									variant="ghost"
									aria-pressed={tab === value}
									className={cn("px-3", tab === value && "bg-accent")}
									onClick={() => setTab(value)}
								>
									{label}
								</Button>
							))}
						</div>
					)}
				</>
			}
		>
			{error && (
				<div className="flex flex-wrap items-center gap-3 border-b p-3">
					<ErrorNote>{error}</ErrorNote>
					<Button
						variant="outline"
						onClick={() => {
							loadProject();
							loadChats();
						}}
					>
						Try again
					</Button>
					<Button variant="outline" asChild>
						<Link to="/dashboard">All projects</Link>
					</Button>
				</div>
			)}

			{isMobile ? (
				<>
					{/* Both stay mounted so switching keeps a running search */}
					<div className={cn("min-h-0 flex-1", tab !== "search" && "hidden")}>
						{search}
					</div>
					<div className={cn("min-h-0 flex-1", tab !== "saved" && "hidden")}>
						{savedPanel}
					</div>
				</>
			) : (
				<Group orientation="horizontal" className="min-h-0 flex-1">
					<Panel defaultSize="68%" minSize="40%">
						{search}
					</Panel>
					<Separator className="w-px bg-border outline-offset-0 transition-colors hover:bg-foreground data-[separator=active]:bg-foreground" />
					<Panel defaultSize="32%" minSize="22%">
						{savedPanel}
					</Panel>
				</Group>
			)}

			<PaperDetails
				paper={openPaper}
				savedDois={savedDois}
				onSave={savePaper}
				onRemove={removePaper}
				onClose={() => setOpenPaper(null)}
			/>
		</AppShell>
	);
}
