import re
from pydantic import BaseModel, Field, field_validator

from app.services.doi import normalize_doi
from typing import List, Optional
from datetime import datetime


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

class ProjectCreate(ProjectBase):
    pass  # user_id comes from JWT

class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None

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
