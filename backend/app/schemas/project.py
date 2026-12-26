import re
from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.services.doi import normalize_doi
from typing import Annotated, List, Optional
from datetime import datetime


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class ReferenceBase(BaseModel):
    doi: str = Field(..., description="DOI of the reference, unique identifier")
    title: str
    author: Optional[str] = None
    abstract: Optional[str] = None
    year: Optional[int] = None

class ReferenceCreate(ReferenceBase):
    @field_validator("doi")
    @classmethod
    def valid_doi(cls, value: str) -> str:
        doi = normalize_doi(value)
        if not re.fullmatch(r"10\.\d+(\.\d+)*/\S+", doi):
            raise ValueError("Not a valid DOI")
        return doi

class ReferenceResponse(ReferenceBase):
    add_time: Optional[datetime] = None

    class Config:
        from_attributes = True


class ProjectBase(BaseModel):
    title: str
    description: Optional[str] = None

class ProjectCreate(BaseModel):
    title: Title  # user_id comes from JWT
    description: Optional[Notes] = None

class ProjectUpdate(BaseModel):
    title: Optional[Title] = None
    description: Optional[Notes] = None

class ProjectResponse(ProjectBase):
    project_id: str
    user_id: str
    created_at: datetime
    updated_at: datetime
    references: List[ReferenceResponse] = []

    class Config:
        from_attributes = True


class ProjectSummary(BaseModel):
    project_id: str
    title: str
    description: Optional[str] = None
    updated_at: datetime

    class Config:
        from_attributes = True
