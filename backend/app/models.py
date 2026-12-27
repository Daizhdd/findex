from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from .folder_browser import normalize_folder


SyncMode = Literal["realtime", "interval", "manual"]


class MountCreate(BaseModel):
    path: str = Field(..., min_length=1)
    name: str | None = None
    fold_projects: bool = True
    ignore_patterns: list[str] = Field(default_factory=list)
    sync_mode: SyncMode = "realtime"
    sync_interval_minutes: int = Field(default=30, ge=5, le=1440)


class MountUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    fold_projects: bool | None = None
    ignore_patterns: list[str] | None = None
    sync_mode: SyncMode | None = None
    sync_interval_minutes: int | None = Field(default=None, ge=5, le=1440)


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    color: str = Field(default="#C85A32", max_length=20)


class EntryUpdate(BaseModel):
    starred: bool | None = None
    note: str | None = None


class EntryTagsUpdate(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)


class FileConstraints(BaseModel):
    min_size: int | None = Field(default=None, ge=0, le=2**53 - 1)
    max_size: int | None = Field(default=None, ge=0, le=2**53 - 1)
    has_note: bool | None = None
    has_tags: bool | None = None

    @model_validator(mode="after")
    def check_sizes(self) -> FileConstraints:
        if self.min_size is not None and self.max_size is not None and self.min_size > self.max_size:
            raise ValueError("文件大小下限不能超过上限")
        return self


def _extensions(values: list[str]) -> list[str]:
    parts = [part.strip().removeprefix(".").lower() for part in values]
    if len(parts) > 32 or any(not re.fullmatch(r'[^.\s,，/\\:*?"<>|\x00-\x1f\x7f]{1,32}', part) for part in parts):
        raise ValueError("请输入最多 32 个有效扩展名，每个不超过 32 个字符")
    return list(dict.fromkeys(parts))


class EntryFilters(FileConstraints):
    exts: str | None = Field(default=None, max_length=1100)
    modified_after: int | None = Field(default=None, ge=-8640000000000, le=8640000000000)
    modified_before: int | None = Field(default=None, ge=-8640000000000, le=8640000000000)

    @field_validator("exts")
    @classmethod
    def normalize_extensions(cls, value: str | None) -> str | None:
        return ",".join(_extensions(value.split(","))) if value is not None else None

    @model_validator(mode="after")
    def check_dates(self) -> EntryFilters:
        if (self.modified_after is not None and self.modified_before is not None
                and self.modified_after >= self.modified_before):
            raise ValueError("修改时间范围无效")
        return self


class FolderQuery(EntryFilters):
    q: str = ""
    category: str | None = None
    tag_id: int | None = None
    collection_id: int | None = None
    starred: bool | None = None
    folder: str = ""
    folder_recursive: bool = True

    @field_validator("folder")
    @classmethod
    def validate_folder(cls, value: str) -> str:
        return normalize_folder(value)


class EntryScope(FolderQuery):
    mount_id: int | None = None

    @model_validator(mode="after")
    def check_mount(self) -> EntryScope:
        if self.mount_id is None and (self.folder or not self.folder_recursive):
            raise ValueError("子目录筛选需要指定挂载目录")
        return self


class EntrySearch(EntryScope):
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


class SmartCollectionRules(FileConstraints):
    categories: list[str] = Field(default_factory=list, max_length=64)
    exts: list[str] = Field(default_factory=list)
    name_contains: str = ""
    path_contains: str = ""
    modified_within_days: int | None = Field(default=None, ge=1, le=100_000_000)
    only_projects: bool | None = None
    only_starred: bool | None = None
    tag_names: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("exts")
    @classmethod
    def validate_extensions(cls, values: list[str]) -> list[str]:
        return ["." + suffix for suffix in _extensions(values)]

    @model_validator(mode="after")
    def check_tags(self) -> SmartCollectionRules:
        self.tag_names = list(dict.fromkeys(t.strip() for t in self.tag_names if t.strip()))
        if self.has_tags is False and self.tag_names:
            raise ValueError("未打标签与指定标签不能同时使用")
        return self


