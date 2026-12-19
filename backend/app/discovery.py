"""Local personal data & drive discovery for one-click machine intake."""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from .db import Database

_DRIVE_FIXED = 3


def _norm_key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def _is_subpath(child: Path, parent: Path) -> bool:
    c = Path(_norm_key(child))
    p = Path(_norm_key(parent))
    return c != p and c.is_relative_to(p)


def _classify_overlap(
    candidate: Path, existing_mounts: list[dict[str, Any]]
) -> tuple[str, list[str]]:
    cand_key = _norm_key(candidate)
    contained: list[str] = []
    for m in existing_mounts:
        try:
            m_path = Path(m["path"]).resolve()
        except OSError:
            continue
        m_key = _norm_key(m_path)
        if cand_key == m_key:
            return "mounted", [str(m["name"])]
        if _is_subpath(candidate, m_path):
            return "covered", [str(m["name"])]
        if _is_subpath(m_path, candidate):
            contained.append(str(m["name"]))
    if contained:
        return "contains_mounted", contained
    return "ready", []


def _windows_shell_folder(value_name: str) -> Path | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            raw, _ = winreg.QueryValueEx(key, value_name)
        if not isinstance(raw, str) or not raw.strip():
            return None
        expanded = os.path.expandvars(raw.strip())
        return Path(expanded).expanduser()
    except OSError:
        return None


def _discover_user_folders() -> list[tuple[str, Path, str]]:
    home = Path.home()
    specs = [
        ("桌面", "Desktop", home / "Desktop", "桌面上的日常文档、快捷资料与临时整理文件"),
        ("文档", "Personal", home / "Documents", "个人与工作文档、报告、表格与笔记"),
        ("下载", "{374DE290-123F-4565-9164-39C4925E467B}", home / "Downloads", "浏览器与各类工具下载的安装包、压缩包与附件"),
        ("图片", "My Pictures", home / "Pictures", "截图、照片、设计参考与图片素材"),
        ("视频", "My Video", home / "Videos", "录屏、剪辑成片与视频素材"),
        ("音乐", "My Music", home / "Music", "音频文件、配音与音乐素材"),
    ]
    found: list[tuple[str, Path, str]] = []
    for label, reg_name, fallback, hint in specs:
        candidate = _windows_shell_folder(reg_name) or fallback
        found.append((label, candidate, hint))

    for env_key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        val = os.environ.get(env_key, "").strip()
        if val:
            found.append(("OneDrive", Path(val), "OneDrive 本地同步目录中的云端资料"))
            break

    return found


def _discover_data_drives() -> list[tuple[str, Path, str]]:
    if sys.platform != "win32":
        return []
    sys_drive = os.environ.get("SystemDrive", "C:").rstrip("\\/").upper()
    results: list[tuple[str, Path, str]] = []
    get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
    for code in range(ord("A"), ord("Z") + 1):
        letter = chr(code)
        if f"{letter}:" == sys_drive:
            continue
        root_str = f"{letter}:\\"
        try:
            if get_drive_type(root_str) != _DRIVE_FIXED:
                continue
            root = Path(root_str)
            if root.exists() and root.is_dir():
                results.append(
                    (
                        f"本地磁盘 ({letter}:)",
                        root,
                        "非系统数据盘，收纳时自动跳过系统目录、缓存与敏感凭据目录",
                    )
                )
        except OSError:
            continue
    return results


def _make_source_id(kind: str, path_str: str) -> str:
    digest = hashlib.sha1(f"{kind}:{os.path.normcase(path_str)}".encode("utf-8")).hexdigest()[:12]
    return f"{kind}:{digest}"


def discover_local_sources(db: Database) -> list[dict[str, Any]]:
    """Probe local personal folders and non-system data drives with overlap analysis."""
    existing_mounts = db.list_mounts()
    raw_items: list[tuple[str, str, Path, str, bool]] = []

    demo_root = os.environ.get("FINDEX_DEMO_ROOT", "").strip()
    if demo_root and Path(demo_root).is_dir():
        root = Path(demo_root).resolve()
        for sub in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if sub.is_dir():
                raw_items.append(("user_folder", sub.name, sub, "演示工作区目录", True))
    else:
        for label, path, hint in _discover_user_folders():
            raw_items.append(("user_folder", label, path, hint, True))
        for label, path, hint in _discover_data_drives():
            raw_items.append(("data_drive", label, path, hint, False))

    sources: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for kind, label, raw_path, hint, default_recommended in raw_items:
        try:
            if not raw_path.exists() or not raw_path.is_dir():
                continue
            resolved = raw_path.resolve()
        except OSError:
            continue

        key = _norm_key(resolved)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        status, conflicts = _classify_overlap(resolved, existing_mounts)
        total_bytes: int | None = None
        free_bytes: int | None = None
        if kind == "data_drive":
            try:
                usage = shutil.disk_usage(resolved)
                total_bytes = int(usage.total)
                free_bytes = int(usage.free)
            except OSError:
                pass

        sources.append(
            {
                "id": _make_source_id(kind, str(resolved)),
                "label": label,
                "path": str(resolved),
                "kind": kind,
                "status": status,
                "recommended": bool(default_recommended and status == "ready"),
                "hint": hint,
                "conflict_mount_names": conflicts,
                "total_bytes": total_bytes,
                "free_bytes": free_bytes,
            }
        )

    return sources
