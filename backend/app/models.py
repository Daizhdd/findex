from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class MountCreate(BaseModel):
    path: str = Field(..., min_length=1)
    name: str | None = None
    fold_projects: bool = True
    ignore_patterns: list[str] = Field(default_factory=list)


class MountUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    fold_projects: bool | None = None
    ignore_patterns: list[str] | None = None


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    color: str = Field(default="#C85A32", max_length=20)


class EntryUpdate(BaseModel):
    starred: bool | None = None
    note: str | None = None


class EntryTagsUpdate(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)


class EntrySearch(BaseModel):
    q: str = ""
    category: str | None = None
    mount_id: int | None = None
    tag_id: int | None = None
    collection_id: int | None = None
    starred: bool | None = None
    sort_by: Literal["mtime", "size", "name", "category"] = "mtime"
    sort_dir: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=120, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class BatchUndoRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=128)


class BatchStarRequest(BaseModel):
    with_undo: bool = False
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    starred: bool


class BatchTagsRequest(BaseModel):
    with_undo: bool = False
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    tag_ids: list[int] = Field(default_factory=list, max_length=200)
    mode: Literal["add", "remove", "replace"] = "add"


class SmartCollectionRules(BaseModel):
    categories: list[str] = Field(default_factory=list)
    exts: list[str] = Field(default_factory=list)
    name_contains: str = ""
    path_contains: str = ""
    min_size: int | None = None
    max_size: int | None = None
    modified_within_days: int | None = None
    only_projects: bool | None = None
    only_starred: bool | None = None
    tag_names: list[str] = Field(default_factory=list)


class SmartCollectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    icon: str = Field(default="layers", max_length=32)
    description: str = Field(default="", max_length=200)
    rules: SmartCollectionRules = Field(default_factory=SmartCollectionRules)


class SmartCollectionUpdate(BaseModel):
    name: str | None = None
    icon: str | None = None
    description: str | None = None
    rules: SmartCollectionRules | None = None


class MirrorExportRequest(BaseModel, extra="forbid"):
    target_dir: str = Field(..., min_length=1)
    mode: Literal["shortcut", "hardlink"] = "shortcut"
    group_by: Literal["category", "flat", "tag"] = "category"
    collection_id: int | None = None
    category: str | None = None
    mount_id: int | None = None
    q: str = ""
    tag_id: int | None = None
    starred: bool | None = None
    entry_ids: list[int] | None = None
    clean_previous: bool = True
    preview: bool = False
    preview_token: str | None = None


class ActionRequest(BaseModel):
    entry_id: int


class PickDirectoryRequest(BaseModel):
    title: str = "选择文件夹"
    initial_dir: str = ""


class ScanResult(BaseModel):
    mount_id: int
    scanned_files: int
    folded_projects: int
    removed_entries: int
    total_size: int
    duration_ms: int
    details: dict[str, Any] = Field(default_factory=dict)
