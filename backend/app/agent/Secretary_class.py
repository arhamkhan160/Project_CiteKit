from typing import List, Optional

from pydantic import BaseModel, Field


# -------- Zotero Models -------- #

class ZoteroSyncRequest(BaseModel):
    """Request model for syncing papers to Zotero"""
    doi: str
    title: str
    author: Optional[str] = None
    abstract: Optional[str] = None
    year: Optional[int] = None
    tags: Optional[List[str]] = None
    zotero_api_token: str
    user_zotero_id: str = Field(pattern=r"^\d+$")


class ZoteroSyncResponse(BaseModel):
    """Response model for Zotero sync"""
    success: bool
    zotero_id: Optional[str] = None
    message: str
    error: Optional[str] = None
    doi: str
    title: str


class MendeleySyncRequest(BaseModel):
    """Request model for syncing papers to Mendeley"""
    doi: str
    title: str
    author: Optional[str] = None
    abstract: Optional[str] = None
    year: Optional[int] = None
    tags: Optional[List[str]] = None
    mendeley_access_token: str


class MendeleySyncResponse(BaseModel):
    """Response model for Mendeley sync"""
    success: bool
    mendeley_id: Optional[str] = None
    message: str
    error: Optional[str] = None
    doi: str
    title: str

class ZoteroBatchSyncRequest(BaseModel):
    """Request model for batch syncing papers to Zotero"""
    papers: List[ZoteroSyncRequest] = Field(max_length=50)


class MendeleybatchSyncRequest(BaseModel):
    """Request model for batch syncing papers to Mendeley"""
    papers: List[MendeleySyncRequest] = Field(max_length=50)


class BatchZoteroSyncResponse(BaseModel):
    """Response model for batch Zotero sync operations"""
    total_papers: int
    successful_syncs: int
    failed_syncs: int
    results: List[ZoteroSyncResponse]


class BatchMendeleySyncResponse(BaseModel):
    """Response model for batch Mendeley sync operations"""
    total_papers: int
    successful_syncs: int
    failed_syncs: int
    results: List[MendeleySyncResponse]
    