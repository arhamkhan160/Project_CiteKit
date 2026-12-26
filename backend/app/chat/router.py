import logging
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from app.agent.Librarian_agent import METRIC_FIELDS, SearchUnavailable, find_papers
from app.auth.dependencies import get_current_user, owned_thread, require_thread
from app.db.supabase import get_admin, get_supabase
from app.schemas import ChatCreate, ChatResponse
from app.services import vector_store
from app.services.embeddings import embed_texts, paper_text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])

# ponytail: counts saved chats, so parallel requests or deleted threads can
# slip past it; use a counter table if someone abuses that
SEARCHES_PER_HOUR = 30
CONTEXT_QUERIES = 3  # earlier queries given to the model, for follow-ups

CHAT_FIELDS = (
    "*, chat_results(id, doi, score, rank_score, critic_reasoning, "
    "reference(title, author, abstract, year, download_url, "
    f"reference_metrics({', '.join(METRIC_FIELDS)})))"
)


def _check_search_limit(supabase, user_id: str) -> None:
    hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    used = (
        supabase.table("chat")
        .select("id, thread!inner(projects!inner(user_id))", count="exact")
        .eq("thread.projects.user_id", user_id)
        .gte("created_at", hour_ago.isoformat())
        .limit(1)
        .execute()
        .count
    )
    if (used or 0) >= SEARCHES_PER_HOUR:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Limit of {SEARCHES_PER_HOUR} searches per hour reached. Try again later.",
        )


def _save_papers(papers: list[dict]) -> None:
    """Papers are shared between users, so only the server may write them."""
    admin = get_admin()
    admin.table("reference").upsert([
        {k: p[k] for k in ("doi", "title", "author", "abstract", "year", "download_url")}
        for p in papers
    ]).execute()

    now = datetime.now(timezone.utc).isoformat()
    metrics = [
        {
            "doi": p["doi"],
            "updated_at": now,
            **{field: p["dimensions_metrics"].get(field) for field in METRIC_FIELDS},
        }
        for p in papers
        if p["dimensions_metrics"]
    ]
    if metrics:
        admin.table("reference_metrics").upsert(metrics).execute()


def _remember_papers(papers: list[dict]) -> None:
    """Add papers to the vector database, so later searches can find them."""
    try:
        vector_store.save_papers(
            [p["doi"] for p in papers], embed_texts([paper_text(p) for p in papers])
        )
    except Exception:
        logger.exception("Saving paper vectors failed")


def _to_response(chat: dict) -> dict:
    """Flatten a chat row and its nested results, best paper first."""
    results = []
    for row in chat["chat_results"]:
        paper = row["reference"] or {}
        results.append({
            **paper,
            **row,
            "dimensions_metrics": paper.get("reference_metrics"),
        })
    results.sort(key=lambda r: (-(r["rank_score"] or 0), r["id"]))
    return {**chat, "results": results}


@router.post("/", response_model=ChatResponse)
def create_chat(
    payload: ChatCreate,
    background: BackgroundTasks,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Run the research pipeline for a query and save the results."""
    thread = require_thread(supabase, payload.thread_id, current_user["id"])
    thread_id = thread["thread_id"]
    _check_search_limit(supabase, current_user["id"])

    previous = (
        supabase.table("chat")
        .select("query")
        .eq("thread_id", thread_id)
        .order("created_at", desc=True)
        .limit(CONTEXT_QUERIES)
        .execute()
        .data
    )
    try:
        found = find_papers(payload.query, [row["query"] for row in reversed(previous)])
    except SearchUnavailable:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Paper search is unavailable right now. Please try again shortly.",
        )
    papers = found["results"]

    if papers:
        _save_papers(papers)
        background.add_task(_remember_papers, papers)
    chat = (
        supabase.table("chat")
        .insert({
            "thread_id": thread_id,
            "query": payload.query,
            "search_terms": found["search_terms"],
        })
        .execute()
        .data[0]
    )
    ids = {}
    if papers:
        rows = (
            supabase.table("chat_results")
            .insert([
                {
                    "chat_id": chat["id"],
                    **{k: p[k] for k in ("doi", "score", "rank_score", "critic_reasoning")},
                }
                for p in papers
            ])
            .execute()
            .data
        )
        ids = {row["doi"]: row["id"] for row in rows}

    # Keeps the "recent" lists in order
    now = {"updated_at": datetime.now(timezone.utc).isoformat()}
    supabase.table("thread").update(now).eq("thread_id", thread_id).execute()
    supabase.table("projects").update(now).eq(
        "project_id", thread["project_id"]
    ).execute()

    return {**chat, "results": [{**p, "id": ids.get(p["doi"])} for p in papers]}


@router.get("/{thread_id}", response_model=List[ChatResponse])
def get_thread_chats(
    thread: dict = Depends(owned_thread), supabase=Depends(get_supabase)
):
    """Get all chats of a thread with full results, oldest first."""
    chats = (
        supabase.table("chat")
        .select(CHAT_FIELDS)
        .eq("thread_id", thread["thread_id"])
        .order("created_at")
        .execute()
        .data
    )
    return [_to_response(chat) for chat in chats]


@router.get("/{thread_id}/{chat_id}", response_model=ChatResponse)
def get_chat_detail(
    chat_id: int,
    thread: dict = Depends(owned_thread),
    supabase=Depends(get_supabase),
):
    """Get a single chat with full results."""
    chats = (
        supabase.table("chat")
        .select(CHAT_FIELDS)
        .eq("id", chat_id)
        .eq("thread_id", thread["thread_id"])
        .execute()
        .data
    )
    if not chats:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return _to_response(chats[0])
