"""Background asynchronous scan job manager for machine-wide batch intake."""

from __future__ import annotations

import copy
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .config import SENSITIVE_USER_IGNORE_DIRS, WHOLE_DRIVE_IGNORE_DIRS
from .db import Database
from .scanner import ScanCancelledError, scan_mount
from .watcher import WatcherManager


def _norm_key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _is_drive_root(path: Path) -> bool:
    return path.parent == path


class ScanJobManager:
    """Manages a single serialized asynchronous intake & scan job with progress and cancellation."""

    def __init__(self, db: Database, watcher: WatcherManager) -> None:
        self.db = db
        self.watcher = watcher
        self._lock = threading.Lock()
        self._job: dict[str, Any] | None = None
        self._cancel_event: threading.Event | None = None
        self._thread: threading.Thread | None = None

    def get_current(self) -> dict[str, Any] | None:
        with self._lock:
            return copy.deepcopy(self._job) if self._job is not None else None

    def is_running(self) -> bool:
        with self._lock:
            return bool(self._job and self._job["status"] == "running")

    def start_intake(
        self,
        items: list[dict[str, Any]],
        *,
        fold_projects: bool = True,
        use_drive_noise_filter: bool = True,
        drive_sync_mode: str = "interval",
        drive_sync_interval_minutes: int = 30,
    ) -> dict[str, Any]:
        with self._lock:
            if self._job and self._job["status"] == "running":
                raise RuntimeError("已有后台收纳任务正在运行，请等待完成或先取消当前扫描")

        # Resolve, deduplicate, and drop child items already covered by a parent in the same batch.
        normalized: list[tuple[Path, dict[str, Any]]] = []
        skipped: list[dict[str, str]] = []
        seen_keys: set[str] = set()

        for raw in items:
            raw_path = str(raw.get("path", "")).strip()
            if not raw_path:
                continue
            try:
                p = Path(raw_path).expanduser()
                if not p.exists() or not p.is_dir():
                    skipped.append({"path": raw_path, "reason": "目录不存在或无法访问"})
                    continue
                resolved = p.resolve()
            except OSError as exc:
                skipped.append({"path": raw_path, "reason": f"无法访问目录：{exc}"})
                continue
            key = _norm_key(resolved)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            normalized.append((resolved, raw))

        # Sort shallower paths first so parent directories take precedence over nested subfolders.
        normalized.sort(key=lambda pair: len(pair[0].parts))
        accepted_batch: list[tuple[Path, dict[str, Any]]] = []
        for resolved, raw in normalized:
            covered_by: str | None = None
            resolved_norm = Path(_norm_key(resolved))
            for parent_path, parent_raw in accepted_batch:
                parent_norm = Path(_norm_key(parent_path))
                if resolved_norm != parent_norm and resolved_norm.is_relative_to(parent_norm):
                    covered_by = str(parent_raw.get("name") or parent_path.name or parent_path)
                    break
            if covered_by:
                skipped.append({"path": str(resolved), "reason": f"已被本次选中的「{covered_by}」包含"})
            else:
                accepted_batch.append((resolved, raw))

        created_mounts: list[dict[str, Any]] = []
        for resolved, raw in accepted_batch:
            is_drive = raw.get("kind") == "data_drive" or _is_drive_root(resolved)
            kind = "data_drive" if is_drive else "user_folder"
            item_fold = bool(raw["fold_projects"]) if raw.get("fold_projects") is not None else fold_projects
            item_sync_mode = str(raw["sync_mode"]) if raw.get("sync_mode") else (drive_sync_mode if is_drive else "realtime")
            item_sync_interval = (
                int(raw["sync_interval_minutes"])
                if raw.get("sync_interval_minutes") is not None
                else (drive_sync_interval_minutes if is_drive else 30)
            )
            extra_ignores: list[str] = list(raw.get("ignore_patterns") or [])
            if use_drive_noise_filter:
                defaults = WHOLE_DRIVE_IGNORE_DIRS if is_drive else SENSITIVE_USER_IGNORE_DIRS
                extra_ignores = list(dict.fromkeys([*defaults, *extra_ignores]))

            try:
                mount = self.db.create_mount(
                    path=str(resolved),
                    name=raw.get("name"),
                    fold_projects=item_fold,
                    ignore_patterns=extra_ignores,
                    sync_mode=item_sync_mode,
                    sync_interval_minutes=item_sync_interval,
                )
                created_mounts.append(mount)
            except ValueError as exc:
                skipped.append({"path": str(resolved), "reason": str(exc)})

        if not created_mounts:
            if skipped:
                raise ValueError(f"未能新增任何目录：{skipped[0]['reason']}")
            raise ValueError("请至少选择一个有效的本地目录")

        self.watcher.sync_mounts()

        job_id = uuid.uuid4().hex[:12]
        cancel_event = threading.Event()
        job: dict[str, Any] = {
            "job_id": job_id,
            "status": "running",
            "total_mounts": len(created_mounts),
            "completed_mounts": 0,
            "current_mount_id": created_mounts[0]["id"],
            "current_mount_name": created_mounts[0]["name"],
            "current_dir": created_mounts[0]["path"],
            "scanned_files": 0,
            "folded_projects": 0,
            "total_size": 0,
            "error_count": 0,
            "created_count": len(created_mounts),
            "skipped": skipped,
            "mounts": [
                {
                    "mount_id": m["id"],
                    "name": m["name"],
                    "path": m["path"],
                    "status": "pending",
                    "scanned_files": 0,
                    "folded_projects": 0,
                }
                for m in created_mounts
            ],
            "started_at": time.time(),
            "finished_at": None,
        }

        with self._lock:
            if self._job and self._job["status"] == "running":
                raise RuntimeError("已有后台收纳任务正在运行，请等待完成或先取消当前扫描")
            self._job = job
            self._cancel_event = cancel_event
            worker = threading.Thread(
                target=self._run_worker,
                args=(job_id, created_mounts, cancel_event),
                name=f"findex-intake-{job_id}",
                daemon=True,
            )
            self._thread = worker
            snapshot = copy.deepcopy(job)
            worker.start()

        return snapshot

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            if not self._job or self._job["job_id"] != job_id:
                return None
            if self._cancel_event is not None:
                self._cancel_event.set()
            return copy.deepcopy(self._job)

    def shutdown(self) -> None:
        with self._lock:
            if self._cancel_event is not None:
                self._cancel_event.set()
            thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=3.0)

    def _run_worker(
        self,
        job_id: str,
        mounts: list[dict[str, Any]],
        cancel_event: threading.Event,
    ) -> None:
        base_files = 0
        base_projects = 0
        base_size = 0
        base_errors = 0
        failed_mounts = 0
        cancelled = False

        for idx, mount in enumerate(mounts):
            if cancel_event.is_set():
                cancelled = True
                with self._lock:
                    if self._job and self._job["job_id"] == job_id:
                        for rest in self._job["mounts"][idx:]:
                            rest["status"] = "cancelled"
                break

            with self._lock:
                if self._job and self._job["job_id"] == job_id:
                    self._job["current_mount_id"] = mount["id"]
                    self._job["current_mount_name"] = mount["name"]
                    self._job["current_dir"] = mount["path"]
                    self._job["mounts"][idx]["status"] = "scanning"

            def on_progress(info: dict[str, Any], _idx: int = idx) -> None:
                with self._lock:
                    if not self._job or self._job["job_id"] != job_id:
                        return
                    cur_files = int(info.get("scanned_files", 0))
                    cur_projects = int(info.get("folded_projects", 0))
                    cur_size = int(info.get("total_size", 0))
                    cur_errors = int(info.get("error_count", 0))
                    self._job["current_dir"] = str(info.get("current_dir", ""))
                    self._job["scanned_files"] = base_files + cur_files
                    self._job["folded_projects"] = base_projects + cur_projects
                    self._job["total_size"] = base_size + cur_size
                    self._job["error_count"] = base_errors + cur_errors
                    self._job["mounts"][_idx]["scanned_files"] = cur_files
                    self._job["mounts"][_idx]["folded_projects"] = cur_projects

            try:
                res = scan_mount(
                    self.db,
                    mount["id"],
                    background=True,
                    progress_cb=on_progress,
                    cancel_event=cancel_event,
                )
                m_files = int(res.get("scanned_files", 0))
                m_projects = int(res.get("folded_projects", 0))
                m_size = int(res.get("total_size", 0))
                m_errors = int(res.get("error_count", 0))
                base_files += m_files
                base_projects += m_projects
                base_size += m_size
                base_errors += m_errors
                with self._lock:
                    if self._job and self._job["job_id"] == job_id:
                        self._job["completed_mounts"] = idx + 1
                        self._job["scanned_files"] = base_files
                        self._job["folded_projects"] = base_projects
                        self._job["total_size"] = base_size
                        self._job["error_count"] = base_errors
                        self._job["mounts"][idx]["status"] = "completed"
                        self._job["mounts"][idx]["scanned_files"] = m_files
                        self._job["mounts"][idx]["folded_projects"] = m_projects
                        if res.get("error"):
                            self._job["mounts"][idx]["error"] = str(res["error"])
            except ScanCancelledError:
                cancelled = True
                with self._lock:
                    if self._job and self._job["job_id"] == job_id:
                        for rest in self._job["mounts"][idx:]:
                            rest["status"] = "cancelled"
                break
            except Exception as exc:
                failed_mounts += 1
                base_errors += 1
                with self._lock:
                    if self._job and self._job["job_id"] == job_id:
                        self._job["completed_mounts"] = idx + 1
                        self._job["error_count"] = base_errors
                        self._job["mounts"][idx]["status"] = "failed"
                        self._job["mounts"][idx]["error"] = str(exc)

        final_status = (
            "cancelled"
            if cancelled
            else "failed"
            if (failed_mounts == len(mounts) and len(mounts) > 0)
            else "completed"
        )
        with self._lock:
            if self._job and self._job["job_id"] == job_id:
                self._job["status"] = final_status
                self._job["current_dir"] = ""
                self._job["finished_at"] = time.time()

        try:
            self.watcher.sync_mounts()
        except Exception:
            pass
