from __future__ import annotations

import hashlib
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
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
from .config import BASE_DIR, CATEGORY_META, TEXT_PREVIEW_EXTS, THUMB_DIR
from .db import Database
from .models import (
    ActionRequest,
    EntryTagsUpdate,
    EntryUpdate,
    MirrorExportRequest,
    MountCreate,
    MountUpdate,
    PickDirectoryRequest,
    SmartCollectionCreate,
    SmartCollectionUpdate,
    TagCreate,
)
from .scanner import resolve_exact_duplicates, scan_mount
from .watcher import WatcherManager


def create_app(db_path: Path | None = None, enable_watcher: bool = True) -> FastAPI:
    db = Database(db_path=db_path)
    watcher = WatcherManager(db=db)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        if enable_watcher:
            watcher.start()
        yield
        if enable_watcher:
            watcher.stop()

    app = FastAPI(
        title="拾序 · Findex API",
        description="零侵入本地智能文件索引与虚拟分类中心",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.db = db
    app.state.watcher = watcher

    # ---------- System & Overview ----------
    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {
            "status": "ok",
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
            )
        except Exception as exc:
            raise HTTPException(status_code=409, detail=f"该目录可能已被挂载：{exc}") from exc

        scan_summary = None
        if scan_now:
            scan_summary = scan_mount(db, mount["id"])
            mount = db.get_mount(mount["id"]) or mount
        watcher.sync_mounts()
        return {"mount": mount, "scan": scan_summary}

    @app.patch("/api/mounts/{mount_id}")
    def api_update_mount(mount_id: int, body: MountUpdate) -> dict[str, Any]:
        updated = db.update_mount(mount_id, body.model_dump(exclude_none=True))
        if not updated:
            raise HTTPException(status_code=404, detail="未找到对应挂载目录")
        watcher.sync_mounts()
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
        except FileNotFoundError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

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

    # ---------- Entries ----------
    @app.get("/api/entries")
    def api_list_entries(
        q: str = "",
        category: str | None = None,
        mount_id: int | None = None,
        tag_id: int | None = None,
        collection_id: int | None = None,
        starred: bool | None = None,
        sort_by: str = Query(default="mtime", pattern="^(mtime|size|name|category)$"),
        sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
        limit: int = Query(default=120, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        rules = None
        if collection_id is not None:
            col = db.get_collection(collection_id)
            if not col:
                raise HTTPException(status_code=404, detail="智能合集不存在")
            rules = col["rules"]
        items, total = db.query_entries(
            q=q,
            category=category,
            mount_id=mount_id,
            tag_id=tag_id,
            starred=starred,
            rules=rules,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
        return {"items": items, "total": total, "limit": limit, "offset": offset}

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
        updated = db.set_entry_tags(entry_id, body.tag_ids)
        if not updated:
            raise HTTPException(status_code=404, detail="条目不存在")
        return updated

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
            return FileResponse(target, media_type="image/svg+xml")

        if entry["category"] != "image" or not target.is_file():
            raise HTTPException(status_code=400, detail="该条目不支持缩略图")

        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        cache_key = hashlib.sha1(f"{target}:{entry['mtime']}".encode("utf-8")).hexdigest()
        thumb_path = THUMB_DIR / f"{cache_key}.webp"
        if not thumb_path.exists():
            try:
                with Image.open(target) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((420, 420))
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                    im.save(thumb_path, format="WEBP", quality=82)
            except Exception as exc:
                raise HTTPException(status_code=422, detail=f"无法生成缩略图: {exc}") from exc

        return FileResponse(thumb_path, media_type="image/webp")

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
        if entry["category"] == "image":
            return {"kind": "image", "url": f"/api/entries/{entry_id}/raw"}
        if entry["category"] == "audio":
            return {"kind": "audio", "url": f"/api/entries/{entry_id}/raw"}
        if entry["category"] == "video":
            return {"kind": "video", "url": f"/api/entries/{entry_id}/raw"}
        if ext == ".pdf":
            return {"kind": "pdf", "url": f"/api/entries/{entry_id}/raw"}
        if ext in TEXT_PREVIEW_EXTS:
            try:
                raw_bytes = target.read_bytes()[:64 * 1024]
                text = raw_bytes.decode("utf-8", errors="replace")
                truncated = target.stat().st_size > 64 * 1024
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
        return FileResponse(target, media_type=media_type or "application/octet-stream")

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
        except Exception as exc:
            raise HTTPException(status_code=409, detail=f"合集名称可能已存在：{exc}") from exc

    @app.post("/api/collections/preview")
    def api_preview_collection(body: SmartCollectionCreate) -> dict[str, Any]:
        items, total = db.query_entries(rules=body.rules.model_dump(), limit=8, offset=0)
        return {"total": total, "sample": items}

    @app.patch("/api/collections/{collection_id}")
    def api_update_collection(collection_id: int, body: SmartCollectionUpdate) -> dict[str, Any]:
        payload = body.model_dump(exclude_none=True)
        if "rules" in payload and body.rules is not None:
            payload["rules"] = body.rules.model_dump()
        updated = db.update_collection(collection_id, payload)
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
    def api_health_checkup() -> dict[str, Any]:
        duplicates = resolve_exact_duplicates(db)
        total_wasted = sum(g["wasted_size"] for g in duplicates)
        largest_files = db.get_largest_entries(limit=20, include_projects=False)
        projects, project_total = db.query_entries(
            rules={"only_projects": True}, sort_by="size", sort_dir="desc", limit=50, offset=0
        )
        return {
            "duplicate_groups": duplicates,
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
            return export_mirror(
                db,
                target_dir=body.target_dir,
                mode=body.mode,
                group_by=body.group_by,
                collection_id=body.collection_id,
                category=body.category,
                mount_id=body.mount_id,
                clean_previous=body.clean_previous,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"镜像导出失败：{exc}") from exc

    # ---------- Serve Built Frontend (Production Single-Process Mode) ----------
    dist_dir = BASE_DIR.parent / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> Response:
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Not found"})
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
