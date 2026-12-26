from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .config import DEFAULT_IGNORE_DIRS, TEMP_FILE_EXTENSIONS, TEMP_FILE_PREFIXES
from .db import Database
from .scanner import is_index_artifact, refresh_modified, scan_mount


class _MountEventHandler(FileSystemEventHandler):
    def __init__(self, manager: "WatcherManager", mount_id: int, root: Path) -> None:
        super().__init__()
        self.manager = manager
        self.mount_id = mount_id
        self.root = root
        self.db_path = manager.db.db_path.resolve()

    def _should_ignore(self, path: Path) -> bool:
        if not path.is_relative_to(self.root) or is_index_artifact(path, self.db_path):
            return True
        for part in path.relative_to(self.root).parts:
            if part in DEFAULT_IGNORE_DIRS or part.startswith(".findex"):
                return True
        return path.name.lower().startswith(TEMP_FILE_PREFIXES) or path.suffix.lower() in TEMP_FILE_EXTENSIONS

    def on_any_event(self, event: FileSystemEvent) -> None:
        # Read-only hashing itself emits opened/closed_no_write on Linux.
        # Parent directory modifications are redundant with child changes.
        if event.event_type not in {"created", "deleted", "modified", "moved"}:
            return
        if event.is_directory and event.event_type == "modified":
            return
        # Atomic saves often rename a temporary (ignored) file into place.
        for candidate in (event.src_path, event.dest_path):
            if candidate and not self._should_ignore(Path(os.fsdecode(candidate))):
                modified = Path(os.fsdecode(candidate)) if event.event_type == "modified" else None
                self.manager.schedule_rescan(self.mount_id, modified)
                return


