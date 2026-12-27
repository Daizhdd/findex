from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import mimetypes
import os
import sqlite3
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

from .actions import (
    browse_directories,
    ensure_entry_safe_path,
    export_mirror,
    list_quick_dirs,
    open_in_default_app,
    pick_directory,
    reveal_in_explorer,
)
from .agent_service import build_agent_status, execute_mcp_tool
from .ai.routes import router as ai_router
from .ai.service import Assistant
from .config import (
    BASE_DIR,
    CATEGORY_META,
    DATA_DIR,
    FRONTEND_DIST_DIR,
    IS_FROZEN,
    TEXT_PREVIEW_EXTS,
    THUMB_DIR,
    WHOLE_DRIVE_IGNORE_DIRS,
)
from .db import Database
from .document_jobs import DocumentJobs
from .search_tools import router as search_router
from .auto_tag_rules import router as auto_tag_router
from .version_families import router as versions_router
from .tag_library import router as tag_router
from .inventory import router as inventory_router
from .text_preview import preview_text
from .space_report import space_report
from .folder_browser import folder_summary
from .annotation_transfer import router as transfer_router
from .missing_records import router as missing_router
from .discovery import discover_local_sources
from .local_access import INTERNAL_TOKEN_HEADER, LocalAccessMiddleware
from .models import (
    ActionRequest,
    AgentMcpCallRequest,
    AgentProposalCreate,
    AgentProposalReject,
    BatchNotesRequest,
    BatchStarRequest,
    BatchTagsRequest,
    BatchUndoRequest,
    EntrySearch,
    EntryTagsUpdate,
    EntryUpdate,
    FolderQuery,
    IntakeRequest,
    MirrorExportRequest,
    MountCreate,
    MountUpdate,
    PickDirectoryRequest,
    SmartCollectionCreate,
    SmartCollectionUpdate,
    TagCreate,
)
from .office_preview import office_preview
from .runtime_state import (
    AgentEventHub,
    clear_runtime_info,
    generate_internal_token,
    write_runtime_info,
)
from .scan_jobs import ScanJobManager
from .scanner import resolve_exact_duplicates, scan_mount
from .watcher import WatcherManager
from .zip_preview import zip_preview