CollectionName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class SmartCollectionCreate(BaseModel):
    name: CollectionName
    icon: str = Field(default="layers", max_length=32)
    description: str = Field(default="", max_length=200)
    rules: SmartCollectionRules = Field(default_factory=SmartCollectionRules)


class SmartCollectionUpdate(BaseModel):
    name: CollectionName | None = None
    icon: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=200)
    rules: SmartCollectionRules | None = None


class MirrorExportRequest(EntryScope, extra="forbid"):
    target_dir: str = Field(..., min_length=1)
    mode: Literal["shortcut", "hardlink"] = "shortcut"
    group_by: Literal["category", "flat", "tag"] = "category"
    entry_ids: list[int] | None = None
    clean_previous: bool = True
    preview: bool = False
    preview_token: str | None = None


class ActionRequest(BaseModel):
    entry_id: int


class PickDirectoryRequest(BaseModel):
    title: str = "选择文件夹"
    initial_dir: str = ""


class IntakeItem(BaseModel):
    path: str = Field(..., min_length=1, max_length=1000)
    name: str | None = Field(default=None, max_length=100)
    kind: Literal["user_folder", "data_drive"] | None = None
    fold_projects: bool | None = None
    ignore_patterns: list[str] = Field(default_factory=list, max_length=128)
    sync_mode: SyncMode | None = None
    sync_interval_minutes: int | None = Field(default=None, ge=5, le=1440)


class IntakeRequest(BaseModel):
    items: list[IntakeItem] = Field(..., min_length=1, max_length=64)
    fold_projects: bool = True
    use_drive_noise_filter: bool = True
    drive_sync_mode: SyncMode = "interval"
    drive_sync_interval_minutes: int = Field(default=30, ge=5, le=1440)


class ScanResult(BaseModel):
    mount_id: int
    scanned_files: int
    folded_projects: int
    removed_entries: int
    total_size: int
    duration_ms: int
    details: dict[str, Any] = Field(default_factory=dict)


class BatchNotesRequest(BaseModel):
    with_undo: bool = False
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    note: str = Field(..., max_length=4000)
    mode: Literal["replace", "append"] = "replace"


class ProposalTagAction(BaseModel):
    type: Literal["tag"]
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    tag_names: list[str] = Field(..., min_length=1, max_length=50)
    mode: Literal["add", "remove", "replace"] = "add"
    reason: str = Field(default="", max_length=300)


class ProposalNoteAction(BaseModel):
    type: Literal["note"]
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    note: str = Field(..., max_length=4000)
    mode: Literal["replace", "append"] = "replace"
    reason: str = Field(default="", max_length=300)


class ProposalStarAction(BaseModel):
    type: Literal["star"]
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    starred: bool = True
    reason: str = Field(default="", max_length=300)


class ProposalCollectionAction(BaseModel):
    type: Literal["collection"]
    name: CollectionName
    icon: str = Field(default="layers", max_length=32)
    description: str = Field(default="", max_length=200)
    rules: SmartCollectionRules = Field(...)
    reason: str = Field(default="", max_length=300)


class ProposalReviewDuplicatesAction(BaseModel):
    type: Literal["review_duplicates"]
    entry_ids: list[int] = Field(..., min_length=1, max_length=5000)
    tag_name: str = Field(default="待复核副本", min_length=1, max_length=40)
    reason: str = Field(default="", max_length=300)


ProposalActionModel = Annotated[
    ProposalTagAction
    | ProposalNoteAction
    | ProposalStarAction
    | ProposalCollectionAction
    | ProposalReviewDuplicatesAction,
    Field(discriminator="type"),
]


class AgentProposalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    summary: str = Field(default="", max_length=1000)
    agent_name: str = Field(default="AI Agent", min_length=1, max_length=60)
    actions: list[ProposalActionModel] = Field(..., min_length=1, max_length=64)


class AgentProposalReject(BaseModel):
    reason: str = Field(default="", max_length=300)


class AgentMcpCallRequest(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    agent_name: str = Field(default="MCP Agent", min_length=1, max_length=60)
    request_id: str | None = Field(default=None, max_length=64)