class WatcherManager:
    """One debounced worker. A burst creates at most one pending job per mount."""

    def __init__(
        self,
        db: Database,
        debounce_seconds: float = 1.2,
        interval_check_seconds: float = 15.0,
    ) -> None:
        self.db = db
        self.debounce_seconds = debounce_seconds
        self.interval_check_seconds = interval_check_seconds
        self._lifecycle = threading.RLock()
        self._condition = threading.Condition()
        self._observer: Observer | None = None
        self._worker: threading.Thread | None = None
        self._watches: dict[int, Any] = {}
        self._enabled_mounts: set[int] = set()
        self._interval_mounts: dict[int, float] = {}
        self._manual_mounts: set[int] = set()
        self._pending: dict[int, tuple[float, float]] = {}
        self._modified: dict[int, set[Path]] = {}
        self._active: int | None = None
        self._errors: dict[int, str] = {}
        self._last_event_at: float | None = None
        self._events_handled = 0

    def start(self) -> None:
        with self._lifecycle:
            if self._observer is not None:
                return
            observer = Observer()
            observer.daemon = True
            observer.start()
            self._observer = observer
            self.sync_mounts()
            with self._condition:
                # Reconcile changes made while the app was closed, off the startup path.
                now = time.monotonic()
                self._pending.update({mid: (now, now) for mid in self._watches})
                self._worker = threading.Thread(target=self._run, daemon=True, name="findex-rescan")
                self._worker.start()

    def stop(self) -> None:
        with self._lifecycle:
            with self._condition:
                observer, self._observer = self._observer, None
                worker, self._worker = self._worker, None
                self._pending.clear()
                self._modified.clear()
                self._watches.clear()
                self._enabled_mounts.clear()
                self._interval_mounts.clear()
                self._manual_mounts.clear()
                self._errors.clear()
                self._active = None
                self._condition.notify_all()
            # Never call watchdog with the callback's condition held.
            if observer:
                observer.stop()
                observer.join(timeout=3.0)
            if worker:
                worker.join(timeout=3.0)

    def sync_mounts(self) -> None:
        """Align realtime watches, interval schedules, and manual mounts cleanly."""
        with self._lifecycle:
            observer = self._observer
            if not observer:
                return
            mounts = {m["id"]: m for m in self.db.list_mounts() if m["enabled"]}
            available = {mid for mid, m in mounts.items() if Path(m["path"]).is_dir()}
            realtime_ids = {
                mid for mid in available if (mounts[mid].get("sync_mode") or "realtime") == "realtime"
            }
            interval_map = {
                mid: max(5, int(mounts[mid].get("sync_interval_minutes") or 30)) * 60.0
                for mid in available
                if mounts[mid].get("sync_mode") == "interval"
            }
            manual_ids = {
                mid for mid in available if mounts[mid].get("sync_mode") == "manual"
            }
            with self._condition:
                obsolete = [self._watches.pop(mid) for mid in self._watches.keys() - realtime_ids]
                self._enabled_mounts = set(available)
                self._interval_mounts = interval_map
                self._manual_mounts = manual_ids
                for mid in list(self._pending):
                    if mid not in available:
                        self._pending.pop(mid, None)
                        self._modified.pop(mid, None)
                self._errors = {
                    mid: m["scan_error"] if mid in available else "挂载目录不存在或不可访问"
                    for mid, m in mounts.items() if m["scan_error"] or mid not in available
                }
                self._condition.notify_all()
            for watch in obsolete:
                # Watchdog may already have removed a watch on a deleted directory.
                try:
                    observer.unschedule(watch)
                except KeyError:
                    continue
            for mid in realtime_ids - self._watches.keys():
                path = mounts[mid]["path"]
                try:
                    handler = _MountEventHandler(self, mid, Path(path))
                    watch = observer.schedule(handler, path, recursive=True)
                except Exception as exc:
                    with self._condition:
                        self._errors[mid] = f"启动监听失败：{exc}"
                else:
                    with self._condition:
                        self._watches[mid] = watch

    def schedule_rescan(self, mount_id: int, modified: Path | None = None) -> None:
        with self._condition:
            if mount_id not in self._enabled_mounts:
                return
            self._last_event_at = time.time()
            self._events_handled += 1
            now = time.monotonic()
            # A structural change always wins over a burst of file edits.
            if modified and (mount_id not in self._pending or mount_id in self._modified):
                paths = self._modified.setdefault(mount_id, set())
                paths.add(modified)
                if len(paths) > 64:
                    self._modified.pop(mount_id)
            else:
                self._modified.pop(mount_id, None)
            # Keep coalescing until quiet, but do not starve continuously changing roots.
            _, deadline = self._pending.get(mount_id, (now, now + 5 * self.debounce_seconds))
            self._pending[mount_id] = (min(now + self.debounce_seconds, deadline), deadline)
            self._condition.notify()

    def _enqueue_due_interval_mounts(self) -> None:
        with self._condition:
            interval_snapshot = dict(self._interval_mounts)
            pending_or_active = set(self._pending)
            if self._active is not None:
                pending_or_active.add(self._active)
        if not interval_snapshot:
            return
        now_wall = time.time()
        due: list[int] = []
        for mid, interval_sec in interval_snapshot.items():
            if mid in pending_or_active:
                continue
            mount = self.db.get_mount(mid)
            if not mount or not mount["enabled"] or mount.get("sync_mode") != "interval":
                continue
            last_ts = mount.get("last_scan_attempt_at") or mount.get("last_scanned_at") or 0.0
            if now_wall - float(last_ts) >= interval_sec:
                due.append(mid)
        if due:
            now_mono = time.monotonic()
            with self._condition:
                for mid in due:
                    if mid in self._interval_mounts and mid not in self._pending and mid != self._active:
                        self._pending[mid] = (now_mono, now_mono)

    def _run(self) -> None:
        while True:
            self._enqueue_due_interval_mounts()
            with self._condition:
                if self._worker is not threading.current_thread():
                    return
                if not self._pending:
                    if self._interval_mounts:
                        self._condition.wait(timeout=self.interval_check_seconds)
                    else:
                        self._condition.wait()
                    continue
                mid = min(self._pending, key=self._pending.get)
                delay = self._pending[mid][0] - time.monotonic()
                if delay > 0:
                    wait_for = min(delay, self.interval_check_seconds) if self._interval_mounts else delay
                    self._condition.wait(timeout=wait_for)
                    continue
                self._pending.pop(mid)
                changes = self._modified.pop(mid, None)
                self._active = mid
            try:
                if changes and refresh_modified(self.db, mid, changes):
                    error = None
                else:
                    result = scan_mount(self.db, mid, background=True)
                    error = result.get("error")
            except Exception as exc:
                error = str(exc) or type(exc).__name__
            with self._condition:
                if self._worker is not threading.current_thread():
                    return
                self._active = None
                if mid in self._enabled_mounts:
                    if error:
                        self._errors[mid] = error
                    else:
                        self._errors.pop(mid, None)

    def status(self) -> dict[str, Any]:
        with self._condition:
            pending = set(self._pending)
            if self._active is not None:
                pending.add(self._active)
            return {
                "running": self._observer is not None and self._observer.is_alive(),
                "watched_mounts": len(self._watches),
                "interval_mounts": len(self._interval_mounts),
                "manual_mounts": len(self._manual_mounts),
                "pending_syncs": len(pending),
                "events_handled": self._events_handled,
                "last_event_at": self._last_event_at,
                "errors": dict(self._errors),
            }
