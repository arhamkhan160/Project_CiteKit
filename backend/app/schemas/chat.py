from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.chat_result import ChatResultResponse


class ChatCreate(BaseModel):
    thread_id: UUID
    query: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    id: int
    thread_id: UUID
    query: str
    search_terms: Optional[str] = None
    created_at: Optional[datetime] = None
    results: List[ChatResultResponse] = []
