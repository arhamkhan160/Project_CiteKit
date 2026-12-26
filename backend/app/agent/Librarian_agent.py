import logging
import html
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests
from langgraph.graph import END, StateGraph

from app.agent.critic_agent import critique_results
from app.config import get_settings
from app.db.supabase import get_admin
from app.services import vector_store
from app.services.doi import normalize_doi
from app.services.embeddings import embed_query
from app.services.llm import LLMUnavailable

from .cross__ref_agent import fetch_core_data, fetch_dimensions_metrics
from .Librarian_class import AgentState
from .query_expansion_agent import MAX_SEARCHES, MAX_TITLES, expand_query

logger = logging.getLogger(__name__)

# Measured with eval/run.py; rerun it before changing these
RESULTS_PER_SEARCH = 50
CANDIDATE_N = 20  # Papers sent to the critic
RRF_K = 10  # Rank fusion constant; lower favours the top of each search
CITATION_WEIGHT = 1.0  # Compared to 1 for each search
SAVED_N = 10  # Papers from earlier searches that may join a new one
SAVED_MIN_SIMILARITY = 0.75  # Below this they are usually about something else

CACHE_AGE = timedelta(days=30)
METRIC_FIELDS = (
    "times_cited",
    "recent_citations",
    "relative_citation_ratio",
    "field_citation_ratio",
)


class SearchUnavailable(Exception):
    """Every paper search failed, as opposed to finding nothing."""


# -------- OpenAlex -------- #

def plain_text(title: str | None) -> str:
    """OpenAlex titles can hold markup, such as <i>E. coli</i> or &amp;."""
    tags = r"</?(?:i|b|u|em|strong|sub|sup|scp|tt|span|(?:jats|mml):\w+)\b[^>]*>"
    return html.unescape(re.sub(tags, "", title or "", flags=re.IGNORECASE)).strip()


def de_invert_abstract(inverted_index) -> str | None:
    if not inverted_index:
        return None
    words = {pos: word for word, places in inverted_index.items() for pos in places}
    return " ".join(words[i] for i in sorted(words))


_semantic_lock = threading.Lock()
_semantic_last = 0.0


def _wait_for_semantic_turn() -> None:
    """
    OpenAlex allows one semantic search per second.
    ponytail: counted per server process; several processes would need a shared one
    """
    global _semantic_last
    with _semantic_lock:
        time.sleep(max(0.0, _semantic_last + 1.5 - time.monotonic()))
        _semantic_last = time.monotonic()


def search_openalex(
    query: str, years: str | None = None, semantic: bool = False
) -> list[dict]:
    """
    Search OpenAlex, best match first, by keywords or by meaning. `years` is a
    range such as "2020-2024", "2020-" or "-2015".
    Raises requests.RequestException on failure.
    """
    # Semantic search refuses the has_doi filter; papers without one are dropped below
    filters = "is_retracted:false" if semantic else "has_doi:true,is_retracted:false"
    if years:
        filters += f",publication_year:{years}"
    if semantic:
        search = {"search.semantic": query[:1500]}
        _wait_for_semantic_turn()
    else:
        search = {"search": re.sub(r"[?*]", " ", query)}  # these are wildcards
    params = {
        **search,
        "filter": filters,
        "per_page": RESULTS_PER_SEARCH,
        "select": "doi,display_name,publication_year,abstract_inverted_index,"
                  "authorships,cited_by_count",
    }
    if key := get_settings().openalex_api_key:
        params["api_key"] = key
    response = requests.get(
        "https://api.openalex.org/works", params=params, timeout=15
    )
    response.raise_for_status()

    papers = []
    for work in response.json().get("results", []):
        doi = normalize_doi(work.get("doi"))
        if not doi:
            continue
        names = [
            (a.get("author") or {}).get("display_name")
            for a in work.get("authorships") or []
        ]
        papers.append({
            "title": plain_text(work.get("display_name")) or "Untitled",
            "doi": doi,
            "year": work.get("publication_year"),
            "abstract": de_invert_abstract(work.get("abstract_inverted_index")),
            "author": ", ".join(n for n in names if n) or None,
            "cited_by_count": work.get("cited_by_count") or 0,
        })
    return papers


def _try_search(
    query: str, years: str | None, semantic: bool = False
) -> list[dict] | None:
    try:
        return search_openalex(query, years, semantic)
    except requests.RequestException as e:
        # Not the exception text: its URL contains the API key
        code = getattr(e.response, "status_code", None)
        logger.warning("OpenAlex search failed: %s (HTTP %s)", type(e).__name__, code)
        return None


def _search_saved(topic: str, years: str | None) -> list[dict]:
    """Papers from earlier searches with a similar meaning (vector database)."""
    try:
        start, _, end = (years or "").partition("-")
        rows = vector_store.similar_papers(
            embed_query(topic), SAVED_N, int(start or 0) or None, int(end or 0) or None
        )
    except Exception as e:  # an extra source, so never stop a search for it
        logger.warning("Vector search failed: %s", type(e).__name__)
        return []
    return [row for row in rows if row["similarity"] >= SAVED_MIN_SIMILARITY]


# -------- Merging -------- #

def _same_paper_key(paper: dict) -> tuple[str, str]:
    """Equal for a preprint and its published version, which have different DOIs."""
    first_author = (paper.get("author") or "").split(",")[0].split()
    return (
        re.sub(r"\W", "", paper["title"].lower()),
        first_author[-1].lower() if first_author else paper["doi"],
    )