def create_app(
    db_path: Path | None = None,
    enable_watcher: bool = True,
    runtime_url: str | None = None,
) -> FastAPI:
    db = Database(db_path=db_path)
    watcher = WatcherManager(db=db)
    scan_jobs = ScanJobManager(db=db, watcher=watcher)
    event_hub = AgentEventHub()
    assistant = Assistant(db, event_hub)
    documents = DocumentJobs(db, event_hub)
    internal_token = generate_internal_token()
    effective_runtime_url = runtime_url or os.environ.get("FINDEX_RUNTIME_URL") or None
    runtime_data_dir = db.db_path.parent if db_path is not None else DATA_DIR

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        assistant.recover()
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        if effective_runtime_url:
            write_runtime_info(
                url=effective_runtime_url,
                token=internal_token,
                db_path=db.db_path,
                data_dir=runtime_data_dir,
            )
        if enable_watcher:
            watcher.start()
        try:
            yield
        finally:
            if effective_runtime_url:
                clear_runtime_info(data_dir=runtime_data_dir, pid=os.getpid())
            scan_jobs.shutdown()
            assistant.shutdown()
            documents.shutdown()
            if enable_watcher:
                watcher.stop()

    app = FastAPI(
        title="拾序 · Findex API",
        description="零侵入本地智能文件索引与虚拟分类中心",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(LocalAccessMiddleware, internal_token=internal_token)
    app.include_router(ai_router(assistant))
    app.include_router(search_router(db, documents))
    app.include_router(tag_router(db, event_hub))
    app.include_router(auto_tag_router(db, event_hub))
    app.include_router(versions_router(db, event_hub))
    app.include_router(inventory_router(db))
    app.include_router(transfer_router(db, event_hub))
    app.include_router(missing_router(db, event_hub))

    app.state.db = db
    app.state.watcher = watcher
    app.state.scan_jobs = scan_jobs
    app.state.event_hub = event_hub
    app.state.internal_token = internal_token

    # ---------- System & Overview ----------
    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "fts5": db.fts5_enabled,
            "watcher": watcher.status(),
        }

    @app.get("/api/space-report")
    def api_space_report():
        return space_report(db)

    @app.get("/api/overview")
    def api_overview() -> dict[str, Any]:
        stats = db.get_overview_stats()
        return {
            "stats": stats,
            "category_meta": CATEGORY_META,
            "mounts": db.list_mounts(),
            "collections": db.list_collections(),
            "tags": db.list_tags(),
            "watcher": watcher.status(),
            "activities": db.list_activities(limit=20),
            "agent_summary": {
                "revision": event_hub.revision,
                "pending_proposals": db.count_pending_proposals(),
            },
        }

    # ---------- Mounts ----------
    @app.get("/api/mounts")
    def api_list_mounts() -> list[dict[str, Any]]:
        return db.list_mounts()

    @app.post("/api/mounts")
    def api_create_mount(body: MountCreate, scan_now: bool = True) -> dict[str, Any]:
        p = Path(body.path).expanduser()
        if not p.exists() or not p.is_dir():
            raise HTTPException(status_code=400, detail=f"目录不存在或不可访问：{body.path}")
        try:
            mount = db.create_mount(
                path=str(p),
                name=body.name,
                fold_projects=body.fold_projects,
                ignore_patterns=body.ignore_patterns,
                sync_mode=body.sync_mode,
                sync_interval_minutes=body.sync_interval_minutes,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        watcher.sync_mounts()
        scan_summary = None
        if scan_now:
            try:
                scan_summary = scan_mount(db, mount["id"])
            except OSError as exc:
                # The mount was created successfully even if the volume went offline.
                scan_summary = {"mount_id": mount["id"], "error": str(exc), "error_count": 1, "partial": True}
            mount = db.get_mount(mount["id"]) or mount
        return {"mount": mount, "scan": scan_summary}

    @app.patch("/api/mounts/{mount_id}")
    def api_update_mount(mount_id: int, body: MountUpdate) -> dict[str, Any]:
        updated = db.update_mount(mount_id, body.model_dump(exclude_none=True))
        if not updated:
            raise HTTPException(status_code=404, detail="未找到对应挂载目录")
        watcher.sync_mounts()
        if updated["enabled"] and ({"enabled", "fold_projects", "ignore_patterns"} & body.model_fields_set):
            watcher.schedule_rescan(mount_id)
        return updated

    @app.delete("/api/mounts/{mount_id}")
    def api_delete_mount(mount_id: int) -> dict[str, Any]:
        ok = db.delete_mount(mount_id)
        if not ok:
            raise HTTPException(status_code=404, detail="未找到对应挂载目录")
        watcher.sync_mounts()
        return {"ok": True}

    @app.post("/api/mounts/{mount_id}/scan")
    def api_scan_mount(mount_id: int) -> dict[str, Any]:
        try:
            return scan_mount(db, mount_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            watcher.sync_mounts()

    @app.post("/api/scan-all")
    def api_scan_all() -> dict[str, Any]:
        results = []
        for m in db.list_mounts():
            if not m["enabled"]:
                continue
            try:
                results.append(scan_mount(db, m["id"]))
            except Exception as exc:
                results.append({"mount_id": m["id"], "error": str(exc)})
        watcher.sync_mounts()
        return {"results": results}

    # ---------- One-Click Local Discovery & Async Intake ----------
    @app.get("/api/discovery/local")
    def api_discovery_local() -> dict[str, Any]:
        return {
            "sources": discover_local_sources(db),
            "default_drive_ignores": list(WHOLE_DRIVE_IGNORE_DIRS),
            "active_job": scan_jobs.get_current(),
        }

    @app.post("/api/discovery/intake")
    def api_discovery_intake(body: IntakeRequest) -> dict[str, Any]:
        try:
            return scan_jobs.start_intake(
                [item.model_dump() for item in body.items],
                fold_projects=body.fold_projects,
                use_drive_noise_filter=body.use_drive_noise_filter,
                drive_sync_mode=body.drive_sync_mode,
                drive_sync_interval_minutes=body.drive_sync_interval_minutes,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/scan-jobs/current")
    def api_scan_job_current() -> dict[str, Any]:
        return {"job": scan_jobs.get_current()}

    @app.post("/api/scan-jobs/{job_id}/cancel")
    def api_scan_job_cancel(job_id: str) -> dict[str, Any]:
        job = scan_jobs.cancel(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="未找到对应的扫描任务")
        return job

    # ---------- Entries ----------
    @app.get("/api/mounts/{mount_id}/folders")
    def api_list_folders(mount_id: int, params: Annotated[FolderQuery, Query()]):
        return api_search_folders(mount_id, params)

    @app.post("/api/mounts/{mount_id}/folders")
    def api_search_folders(mount_id: int, params: FolderQuery):
        try:
            return folder_summary(db, mount_id, params)
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/entries")
    def api_list_entries(params: Annotated[EntrySearch, Query()]) -> dict[str, Any]:
        return api_search_entries(params)

    @app.post("/api/entries/search")
    def api_search_entries(params: EntrySearch) -> dict[str, Any]:
        rules = None
        if params.collection_id is not None:
            col = db.get_collection(params.collection_id)
            if not col:
                raise HTTPException(status_code=404, detail="智能合集不存在")
            rules = col["rules"]
        try:
            items, total = db.query_entries(rules=rules, with_hits=True, **params.model_dump(exclude={"collection_id"}))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"items": items, "total": total, "limit": params.limit, "offset": params.offset}

    @app.post("/api/entries/batch/star")
    def api_batch_star(body: BatchStarRequest) -> dict[str, Any]:
        receipt = {} if body.with_undo else None
        updated = db.batch_update_starred(body.entry_ids, body.starred, receipt=receipt)
        return {"ok": True, "updated": updated, "starred": body.starred, **(receipt or {})}

    @app.post("/api/entries/batch/tags")
    def api_batch_tags(body: BatchTagsRequest) -> dict[str, Any]:
        receipt = {} if body.with_undo else None
        try:
            updated = db.batch_update_tags(body.entry_ids, body.tag_ids, mode=body.mode, receipt=receipt)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "updated": updated, "mode": body.mode, **(receipt or {})}

    @app.post("/api/entries/batch/undo")
    def api_batch_undo(body: BatchUndoRequest) -> dict[str, Any]:
        try:
            restored, skipped = db.undo_batch(body.token)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        msg = f"撤销批量操作，恢复 {restored} 项" + (f"，跳过 {skipped} 项" if skipped else "")
        db.record_agent_audit(
            tool_name="batch_undo",
            level="L2",
            summary=msg,
            affected_count=restored,
            detail={"restored": restored, "skipped": skipped},
            agent_name="用户操作",
        )
        event_hub.publish(
            event_type="batch_undo",
            message=msg,
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=True,
            refresh_overview=True,
        )
        return {"ok": True, "restored": restored, "skipped": skipped}

    @app.get("/api/entries/{entry_id}")
    def api_get_entry(entry_id: int) -> dict[str, Any]:
        entry = db.get_entry(entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="条目不存在")
        return entry

    @app.patch("/api/entries/{entry_id}")
    def api_update_entry(entry_id: int, body: EntryUpdate) -> dict[str, Any]:
        updated = db.update_entry(entry_id, starred=body.starred, note=body.note)
        if not updated:
            raise HTTPException(status_code=404, detail="条目不存在")
        return updated

    @app.put("/api/entries/{entry_id}/tags")
    def api_set_entry_tags(entry_id: int, body: EntryTagsUpdate) -> dict[str, Any]:
        try:
            updated = db.set_entry_tags(entry_id, body.tag_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not updated:
            raise HTTPException(status_code=404, detail="条目不存在")
        return updated

    # Originals are untrusted local documents. SVGs can remain image sources
    # without becoming privileged app pages when opened directly.
    isolated_document_headers = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": (
            "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
            "base-uri 'none'; form-action 'none'"
        ),
    }

    @app.get("/api/entries/{entry_id}/thumbnail")
    def api_entry_thumbnail(entry_id: int) -> Response:
        try:
            entry, target = ensure_entry_safe_path(db, entry_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        ext = entry["ext"].lower()
        if ext == ".svg":
            return FileResponse(target, media_type="image/svg+xml", headers=isolated_document_headers)

        if entry["category"] != "image" or not target.is_file():
            raise HTTPException(status_code=400, detail="该条目不支持缩略图")

        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        cache_key = hashlib.sha1(f"{target}:{entry['mtime']}".encode("utf-8")).hexdigest()
        thumb_path = THUMB_DIR / f"{cache_key}.webp"
        if not thumb_path.exists():
            tmp_path = THUMB_DIR / f"{cache_key}.{os.getpid()}.{threading.get_ident()}.tmp"
            try:
                with Image.open(target) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((420, 420))
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                    im.save(tmp_path, format="WEBP", quality=82)
                os.replace(tmp_path, thumb_path)
            except Exception as exc:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
                raise HTTPException(status_code=422, detail=f"无法生成缩略图: {exc}") from exc

        return FileResponse(
            thumb_path,
            media_type="image/webp",
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/entries/{entry_id}/preview")
    def api_entry_preview(entry_id: int) -> dict[str, Any]:
        try:
            entry, target = ensure_entry_safe_path(db, entry_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        if entry["is_project"]:
            # Return top-level children summary of folded project
            children = []
            try:
                for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:40]:
                    children.append({"name": child.name, "is_dir": child.is_dir()})
            except OSError:
                pass
            return {"kind": "project", "children": children}

        ext = entry["ext"].lower()
        if ext == ".zip":
            return zip_preview(target)
        if entry["category"] == "image":
            return {"kind": "image", "url": f"/api/entries/{entry_id}/raw"}
        if entry["category"] == "audio":
            return {"kind": "audio", "url": f"/api/entries/{entry_id}/raw"}
        if entry["category"] == "video":
            return {"kind": "video", "url": f"/api/entries/{entry_id}/raw"}
        if ext == ".pdf":
            return {"kind": "pdf", "url": f"/api/entries/{entry_id}/raw"}
        if ext in {".docx", ".xlsx", ".pptx"}:
            return office_preview(target)
        if ext in TEXT_PREVIEW_EXTS:
            try:
                return preview_text(target)
            except OSError as exc:
                return {"kind": "none", "reason": str(exc)}
        return {"kind": "none", "reason": "二进制或专业格式，请点击「默认程序打开」查看"}

    @app.get("/api/entries/{entry_id}/raw")
    def api_entry_raw(entry_id: int) -> Response:
        try:
            _, target = ensure_entry_safe_path(db, entry_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not target.is_file():
            raise HTTPException(status_code=400, detail="目标不是普通文件")
        media_type, _ = mimetypes.guess_type(str(target))
        media_type = media_type or "application/octet-stream"
        if target.suffix.lower() in {".svg", ".svgz"} or media_type == "image/svg+xml":
            return FileResponse(target, media_type=media_type, headers=isolated_document_headers)
        if media_type == "application/pdf" or media_type.startswith(("image/", "audio/", "video/")):
            return FileResponse(target, media_type=media_type, headers={"X-Content-Type-Options": "nosniff"})
        return FileResponse(
            target, media_type=media_type, filename=target.name,
            content_disposition_type="attachment", headers=isolated_document_headers,
        )

    # ---------- Tags ----------
    @app.get("/api/tags")
    def api_list_tags() -> list[dict[str, Any]]:
        return db.list_tags()

    @app.post("/api/tags")
    def api_create_tag(body: TagCreate) -> dict[str, Any]:
        if not body.name.strip():
            raise HTTPException(400, "标签名称不能为空")
        return db.create_tag(body.name, body.color)

    # ---------- Smart Collections ----------
    @app.get("/api/collections")
    def api_list_collections() -> list[dict[str, Any]]:
        return db.list_collections()

    @app.post("/api/collections")
    def api_create_collection(body: SmartCollectionCreate) -> dict[str, Any]:
        try:
            return db.create_collection(
                body.name, body.icon, body.description, body.rules.model_dump()
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="已有同名合集，请换一个名称") from exc

    @app.post("/api/collections/preview")
    def api_preview_collection(body: SmartCollectionCreate) -> dict[str, Any]:
        items, total = db.query_entries(rules=body.rules.model_dump(), limit=8, offset=0)
        return {"total": total, "sample": items}

    @app.patch("/api/collections/{collection_id}")
    def api_update_collection(collection_id: int, body: SmartCollectionUpdate) -> dict[str, Any]:
        payload = body.model_dump(exclude_none=True)
        if "rules" in payload and body.rules is not None:
            payload["rules"] = body.rules.model_dump()
        try:
            updated = db.update_collection(collection_id, payload)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="已有同名合集，请换一个名称") from exc
        if not updated:
            raise HTTPException(status_code=404, detail="智能合集不存在")
        return updated

    @app.delete("/api/collections/{collection_id}")
    def api_delete_collection(collection_id: int) -> dict[str, Any]:
        if not db.delete_collection(collection_id):
            raise HTTPException(status_code=404, detail="智能合集不存在")
        return {"ok": True}

    # ---------- Health Checkup (Duplicates & Largest Files) ----------
    @app.get("/api/health-checkup")
    def api_health_checkup(full: bool = False) -> dict[str, Any]:
        coverage: dict[str, Any] = {}
        duplicates = resolve_exact_duplicates(db, full=full, coverage=coverage)
        total_wasted = sum(g["wasted_size"] for g in duplicates)
        largest_files = db.get_largest_entries(limit=20, include_projects=False)
        projects, project_total = db.query_entries(
            rules={"only_projects": True}, sort_by="size", sort_dir="desc", limit=50, offset=0
        )
        return {
            "duplicate_groups": duplicates,
            "duplicate_check": coverage,
            "duplicate_group_count": len(duplicates),
            "total_wasted_size": total_wasted,
            "largest_files": largest_files,
            "protected_projects": projects,
            "protected_project_count": project_total,
        }

    # ---------- Local Safe Actions & Mirror Export ----------
    @app.get("/api/system/quick-dirs")
    def api_quick_dirs() -> list[dict[str, str]]:
        return list_quick_dirs()

    @app.get("/api/system/browse-dirs")
    def api_browse_dirs(path: str = "") -> dict[str, Any]:
        try:
            return browse_directories(path=path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/actions/pick-directory")
    def api_pick_directory(body: PickDirectoryRequest) -> dict[str, Any]:
        try:
            return pick_directory(title=body.title, initial_dir=body.initial_dir)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"打开文件夹窗口失败：{exc}") from exc

    @app.post("/api/actions/open")
    def api_action_open(body: ActionRequest) -> dict[str, Any]:
        try:
            return open_in_default_app(db, body.entry_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/actions/reveal")
    def api_action_reveal(body: ActionRequest) -> dict[str, Any]:
        try:
            return reveal_in_explorer(db, body.entry_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/actions/export-mirror")
    def api_export_mirror(body: MirrorExportRequest) -> dict[str, Any]:
        try:
            return export_mirror(db, **body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"镜像导出失败：{exc}") from exc

    # ---------- Agent / MCP Workbench & Live SSE ----------
    @app.get("/api/agent/status")
    def api_agent_status() -> dict[str, Any]:
        return build_agent_status(db, event_hub)

    @app.get("/api/agent/events")
    async def api_agent_events(request: Request) -> StreamingResponse:
        sub = event_hub.subscribe()
        _, queue = sub

        async def _stream():
            try:
                ready_payload = json.dumps(
                    {
                        "revision": event_hub.revision,
                        "pending_proposals": db.count_pending_proposals(),
                    },
                    ensure_ascii=False,
                )
                yield f"event: ready\ndata: {ready_payload}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        item = await asyncio.wait_for(queue.get(), timeout=20.0)
                        encoded = json.dumps(item, ensure_ascii=False)
                        yield f"event: update\ndata: {encoded}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                event_hub.unsubscribe(sub)

        return StreamingResponse(
            _stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/agent/proposals")
    def api_list_agent_proposals(status: str = "all", limit: int = 50) -> dict[str, Any]:
        return {
            "items": db.list_agent_proposals(status=status, limit=limit),
            "pending_count": db.count_pending_proposals(),
        }

    @app.post("/api/agent/proposals")
    def api_create_agent_proposal(body: AgentProposalCreate) -> dict[str, Any]:
        try:
            proposal = db.create_agent_proposal(
                title=body.title,
                summary=body.summary,
                agent_name=body.agent_name,
                actions=[a.model_dump() for a in body.actions],
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.record_agent_audit(
            tool_name="findex_submit_organization_plan",
            level="L3",
            summary=f"提交整理提案「{proposal['title']}」",
            affected_count=len(proposal["actions"]),
            detail={"proposal_id": proposal["id"]},
            agent_name=body.agent_name,
        )
        event_hub.publish(
            event_type="agent_proposal_created",
            message=f"收到新的 Agent 整理提案「{proposal['title']}」",
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=False,
            refresh_overview=True,
            proposal_id=proposal["id"],
        )
        return proposal

    @app.post("/api/agent/proposals/{proposal_id}/apply")
    def api_apply_agent_proposal(proposal_id: int) -> dict[str, Any]:
        try:
            proposal, result = db.apply_agent_proposal(proposal_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        db.record_agent_audit(
            tool_name="proposal_apply",
            level="L3",
            summary=f"采纳提案「{proposal['title']}」：执行 {result['applied_actions']} 项动作，影响 {result['affected_entries']} 条档案",
            affected_count=result["affected_entries"],
            detail={"proposal_id": proposal["id"], **result},
            agent_name="用户审批",
        )
        event_hub.publish(
            event_type="agent_proposal_applied",
            message=f"已采纳提案「{proposal['title']}」（影响 {result['affected_entries']} 条档案）",
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=True,
            refresh_overview=True,
            proposal_id=proposal["id"],
        )
        return {"proposal": proposal, "result": result}

    @app.post("/api/agent/proposals/{proposal_id}/reject")
    def api_reject_agent_proposal(
        proposal_id: int, body: AgentProposalReject | None = None
    ) -> dict[str, Any]:
        reason = body.reason if body else ""
        try:
            proposal = db.reject_agent_proposal(proposal_id, reason=reason)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not proposal:
            raise HTTPException(status_code=404, detail="提案不存在")
        db.record_agent_audit(
            tool_name="proposal_reject",
            level="L3",
            summary=f"驳回提案「{proposal['title']}」",
            affected_count=0,
            detail={"proposal_id": proposal["id"], "reason": reason},
            agent_name="用户审批",
        )
        event_hub.publish(
            event_type="agent_proposal_rejected",
            message=f"已驳回提案「{proposal['title']}」",
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=False,
            refresh_overview=True,
            proposal_id=proposal["id"],
        )
        return {"proposal": proposal}

    @app.post("/api/agent/proposals/{proposal_id}/revert")
    def api_revert_agent_proposal(proposal_id: int) -> dict[str, Any]:
        try:
            proposal, restored_entries, removed_collections, skipped_conflicts = (
                db.revert_agent_proposal(proposal_id)
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        conflict_note = f"，跳过 {skipped_conflicts} 项人工修改冲突" if skipped_conflicts else ""
        summary_msg = f"回滚提案「{proposal['title']}」：恢复 {restored_entries} 条档案{conflict_note}"
        db.record_agent_audit(
            tool_name="proposal_revert",
            level="L3",
            summary=summary_msg,
            affected_count=restored_entries,
            detail={
                "proposal_id": proposal["id"],
                "restored_entries": restored_entries,
                "removed_collections": removed_collections,
                "skipped_conflicts": skipped_conflicts,
            },
            agent_name="用户审批",
        )
        event_hub.publish(
            event_type="agent_proposal_reverted",
            message=f"已{summary_msg}",
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=True,
            refresh_overview=True,
            proposal_id=proposal["id"],
        )
        return {
            "proposal": proposal,
            "restored_entries": restored_entries,
            "removed_collections": removed_collections,
            "skipped_conflicts": skipped_conflicts,
        }

    @app.get("/api/agent/logs")
    def api_list_agent_logs(limit: int = 50) -> dict[str, Any]:
        return {
            "items": db.list_agent_audit_logs(limit=limit),
            "active_undo_token": db.active_undo_token(),
        }

    @app.post("/api/agent/batch/notes")
    def api_agent_batch_notes(body: BatchNotesRequest) -> dict[str, Any]:
        receipt = {} if body.with_undo else None
        try:
            updated = db.batch_update_notes(body.entry_ids, body.note, mode=body.mode, receipt=receipt)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        verb = "写入" if body.mode == "replace" else "追加"
        msg = f"批量{verb}备注：影响 {updated} 个文件"
        db.record_agent_audit(
            tool_name="findex_batch_note",
            level="L2",
            summary=msg,
            affected_count=updated,
            detail={"mode": body.mode, "changed": (receipt or {}).get("changed", 0)},
            undo_token=(receipt or {}).get("undo_token") or "",
            agent_name="本地 API",
        )
        event_hub.publish(
            event_type="agent_batch_note",
            message=msg,
            pending_proposals=db.count_pending_proposals(),
            refresh_entries=True,
            refresh_overview=True,
            undo_token=(receipt or {}).get("undo_token"),
            undo_seconds=int((receipt or {}).get("undo_seconds") or 0),
        )
        return {"ok": True, "updated": updated, "mode": body.mode, **(receipt or {})}

    @app.post("/api/agent/mcp-call")
    def api_agent_mcp_call(body: AgentMcpCallRequest, request: Request) -> dict[str, Any]:
        supplied = request.headers.get(INTERNAL_TOKEN_HEADER, "")
        if not supplied or not hmac.compare_digest(supplied, internal_token):
            raise HTTPException(status_code=403, detail="仅允许本机 MCP 服务调用内部代理接口")
        try:
            result = execute_mcp_tool(
                db,
                body.tool_name,
                body.arguments,
                event_hub=event_hub,
                agent_name=body.agent_name,
                request_id=body.request_id,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "result": result}

    # ---------- Serve Built Frontend (Production Single-Process Mode) ----------
    dist_dir = FRONTEND_DIST_DIR if IS_FROZEN else BASE_DIR.parent / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> Response:
            # Only the mounted StaticFiles route serves assets. All other
            # frontend routes share the same fixed SPA entry point.
            if full_path.partition("/")[0] in {"api", "assets"}:
                return JSONResponse(status_code=404, content={"detail": "Not found"})
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
