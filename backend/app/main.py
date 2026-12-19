from __future__ import annotations

import hashlib
import mimetypes
import os
import sqlite3
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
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
from .config import (
    BASE_DIR,
    CATEGORY_META,
    FRONTEND_DIST_DIR,
    IS_FROZEN,
    TEXT_PREVIEW_EXTS,
    THUMB_DIR,
    WHOLE_DRIVE_IGNORE_DIRS,
)
from .db import Database
from .discovery import discover_local_sources
from .local_access import LocalAccessMiddleware
from .models import (
    ActionRequest,
    BatchStarRequest,
    BatchTagsRequest,
    BatchUndoRequest,
    EntrySearch,
    EntryTagsUpdate,
    EntryUpdate,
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
from .scan_jobs import ScanJobManager
from .scanner import resolve_exact_duplicates, scan_mount
from .watcher import WatcherManager
from .zip_preview import zip_preview


def create_app(db_path: Path | None = None, enable_watcher: bool = True) -> FastAPI:
    db = Database(db_path=db_path)
    watcher = WatcherManager(db=db)
    scan_jobs = ScanJobManager(db=db, watcher=watcher)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        if enable_watcher:
            watcher.start()
        yield
        scan_jobs.shutdown()
        if enable_watcher:
            watcher.stop()

    app = FastAPI(
        title="拾序 · Findex API",
        description="零侵入本地智能文件索引与虚拟分类中心",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(LocalAccessMiddleware)

    app.state.db = db
    app.state.watcher = watcher
    app.state.scan_jobs = scan_jobs

    # ---------- System & Overview ----------
    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {
            "status": "ok",
            "fts5": db.fts5_enabled,
            "watcher": watcher.status(),
        }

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
            items, total = db.query_entries(rules=rules, **params.model_dump(exclude={"collection_id"}))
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
                import codecs

                limit = 64 * 1024
                with target.open("rb") as stream:
                    raw_bytes = stream.read(limit + 1)
                truncated = len(raw_bytes) > limit
                # Do not display a replacement character for a split UTF-8 character.
                decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
                text = decoder.decode(raw_bytes[:limit], final=not truncated)
                return {"kind": "text", "content": text, "truncated": truncated}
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
        return db.create_tag(body.name, body.color)

    @app.delete("/api/tags/{tag_id}")
    def api_delete_tag(tag_id: int) -> dict[str, Any]:
        if not db.delete_tag(tag_id):
            raise HTTPException(status_code=404, detail="标签不存在")
        return {"ok": True}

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