def merge_searches(searches: list[list[dict]]) -> list[dict]:
    """
    Reciprocal rank fusion: a paper gains points from its position in each
    search, plus some for how its citations compare within the pool.
    """
    points: Counter = Counter()
    papers: dict[tuple, dict] = {}
    for found in searches:
        seen = set()
        for position, paper in enumerate(found):
            key = _same_paper_key(paper)
            if key in seen:
                continue
            seen.add(key)
            points[key] += 1 / (RRF_K + position)
            kept = papers.get(key)
            # Of two versions, keep one with an abstract, then the most cited
            if kept is None or (bool(paper["abstract"]), paper["cited_by_count"]) > (
                bool(kept["abstract"]), kept["cited_by_count"]
            ):
                papers[key] = paper
    by_citations = sorted(papers, key=lambda k: -papers[k]["cited_by_count"])
    for position, key in enumerate(by_citations):
        points[key] += CITATION_WEIGHT / (RRF_K + position)
    return [papers[key] for key, _ in points.most_common()]


# -------- Nodes -------- #

def search_and_rank(state: AgentState) -> AgentState:
    """Run every search in parallel and merge them into one ranked list."""
    queries = list(dict.fromkeys([state["topic"], *state["expanded_queries"]]))
    with ThreadPoolExecutor(max_workers=len(queries) + 2) as executor:
        saved = executor.submit(_search_saved, state["topic"], state["years"])
        by_meaning = executor.submit(_try_search, state["topic"], state["years"], True)
        searches = list(
            executor.map(lambda q: _try_search(q, state["years"]), queries)
        )
        searches.append(by_meaning.result())
    if all(found is None for found in searches):
        raise SearchUnavailable
    searches.append(saved.result())
    merged = merge_searches([found or [] for found in searches])
    return {**state, "results": merged[:CANDIDATE_N], "search_terms": " | ".join(queries)}


def _load_cached(dois: list[str]) -> dict[str, dict]:
    """Metrics and download links already saved by earlier searches."""
    try:
        rows = (
            get_admin()
            .table("reference_metrics")
            .select(
                f"doi, updated_at, {', '.join(METRIC_FIELDS)}, reference(download_url)"
            )
            .in_("doi", dois)
            .execute()
            .data
        )
    except Exception:
        logger.exception("Paper cache lookup failed")
        return {}
    oldest = datetime.now(timezone.utc) - CACHE_AGE
    return {
        row["doi"]: {
            "fresh": datetime.fromisoformat(row["updated_at"]) > oldest,
            "dimensions_metrics": {f: row[f] for f in METRIC_FIELDS},
            "download_url": (row.get("reference") or {}).get("download_url"),
        }
        for row in rows
    }


def _details(doi: str, cached: dict | None) -> dict:
    """Metrics and download link: cached if fresh, else fetched."""
    cached = cached or {}
    found = {
        "doi": doi,
        "download_url": None,
        "authors_metrics": [],
        "dimensions_metrics": None,
        "errors": [],
    }
    if not cached.get("fresh"):
        fetch_core_data(found)
        fetch_dimensions_metrics(found)
    # Old values are better than none when a fetch fails
    return {k: found[k] or cached.get(k) for k in ("download_url", "dimensions_metrics")}


def enrich(state: AgentState) -> AgentState:
    """Add citation metrics and download links to the final papers."""
    papers = state["results"]
    if not papers:
        return state
    cached = _load_cached([p["doi"] for p in papers])
    with ThreadPoolExecutor(max_workers=len(papers)) as executor:
        details = list(
            executor.map(lambda p: _details(p["doi"], cached.get(p["doi"])), papers)
        )
    return {**state, "results": [{**p, **d} for p, d in zip(papers, details)]}


# -------- Graph -------- #

def create_research_agent():
    graph = StateGraph(AgentState)
    graph.add_node("search_and_rank", search_and_rank)
    graph.add_node("critique", critique_results)
    graph.add_node("enrich", enrich)

    graph.set_entry_point("search_and_rank")
    graph.add_edge("search_and_rank", "critique")
    graph.add_edge("critique", "enrich")
    graph.add_edge("enrich", END)
    return graph.compile()


agent = create_research_agent()


def _year_range(year_from: int | None, year_to: int | None) -> str | None:
    if not year_from and not year_to:
        return None
    if year_from and year_to and year_from > year_to:
        year_from, year_to = year_to, year_from
    return f"{year_from or ''}-{year_to or ''}"


def find_papers(user_query: str, previous_queries: list[str] = ()) -> AgentState:
    """Full pipeline: expand the query, search, critique, enrich."""
    started = time.monotonic()
    topic, searches, years = user_query, [], None
    try:
        expanded = expand_query(user_query, list(previous_queries))
        topic = expanded.topic
        searches = expanded.searches[:MAX_SEARCHES] + expanded.titles[:MAX_TITLES]
        years = _year_range(expanded.year_from, expanded.year_to)
    except LLMUnavailable as e:
        logger.warning("Query expansion failed (%s); searching the original query", e)
    state = agent.invoke({
        "topic": topic,
        "expanded_queries": searches,
        "years": years,
        "search_terms": "",
        "results": [],
    })
    papers = state["results"]
    logger.info(
        "Search done in %.1fs: %d papers, expanded=%s, years=%s, ai_ranked=%s",
        time.monotonic() - started, len(papers), bool(searches), years,
        bool(papers) and papers[0]["score"] is not None,
    )
    return state
