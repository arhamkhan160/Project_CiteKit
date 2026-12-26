from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth.dependencies import (
    get_current_user,
    owned_project,
    owned_thread,
    require_project,
)
from app.db.supabase import get_supabase
from app.schemas import (
    MessageResponse,
    ThreadCreate,
    ThreadResponse,
    ThreadSummary,
    ThreadUpdate,
)

router = APIRouter(prefix="/threads", tags=["Threads"])

PAGE_SIZE = 20


@router.post("/", response_model=ThreadResponse)
def create_thread(
    payload: ThreadCreate,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Create a new thread under a project owned by the current user."""
    require_project(supabase, payload.project_id, current_user["id"])
    return (
        supabase.table("thread")
        .insert(payload.model_dump(mode="json"))
        .execute()
        .data[0]
    )


@router.get("/project/{project_id}", response_model=List[ThreadSummary])
def get_project_threads(
    page: int = Query(1, ge=1),
    project: dict = Depends(owned_project),
    supabase=Depends(get_supabase),
):
    """Get a project's threads, 20 per page, most recently active first."""
    offset = (page - 1) * PAGE_SIZE
    return (
        supabase.table("thread")
        .select("thread_id, title, summary, updated_at")
        .eq("project_id", project["project_id"])
        .order("updated_at", desc=True)
        .range(offset, offset + PAGE_SIZE - 1)
        .execute()
        .data
    )


@router.get("/{thread_id}", response_model=ThreadResponse)
def get_thread(thread: dict = Depends(owned_thread)):
    """Get a single thread."""
    return thread


@router.patch("/{thread_id}", response_model=ThreadResponse)
def update_thread(
    payload: ThreadUpdate,
    thread: dict = Depends(owned_thread),
    supabase=Depends(get_supabase),
):
    """Update a thread's title."""
    update_data = payload.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")

    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    return (
        supabase.table("thread")
        .update(update_data)
        .eq("thread_id", thread["thread_id"])
        .execute()
        .data[0]
    )


@router.delete("/{thread_id}", response_model=MessageResponse)
def delete_thread(
    thread: dict = Depends(owned_thread), supabase=Depends(get_supabase)
):
    """Delete a thread (cascades to its chats)."""
    supabase.table("thread").delete().eq("thread_id", thread["thread_id"]).execute()
    return MessageResponse(message="Thread deleted successfully")
