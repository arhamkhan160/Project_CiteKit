from fastapi import APIRouter, HTTPException, status

from app.services.doi import normalize_doi

from .cross__ref_agent import cross_ref_agent
from .cross_ref_class import CrossRefRequest, CrossRefResponse
from .Librarian_agent import SearchUnavailable, find_papers
from .Librarian_class import ResearchRequest, ResearchResponse
from .Secretary_agent import secretary_mendeley_agent, secretary_zotero_agent
from .Secretary_class import (
    BatchMendeleySyncResponse,
    BatchZoteroSyncResponse,
    MendeleybatchSyncRequest,
    MendeleySyncRequest,
    MendeleySyncResponse,
    ZoteroBatchSyncRequest,
    ZoteroSyncRequest,
    ZoteroSyncResponse,
)

router = APIRouter(prefix="/research", tags=["Research"])


@router.post("/", response_model=ResearchResponse)
def research_papers(payload: ResearchRequest):
    """Find papers for a query without saving them to a thread."""
    try:
        return find_papers(payload.query)
    except SearchUnavailable:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Paper search is unavailable right now"
        )


@router.post("/cross-ref", response_model=CrossRefResponse)
def get_cross_ref_data(payload: CrossRefRequest):
    """
    Accepts a DOI and returns enhanced data for the paper, including:
    - CORE API download link
    - OpenAlex author metrics (h-index, i10-index)
    - Dimensions citation metrics (times_cited, recent_citations, RCR, FCR)
    """
    return cross_ref_agent.invoke({
        "doi": normalize_doi(payload.doi),
        "download_url": None,
        "authors_metrics": [],
        "dimensions_metrics": None,
        "errors": []
    })


# -------- Reference manager sync -------- #

def _sync_zotero(paper: ZoteroSyncRequest) -> dict:
    state = secretary_zotero_agent.invoke(
        {"paper_data": paper.model_dump(), "zotero_result": None}
    )
    return {"doi": paper.doi, "title": paper.title, **state["zotero_result"]}


def _sync_mendeley(paper: MendeleySyncRequest) -> dict:
    state = secretary_mendeley_agent.invoke(
        {"paper_data": paper.model_dump(), "mendeley_result": None}
    )
    return {"doi": paper.doi, "title": paper.title, **state["mendeley_result"]}


def _batch(sync, papers) -> dict:
    results = [sync(paper) for paper in papers]
    successful = sum(r["success"] for r in results)
    return {
        "total_papers": len(results),
        "successful_syncs": successful,
        "failed_syncs": len(results) - successful,
        "results": results,
    }


@router.post("/sync/zotero", response_model=ZoteroSyncResponse)
def sync_paper_to_zotero(payload: ZoteroSyncRequest):
    """Sync a single paper to Zotero."""
    return _sync_zotero(payload)


@router.post("/sync/zotero/batch", response_model=BatchZoteroSyncResponse)
def batch_sync_papers_to_zotero(payload: ZoteroBatchSyncRequest):
    """Sync multiple papers to Zotero, with a result for each paper."""
    return _batch(_sync_zotero, payload.papers)


@router.post("/sync/mendeley", response_model=MendeleySyncResponse)
def sync_paper_to_mendeley(payload: MendeleySyncRequest):
    """Sync a single paper to Mendeley."""
    return _sync_mendeley(payload)


@router.post("/sync/mendeley/batch", response_model=BatchMendeleySyncResponse)
def batch_sync_papers_to_mendeley(payload: MendeleybatchSyncRequest):
    """Sync multiple papers to Mendeley, with a result for each paper."""
    return _batch(_sync_mendeley, payload.papers)
