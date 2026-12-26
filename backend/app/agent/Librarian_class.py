from typing import Dict, List, Optional, TypedDict

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)


class Paper(BaseModel):
    title: str
    doi: str
    year: Optional[int] = None
    abstract: Optional[str] = None
    author: Optional[str] = None
    download_url: Optional[str] = None
    dimensions_metrics: Optional[Dict] = None
    score: Optional[int] = None
    critic_reasoning: Optional[str] = None


class ResearchResponse(BaseModel):
    search_terms: str
    results: List[Paper]


class AgentState(TypedDict):
    topic: str
    expanded_queries: list[str]
    years: Optional[str]
    search_terms: str
    results: list[dict]
