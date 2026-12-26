from typing import Optional

from pydantic import BaseModel


class ChatResultResponse(BaseModel):
    id: Optional[int] = None
    doi: str
    title: Optional[str] = None
    author: Optional[str] = None
    abstract: Optional[str] = None
    year: Optional[int] = None
    score: Optional[float] = None
    critic_reasoning: Optional[str] = None
    download_url: Optional[str] = None
    dimensions_metrics: Optional[dict] = None
