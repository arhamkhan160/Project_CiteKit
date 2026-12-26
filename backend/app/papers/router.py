from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.agent.reader_agent import ask_paper
from app.db.supabase import get_supabase
from app.services.doi import normalize_doi
from app.services.llm import LLMUnavailable
from app.services.rate_limit import limit_ai_use

router = APIRouter(prefix="/papers", tags=["Papers"])


class PaperQuestion(BaseModel):
    doi: str = Field(max_length=300)
    question: str = Field(min_length=1, max_length=1000)
    history: list[str] = Field(default=[], max_length=20)  # earlier questions


class PaperQuote(BaseModel):
    quote: str
    page: Optional[int] = None  # None: from the abstract


class PaperAnswer(BaseModel):
    answer: str
    found: bool
    quotes: list[PaperQuote]
    verified: bool
    source: Literal["full_text", "abstract"]


@router.post("/ask", response_model=PaperAnswer, dependencies=[Depends(limit_ai_use)])
def ask_about_paper(payload: PaperQuestion, supabase=Depends(get_supabase)):
    """
    Answer a question from a paper's open-access PDF, or from its abstract when
    there is none. Works for papers a search found or a user saved.
    """
    rows = (
        supabase.table("reference")
        .select("doi, title, abstract, download_url")
        .eq("doi", normalize_doi(payload.doi))
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paper not found")
    history = [question[:300] for question in payload.history[-3:]]
    try:
        return ask_paper(rows[0], payload.question, history)
    except LLMUnavailable:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The AI model is busy. Please try again in a minute.",
        )
