from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .config import DEFAULT_IGNORE_DIRS, TEMP_FILE_EXTENSIONS, TEMP_FILE_PREFIXES
from .db import Database
from .scanner import scan_mount


class _MountEventHandler(FileSystemEventHandler):
    def __init__(self, manager: "WatcherManager", mount_id: int) -> None:
        super().__init__()
        self.manager = manager
        self.mount_id = mount_id

    def _should_ignore(self, src_path: str) -> bool:
        p = Path(src_path)
        for part in p.parts:
            if part in DEFAULT_IGNORE_DIRS or part.startswith(".findex"):
                return True
        name = p.name.lower()
        if name.startswith(TEMP_FILE_PREFIXES) or p.suffix.lower() in TEMP_FILE_EXTENSIONS:
            return True
        return False

    def on_any_event(self, event: FileSystemEvent) -> None:
        src = str(event.src_path)
        if self._should_ignore(src):
            return
        self.manager.schedule_rescan(self.mount_id, event.event_type, src)


class WatcherManager:
    """Manages non-intrusive Watchdog observers with debounced rescanning."""

    def __init__(self, db: Database, debounce_seconds: float = 1.2) -> None:
        self.db = db
        self.debounce_seconds = debounce_seconds
        self._lock = threading.RLock()
        self._observer: Observer | None = None
        self._watches: dict[int, Any] = {}
        self._timers: dict[int, threading.Timer] = {}
        self._running = False
        self._last_event_at: float | None = None
        self._events_handled = 0

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._observer = Observer()
            self._observer.daemon = True
            self._observer.start()
            self._running = True
            self.sync_mounts()

    def stop(self) -> None:
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            self._timers.clear()
            if self._observer:
                try:
                    self._observer.stop()
                    self._observer.join(timeout=3.0)
                except Exception:
                    pass
                self._observer = None
            self._watches.clear()
            self._running = False

    def sync_mounts(self) -> None:
        """Align active filesystem watches with enabled mounts in SQLite."""
        with self._lock:
            if not self._running or not self._observer:
                return
            mounts = {
                m["id"]: m
                for m in self.db.list_mounts()
                if m["enabled"] and Path(m["path"]).exists()
            }

            # Remove obsolete watches
            for mid in list(self._watches.keys()):
                if mid not in mounts:
                    try:
                        self._observer.unschedule(self._watches[mid])
                    except Exception:
                        pass
                    del self._watches[mid]

            # Add new watches
            for mid, mount in mounts.items():
                if mid not in self._watches:
                    try:
                        handler = _MountEventHandler(self, mid)
                        watch = self._observer.schedule(handler, mount["path"], recursive=True)
                        self._watches[mid] = watch
                    except Exception:
                        continue

    def schedule_rescan(self, mount_id: int, event_type: str, src_path: str) -> None:
        with self._lock:
            self._last_event_at = time.time()
            self._events_handled += 1
            existing = self._timers.get(mount_id)
            if existing:
                existing.cancel()

            def _run() -> None:
                with self._lock:
                    self._timers.pop(mount_id, None)
                try:
                    scan_mount(self.db, mount_id)
                    self.db.log_activity(
                        "watch_sync",
                        f"监听到变动 ({event_type})，已自动同步索引",
                        Path(src_path).name,
                    )
                except Exception:
                    pass

            t = threading.Timer(self.debounce_seconds, _run)
            t.daemon = True
            self._timers[mount_id] = t
            t.start()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "watched_mounts": len(self._watches),
                "pending_syncs": len(self._timers),
                "events_handled": self._events_handled,
                "last_event_at": self._last_event_at,
            }
