"""Vectors in Supabase (pgvector). The tables and functions are in migration.sql."""
import logging

import numpy as np

from app.db.supabase import get_admin
from app.services.embeddings import MODEL_NAME

logger = logging.getLogger(__name__)


def _text(vector: np.ndarray) -> str:
    """pgvector's input format."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"


# -------- Papers found by earlier searches -------- #

def save_papers(dois: list[str], vectors: np.ndarray) -> None:
    get_admin().table("paper_embeddings").upsert([
        {"doi": doi, "model": MODEL_NAME, "embedding": _text(vector)}
        for doi, vector in zip(dois, vectors)
    ]).execute()


def similar_papers(
    query: np.ndarray, count: int, year_from: int | None, year_to: int | None
) -> list[dict]:
    return get_admin().rpc("match_papers", {
        "query_embedding": _text(query), "model_name": MODEL_NAME,
        "match_count": count, "year_from": year_from, "year_to": year_to,
    }).execute().data


# -------- Passages of full papers -------- #

def save_passages(doi: str, passages: list[dict], vectors: np.ndarray) -> None:
    rows = [
        {"doi": doi, "passage_no": i, "page": p["page"], "content": p["content"],
         "model": MODEL_NAME, "embedding": _text(vector)}
        for i, (p, vector) in enumerate(zip(passages, vectors))
    ]
    # One request, so a paper is stored completely or not at all
    get_admin().table("paper_passages").upsert(rows).execute()


def has_passages(doi: str) -> bool:
    return bool(
        get_admin().table("paper_passages").select("passage_no")
        .eq("doi", doi).eq("model", MODEL_NAME).limit(1).execute().data
    )


def similar_passages(query: np.ndarray, doi: str, count: int) -> list[dict]:
    """The paper's closest passages: page, content, similarity."""
    return get_admin().rpc("match_passages", {
        "query_embedding": _text(query), "model_name": MODEL_NAME,
        "paper_doi": doi, "match_count": count,
    }).execute().data
