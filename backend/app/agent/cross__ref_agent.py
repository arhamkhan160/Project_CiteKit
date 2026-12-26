from typing import Any, Dict
from urllib.parse import quote

import requests
from langgraph.graph import END, StateGraph

from app.agent.cross_ref_class import CrossRefState
from app.config import get_settings

settings = get_settings()

# ---------------------------------------------------------------------------
# CORE API
# ---------------------------------------------------------------------------

CORE_DISCOVER_URL = "https://api.core.ac.uk/v3/discover"

def fetch_core_data(state: CrossRefState) -> CrossRefState:
    """Fetch a full-text link from the CORE API using the DOI."""
    doi = state.get("doi")

    if not doi:
        state["errors"].append("No DOI provided for CORE API.")
        return state

    headers = {}
    if settings.core_api_key:
        headers["Authorization"] = f"Bearer {settings.core_api_key}"

    try:
        response = requests.post(
            CORE_DISCOVER_URL, json={"doi": doi}, headers=headers, timeout=10
        )
        response.raise_for_status()
        link = response.json().get("fullTextLink")
        # The link is opened in the browser, so accept web addresses only
        if link and link.startswith(("https://", "http://")):
            state["download_url"] = link

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            state["errors"].append("CORE API Unauthorized. Please check CORE API key.")
        elif e.response.status_code == 404:
             state["errors"].append(f"CORE API could not find data for DOI: {doi}")
        else:
            state["errors"].append(f"CORE API Error: status {e.response.status_code}")
    except Exception as e:
        state["errors"].append(f"Unexpected CORE API error: {type(e).__name__}")

    return state


# ---------------------------------------------------------------------------
# OpenAlex API
# ---------------------------------------------------------------------------

def _openalex_get(path: str, **params) -> Dict[str, Any]:
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    response = requests.get(
        f"https://api.openalex.org/{path}", params=params, timeout=10
    )
    response.raise_for_status()
    return response.json()


def fetch_openalex_metrics(state: CrossRefState) -> CrossRefState:
    """Look up the paper's authors in OpenAlex and fetch their metrics."""
    doi = state.get("doi")

    if not doi:
        state["errors"].append("No DOI provided for OpenAlex API.")
        return state

    try:
        work = _openalex_get(f"works/doi:{quote(doi, safe='/')}", select="authorships")
        # e.g. https://openalex.org/A123 -> A123
        ids = [
            a["author"]["id"].rsplit("/", 1)[-1]
            for a in work.get("authorships", [])
            if (a.get("author") or {}).get("id")
        ][:50]  # one page of results
        if not ids:
            return state

        found = _openalex_get(
            "authors",
            filter="openalex:" + "|".join(ids),
            select="id,display_name,summary_stats",
            per_page=50,
        )["results"]
        found.sort(key=lambda a: ids.index(a["id"].rsplit("/", 1)[-1])
                   if a["id"].rsplit("/", 1)[-1] in ids else len(ids))
        state["authors_metrics"] = [
            {
                "name": a.get("display_name") or "Unknown Author",
                "openalex_id": a["id"],
                "h_index": (a.get("summary_stats") or {}).get("h_index", 0),
                "i10_index": (a.get("summary_stats") or {}).get("i10_index", 0),
            }
            for a in found
        ]

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            state["errors"].append(f"OpenAlex could not find work for DOI: {doi}")
        else:
            state["errors"].append(f"OpenAlex Works HTTP Error: status {e.response.status_code}")
    except Exception as e:
        state["errors"].append(f"Unexpected OpenAlex error: {type(e).__name__}")

    return state


# ---------------------------------------------------------------------------
# Dimensions Metrics API
# ---------------------------------------------------------------------------

DIMENSIONS_METRICS_BASE_URL = "https://metrics-api.dimensions.ai/doi"

def fetch_dimensions_metrics(state: CrossRefState) -> CrossRefState:
    """
    Fetch citation metrics from the Dimensions Metrics API using the DOI.

    Returns:
        times_cited        – total citation count in Dimensions
        recent_citations   – citations in the last 2 years
        relative_citation_ratio (RCR) – citation performance relative to field peers
        field_citation_ratio    (FCR) – citation performance vs similarly-aged articles

    The API is free for non-commercial use and requires no API key.
    Endpoint: https://metrics-api.dimensions.ai/doi/{doi}
    """
    doi = state.get("doi")

    if not doi:
        state["errors"].append("No DOI provided for Dimensions Metrics API.")
        return state

    url = f"{DIMENSIONS_METRICS_BASE_URL}/{quote(doi, safe='/')}"

    try:
        response = requests.get(url, timeout=4)  # extra data; do not hold up a search
        response.raise_for_status()
        data = response.json()

        state["dimensions_metrics"] = {
            "times_cited": data.get("times_cited", 0),
            "recent_citations": data.get("recent_citations", 0),
            "relative_citation_ratio": data.get("relative_citation_ratio"),
            "field_citation_ratio": data.get("field_citation_ratio"),
        }

    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else "unknown"
        if status == 404:
            state["errors"].append(
                f"Dimensions Metrics API: No data found for DOI '{doi}'."
            )
        elif status == 403:
            state["errors"].append(
                "Dimensions Metrics API: Access forbidden. "
                "Register at https://www.dimensions.ai/metricssignup/ for non-commercial use."
            )
        else:
            state["errors"].append(f"Dimensions Metrics API HTTP error {status}")
    except requests.exceptions.Timeout:
        state["errors"].append("Dimensions Metrics API: Request timed out.")
    except Exception as e:
        state["errors"].append(f"Unexpected Dimensions Metrics API error: {type(e).__name__}")

    return state


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------

def create_cross_ref_agent():
    graph = StateGraph(CrossRefState)
    
    # Add Nodes
    graph.add_node("fetch_core", fetch_core_data)
    graph.add_node("fetch_openalex", fetch_openalex_metrics)
    graph.add_node("fetch_dimensions", fetch_dimensions_metrics)
    
    # Sequential: CORE -> OpenAlex -> Dimensions -> END
    graph.add_edge("fetch_core", "fetch_openalex")
    graph.add_edge("fetch_openalex", "fetch_dimensions")
    graph.add_edge("fetch_dimensions", END)
    
    graph.set_entry_point("fetch_core")
    
    return graph.compile()

# Export an instance
cross_ref_agent = create_cross_ref_agent()
