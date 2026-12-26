import time
import urllib.parse
from functools import lru_cache
from typing import Any, Dict, List, Optional

import requests

from app.services.doi import normalize_doi

SEMANTIC_SCHOLAR_BASE_URL = "https://api.semanticscholar.org/graph/v1"

PAPER_FIELDS = [
    "paperId", "title", "authors", "year", "abstract", "venue", "externalIds",
    "references.paperId", "references.title", "references.year",
    "references.authors", "references.externalIds", "references.venue",
    "citations.paperId", "citations.title", "citations.year",
    "citations.authors", "citations.externalIds", "citations.venue"
]

SHARED_PAPERS = 60
PAPERS_PER_NETWORK = 6
ATTEMPTS = 6

REFERENCE_FIELDS = [
    "paperId", "title", "authors", "year", "abstract", "venue", "externalIds",
    "isOpenAccess", "citationCount", "referenceCount",
    "influentialCitationCount", "publicationVenue"
]


def parse_authors(authors: Optional[List[Dict]]) -> Optional[List[Dict]]:
    """Convert Semantic Scholar author format to a clean list."""
    if not authors:
        return None
    return [
        {
            "name": author.get("name", ""),
            "author_id": author.get("authorId")
        }
        for author in authors
    ]

class SemanticScholarError(Exception):
    pass


# ponytail: kept until the server restarts; citations change slowly
@lru_cache(maxsize=64)
def _fetch(path: str, fields: str, paper_ids: tuple = ()) -> Any:
    """One request, repeated while the public API answers 429, as it often does."""
    url = f"{SEMANTIC_SCHOLAR_BASE_URL}/{path}"
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(2)
        if paper_ids:
            response = requests.post(url, params={"fields": fields}, json={"ids": list(paper_ids)}, timeout=20)
        else:
            response = requests.get(url, params={"fields": fields}, timeout=15)
        if response.status_code != 429:
            break
    if response.status_code == 200:
        return response.json()
    if response.status_code == 404:
        raise SemanticScholarError("Paper not found")
    raise SemanticScholarError(f"Semantic Scholar error {response.status_code}")


def _result(*request) -> Dict[str, Any]:
    try:
        return {"success": True, "data": _fetch(*request), "error": None}
    except SemanticScholarError as e:
        error = str(e)
    except requests.exceptions.Timeout:
        error = "Semantic Scholar request timed out"
    except Exception as e:
        error = f"Semantic Scholar request failed: {type(e).__name__}"
    return {"success": False, "data": None, "error": error}


def fetch_paper_by_doi(doi: str) -> Dict[str, Any]:
    """Fetch paper data from Semantic Scholar using DOI (sync)."""
    path = urllib.parse.quote(normalize_doi(doi), safe="/")
    return _result(f"paper/{path}", ",".join(PAPER_FIELDS))


def fetch_reference_details(paper_id: str) -> Dict[str, Any]:
    """Fetch detailed information for a paper by Semantic Scholar ID (sync)."""
    return _result(f"paper/{urllib.parse.quote(paper_id, safe='')}", ",".join(REFERENCE_FIELDS))


def fetch_network(paper_ids: List[str]) -> Dict[str, Any]:
    """Fetch what each of these papers cites, in one request."""
    fields = "references.paperId,references.title,references.year,references.citationCount"
    return _result("paper/batch", fields, tuple(paper_ids))


def format_network(paper_ids: List[str], api_response: List[Optional[Dict]]) -> Dict[str, Any]:
    """The links between these papers, and the papers that form a network around each.

    Kept: papers cited by several of them (they join the networks) and the most
    cited few of the others.
    """
    given = set(paper_ids)
    info: Dict[str, Dict] = {}
    cited_by: Dict[str, List[str]] = {}
    links = []
    for paper_id, paper in zip(paper_ids, api_response):
        for ref in {r["paperId"]: r for r in (paper or {}).get("references") or [] if r.get("paperId")}.values():
            if ref["paperId"] == paper_id:
                continue
            if ref["paperId"] in given:
                links.append([paper_id, ref["paperId"]])
            elif ref.get("title"):
                info[ref["paperId"]] = ref
                cited_by.setdefault(ref["paperId"], []).append(paper_id)

    by_citations = sorted(info, key=lambda p: info[p].get("citationCount") or 0, reverse=True)
    kept = [p for p in by_citations if len(cited_by[p]) > 1][:SHARED_PAPERS]
    own: Dict[str, int] = {}
    for paper_id in by_citations:
        if len(cited_by[paper_id]) > 1:
            continue
        owner = cited_by[paper_id][0]
        if own.get(owner, 0) < PAPERS_PER_NETWORK:
            own[owner] = own.get(owner, 0) + 1
            kept.append(paper_id)

    links += [[source, p] for p in kept for source in cited_by[p]]
    return {
        "papers": [{"paper_id": p, "title": info[p]["title"], "year": info[p].get("year")} for p in kept],
        "links": links,
    }


def format_paper_response(api_response: Dict) -> Dict[str, Any]:
    """Convert raw Semantic Scholar paper response into clean structured data."""
    if not api_response:
        return {}

    references = [
        {
            "paper_id": ref.get("paperId"),
            "title": ref.get("title"),
            "doi": (ref.get("externalIds") or {}).get("DOI"),
            "year": ref.get("year"),
            "authors": parse_authors(ref.get("authors")),
            "venue": ref.get("venue")
        }
        for ref in (api_response.get("references") or [])[:100]
    ]

    citations = [
        {
            "paper_id": citation.get("paperId"),
            "title": citation.get("title"),
            "doi": (citation.get("externalIds") or {}).get("DOI"),
            "year": citation.get("year"),
            "authors": parse_authors(citation.get("authors")),
            "venue": citation.get("venue")
        }
        for citation in (api_response.get("citations") or [])[:100]
    ]

    return {
        "paper_id": api_response.get("paperId"),
        "title": api_response.get("title"),
        "year": api_response.get("year"),
        "authors": parse_authors(api_response.get("authors")),
        "abstract": api_response.get("abstract"),
        "venue": api_response.get("venue"),
        "doi": (api_response.get("externalIds") or {}).get("DOI"),
        "references": references or None,
        "citations": citations or None,
        "references_count": len(references),
        "citations_count": len(citations)
    }


def format_reference_response(api_response: Dict) -> Dict[str, Any]:
    """Format a reference detail response into clean structured data."""
    if not api_response:
        return {}

    return {
        "paper_id": api_response.get("paperId"),
        "title": api_response.get("title"),
        "year": api_response.get("year"),
        "authors": parse_authors(api_response.get("authors")),
        "abstract": api_response.get("abstract"),
        "venue": api_response.get("venue"),
        "doi": (api_response.get("externalIds") or {}).get("DOI"),
        "is_open_access": api_response.get("isOpenAccess"),
        "citations_count": api_response.get("citationCount"),
        "references_count": api_response.get("referenceCount"),
        "influential_citations_count": api_response.get("influentialCitationCount")
    }
