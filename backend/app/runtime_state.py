"""Runtime discovery file and thread-safe SSE event hub for live MCP <-> Desktop sync."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .config import DATA_DIR

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def generate_internal_token() -> str:
    return secrets.token_urlsafe(32)


def runtime_info_path(data_dir: Path | None = None) -> Path:
    return (data_dir or DATA_DIR) / "runtime.json"


def validate_loopback_url(raw_url: str) -> str | None:
    """Strictly allow only plain loopback http://host:port URLs with no credentials, path or query."""
    try:
        parsed = urlsplit(raw_url.strip())
    except ValueError:
        return None
    if parsed.scheme != "http":
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if parsed.hostname not in _LOOPBACK_HOSTS:
        return None
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    if port is None or not (1 <= port <= 65535):
        return None
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    return f"http://{host}:{port}"


def _restrict_owner_only(path: Path) -> None:
    try:
        if sys.platform != "win32":
            os.chmod(path, 0o600)
            return
        user = os.environ.get("USERNAME") or ""
        if not user:
            return
        domain = os.environ.get("USERDOMAIN") or ""
        principal = f"{domain}\\{user}" if domain else user
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{principal}:(F)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=5,
            check=False,
        )
    except Exception:
        pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return exit_code.value == 259  # STILL_ACTIVE
                return True
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def write_runtime_info(
    *,
    url: str,
    token: str,
    db_path: Path,
    data_dir: Path | None = None,
) -> Path:
    validated_url = validate_loopback_url(url)
    if not validated_url:
        raise ValueError(f"仅允许写入本机回环运行地址：{url}")
    path = runtime_info_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "url": validated_url,
        "token": token,
        "db_path": str(db_path.resolve()),
        "started_at": time.time(),
    }
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _restrict_owner_only(tmp)
    os.replace(tmp, path)
    return path


def clear_runtime_info(data_dir: Path | None = None, *, pid: int | None = None) -> None:
    path = runtime_info_path(data_dir)
    if not path.exists():
        return
    try:
        if pid is not None:
            data = json.loads(path.read_text(encoding="utf-8"))
            if int(data.get("pid", -1)) != pid:
                return
        path.unlink(missing_ok=True)
    except Exception:
        pass


def read_live_runtime_info(
    *,
    expected_db_path: Path | None = None,
    data_dir: Path | None = None,
) -> dict[str, Any] | None:
    path = runtime_info_path(data_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    pid = int(data.get("pid") or 0)
    raw_url = str(data.get("url") or "").strip()
    validated_url = validate_loopback_url(raw_url)
    token = str(data.get("token") or "").strip()
    if not validated_url or not token or not _pid_alive(pid):
        return None
    if expected_db_path is not None:
        recorded_db = str(data.get("db_path") or "").strip()
        try:
            if not recorded_db or Path(recorded_db).resolve() != expected_db_path.resolve():
                return None
        except OSError:
            return None
    return {**data, "url": validated_url}


class AgentEventHub:
    """Thread-safe pub/sub broker for real-time Agent/MCP -> UI SSE updates."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._revision = 0
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        sub = (loop, queue)
        with self._lock:
            self._subscribers.add(sub)
        return sub

    def unsubscribe(self, sub: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]) -> None:
        with self._lock:
            self._subscribers.discard(sub)

    def publish(
        self,
        *,
        event_type: str,
        message: str,
        pending_proposals: int = 0,
        refresh_entries: bool = True,
        refresh_overview: bool = True,
        undo_token: str | None = None,
        undo_seconds: int = 0,
        proposal_id: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._revision += 1
            payload: dict[str, Any] = {
                "revision": self._revision,
                "event_type": event_type,
                "message": message,
                "pending_proposals": int(pending_proposals),
                "refresh_entries": bool(refresh_entries),
                "refresh_overview": bool(refresh_overview),
                "undo_token": undo_token,
                "undo_seconds": int(undo_seconds),
                "proposal_id": proposal_id,
                "timestamp": time.time(),
            }
            subs = list(self._subscribers)

        for loop, queue in subs:
            if loop.is_closed():
                self.unsubscribe((loop, queue))
                continue

            def _enqueue(q: asyncio.Queue[dict[str, Any]] = queue, item: dict[str, Any] = payload) -> None:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(item)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_enqueue)
            except RuntimeError:
                self.unsubscribe((loop, queue))
        return payload
