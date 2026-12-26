import logging
from typing import Any, Dict, Optional, TypedDict

import requests
from langgraph.graph import END, StateGraph

from app.services.doi import normalize_doi

logger = logging.getLogger(__name__)


class SecretaryZoteroAgentState(TypedDict):
    paper_data: Dict
    zotero_result: Optional[Dict]


class SecretaryMendeleyAgentState(TypedDict):
    paper_data: Dict
    mendeley_result: Optional[Dict]


def _split_authors(authors: Optional[str]) -> list[tuple[str, str]]:
    """'Ada B. Lovelace, Plato' -> [('Ada B.', 'Lovelace'), ('', 'Plato')]"""
    names = [name.split() for name in (authors or "").split(",") if name.strip()]
    return [(" ".join(parts[:-1]), parts[-1]) for parts in names]


def _failure(service: str, error: str) -> Dict[str, Any]:
    return {"success": False, "message": f"Failed to push to {service}", "error": error}


def push_to_zotero(paper: Dict[str, Any]) -> Dict[str, Any]:
    """Create a journal article in the user's Zotero library."""
    item = {
        "itemType": "journalArticle",
        "title": paper["title"],
        "creators": [
            {"creatorType": "author", "firstName": first, "lastName": last}
            if first
            else {"creatorType": "author", "name": last}
            for first, last in _split_authors(paper.get("author"))
        ],
        "abstractNote": paper.get("abstract") or "",
        "date": str(paper.get("year") or ""),
        "DOI": normalize_doi(paper["doi"]),
        "tags": [{"tag": tag} for tag in paper.get("tags") or []],
    }
    try:
        response = requests.post(
            f"https://api.zotero.org/users/{paper['user_zotero_id']}/items",
            json=[item],
            headers={
                "Zotero-API-Version": "3",
                "Authorization": f"Bearer {paper['zotero_api_token']}",
            },
            timeout=10,
        )
        if not response.ok:
            return _failure("Zotero", f"Zotero API returned status {response.status_code}")

        # Zotero answers 200 even when it rejects the item, so read the body
        body = response.json()
        created = body.get("successful", {}).get("0")
        if not created:
            reason = body.get("failed", {}).get("0", {}).get("message")
            return _failure("Zotero", reason or "Zotero did not create the item")
        return {
            "success": True,
            "zotero_id": created["key"],
            "message": f"Successfully pushed to Zotero with key {created['key']}",
        }
    except requests.RequestException as e:
        logger.warning("Zotero request failed: %s", type(e).__name__)
        return _failure("Zotero", "Could not reach Zotero")


def push_to_mendeley(paper: Dict[str, Any]) -> Dict[str, Any]:
    """Create a journal document in the user's Mendeley library."""
    document = {
        "type": "journal",
        "title": paper["title"],
        "abstract": paper.get("abstract"),
        "year": paper.get("year"),
        "identifiers": {"doi": normalize_doi(paper["doi"])},
        "authors": [
            {"first_name": first, "last_name": last}
            for first, last in _split_authors(paper.get("author"))
        ],
        "keywords": paper.get("tags"),
    }
    try:
        response = requests.post(
            "https://api.mendeley.com/documents",
            json={k: v for k, v in document.items() if v},
            headers={
                "Authorization": f"Bearer {paper['mendeley_access_token']}",
                "Content-Type": "application/vnd.mendeley-document.1+json",
            },
            timeout=10,
        )
        if not response.ok:
            return _failure(
                "Mendeley", f"Mendeley API returned status {response.status_code}"
            )
        mendeley_id = response.json()["id"]
        return {
            "success": True,
            "mendeley_id": mendeley_id,
            "message": f"Successfully pushed to Mendeley with ID {mendeley_id}",
        }
    except requests.RequestException as e:
        logger.warning("Mendeley request failed: %s", type(e).__name__)
        return _failure("Mendeley", "Could not reach Mendeley")


def sync_zotero_node(state: SecretaryZoteroAgentState) -> SecretaryZoteroAgentState:
    return {**state, "zotero_result": push_to_zotero(state["paper_data"])}


def sync_mendeley_node(state: SecretaryMendeleyAgentState) -> SecretaryMendeleyAgentState:
    return {**state, "mendeley_result": push_to_mendeley(state["paper_data"])}


def _single_node_graph(state_type, name, node):
    graph = StateGraph(state_type)
    graph.add_node(name, node)
    graph.set_entry_point(name)
    graph.add_edge(name, END)
    return graph.compile()


secretary_zotero_agent = _single_node_graph(
    SecretaryZoteroAgentState, "sync_zotero", sync_zotero_node
)
secretary_mendeley_agent = _single_node_graph(
    SecretaryMendeleyAgentState, "sync_mendeley", sync_mendeley_node
)
