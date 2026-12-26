from typing import List, Optional, TypedDict

from pydantic import BaseModel, Field


class ExpandedQuery(BaseModel):
    topic: str = Field(min_length=1)  # the request as one self-contained search
    searches: List[str] = []
    titles: List[str] = []  # guesses at papers the user may mean
    year_from: Optional[int] = None
    year_to: Optional[int] = None


class QueryExpansionState(TypedDict):
    user_query: str
    previous_queries: list[str]
    expanded: Optional[ExpandedQuery]
