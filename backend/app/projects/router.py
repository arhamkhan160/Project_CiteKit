from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.agent.reviewer_agent import MAX_PAPERS, review_papers
from app.auth.dependencies import get_current_user, owned_project
from app.db.supabase import get_admin, get_supabase
from app.schemas import (
    MessageResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectSummary,
    ProjectUpdate,
    ReferenceCreate,
    ReferenceResponse,
)
from app.services.bibtex import to_bibtex
from app.services.doi import normalize_doi
from app.services.llm import LLMUnavailable
from app.services.rate_limit import limit_ai_use

router = APIRouter(prefix="/projects", tags=["Projects"])

PAGE_SIZE = 10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _saved_references(supabase, project_id: str) -> list[dict]:
    rows = (
        supabase.table("project_reference")
        .select("add_time, reference(doi, title, author, abstract, year)")
        .eq("project_id", project_id)
        .order("add_time")
        .execute()
        .data
    )
    return [{**row["reference"], "add_time": row["add_time"]} for row in rows]


def _link_reference(supabase, project_id: str, doi: str) -> str:
    """Save a paper to a project; saving it again changes nothing."""
    now = _now()
    supabase.table("project_reference").upsert(
        {"project_id": project_id, "doi": doi, "add_time": now},
        ignore_duplicates=True,
    ).execute()
    _touch(supabase, project_id, now)
    return now


def _touch(supabase, project_id: str, now: str) -> None:
    supabase.table("projects").update({"updated_at": now}).eq(
        "project_id", project_id
    ).execute()


@router.post("/", response_model=ProjectResponse)
def create_project(
    project: ProjectCreate,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Create a new project for the current authenticated user."""
    return (
        supabase.table("projects")
        .insert({**project.model_dump(), "user_id": current_user["id"]})
        .execute()
        .data[0]
    )


@router.get("/recent", response_model=List[ProjectSummary])
def get_recent_projects(
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Get the 10 most recently updated projects for the current user."""
    return (
        supabase.table("projects")
        .select("project_id, title, description, updated_at")
        .eq("user_id", current_user["id"])
        .order("updated_at", desc=True)
        .limit(10)
        .execute()
        .data
    )


@router.get("/", response_model=List[ProjectSummary])
def get_user_projects(
    page: int = Query(1, ge=1),
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Get the current user's projects, 10 per page, newest first."""
    offset = (page - 1) * PAGE_SIZE
    return (
        supabase.table("projects")
        .select("project_id, title, description, updated_at")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .range(offset, offset + PAGE_SIZE - 1)
        .execute()
        .data
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project: dict = Depends(owned_project), supabase=Depends(get_supabase)):
    """Get a project with all its saved references."""
    return {
        **project,
        "references": _saved_references(supabase, project["project_id"]),
    }


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    changes: ProjectUpdate,
    project: dict = Depends(owned_project),
    supabase=Depends(get_supabase),
):
    """Update a project owned by the current user."""
    update_data = changes.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")

    project_id = project["project_id"]
    updated = (
        supabase.table("projects")
        .update({**update_data, "updated_at": _now()})
        .eq("project_id", project_id)
        .execute()
        .data[0]
    )
    return {**updated, "references": _saved_references(supabase, project_id)}


@router.delete("/{project_id}", response_model=MessageResponse)
def delete_project(
    project: dict = Depends(owned_project), supabase=Depends(get_supabase)
):
    """Delete a project owned by the current user."""
    supabase.table("projects").delete().eq(
        "project_id", project["project_id"]
    ).execute()
    return MessageResponse(message="Project deleted successfully")


@router.get("/{project_id}/export", response_class=Response)
def export_references(
    project: dict = Depends(owned_project), supabase=Depends(get_supabase)
):
    """Download the project's saved references as a BibTeX file."""
    return Response(
        to_bibtex(_saved_references(supabase, project["project_id"])),
        media_type="application/x-bibtex",
        headers={"Content-Disposition": 'attachment; filename="references.bib"'},
    )


@router.post("/{project_id}/review", dependencies=[Depends(limit_ai_use)])
def review_project(
    project: dict = Depends(owned_project), supabase=Depends(get_supabase)
) -> dict:
    """Write a short, checked literature review of the newest saved papers."""
    papers = [
        p for p in _saved_references(supabase, project["project_id"]) if p["abstract"]
    ]
    if len(papers) < 2:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Save at least two papers with abstracts to get a review.",
        )
    try:
        return {**review_papers(papers[-MAX_PAPERS:]), "skipped": max(0, len(papers) - MAX_PAPERS)}
    except LLMUnavailable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The AI model is busy. Please try again in a minute.",
        )


@router.post("/{project_id}/references", response_model=ReferenceResponse)
def add_reference_to_project(
    reference: ReferenceCreate,
    project: dict = Depends(owned_project),
    supabase=Depends(get_supabase),
):
    """
    Save a paper to a project. Papers are shared between users, so an
    existing paper's details are never overwritten from here.
    """
    get_admin().table("reference").upsert(
        reference.model_dump(), ignore_duplicates=True
    ).execute()
    add_time = _link_reference(supabase, project["project_id"], reference.doi)
    return {**reference.model_dump(), "add_time": add_time}


@router.post("/{project_id}/add-reference/{doi:path}", response_model=MessageResponse)
def link_reference_to_project(
    doi: str,
    project: dict = Depends(owned_project),
    supabase=Depends(get_supabase),
):
    """Save a paper that is already in the database to a project."""
    doi = normalize_doi(doi)
    if not supabase.table("reference").select("doi").eq("doi", doi).execute().data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reference not found")
    _link_reference(supabase, project["project_id"], doi)
    return MessageResponse(message=f"Reference {doi} linked to project")


@router.delete("/{project_id}/references/{doi:path}", response_model=MessageResponse)
def delete_reference_from_project(
    doi: str,
    project: dict = Depends(owned_project),
    supabase=Depends(get_supabase),
):
    """Remove a paper from a project."""
    doi = normalize_doi(doi)
    supabase.table("project_reference").delete().eq(
        "project_id", project["project_id"]
    ).eq("doi", doi).execute()
    return MessageResponse(message=f"Reference {doi} removed from project")
