from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
from contextlib import suppress
from pathlib import Path
from typing import Any

from .config import CATEGORY_META
from .db import Database

MANIFEST_NAME = ".findex_mirror_manifest.json"


def ensure_entry_safe_path(
    db: Database, entry_id: int, *, indexed_entry: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Path]:
    # Batch callers already hold the joined entry/mount rows from the index.
    entry = indexed_entry if indexed_entry is not None else db.get_entry(entry_id)
    if not entry or entry["id"] != entry_id:
        raise FileNotFoundError(f"Entry {entry_id} not found")
    target = Path(entry["path"]).resolve(strict=True)
    mount_root = Path(entry["mount_path"]).resolve(strict=True)
    try:
        target.relative_to(mount_root)
    except ValueError as exc:
        raise PermissionError("Entry path is outside mounted directory") from exc
    return entry, target


def open_in_default_app(db: Database, entry_id: int) -> dict[str, Any]:
    entry, target = ensure_entry_safe_path(db, entry_id)
    if sys.platform == "win32":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])
    return {"ok": True, "path": str(target), "name": entry["name"]}


def reveal_in_explorer(db: Database, entry_id: int) -> dict[str, Any]:
    entry, target = ensure_entry_safe_path(db, entry_id)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(str(target))])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target.parent)])
    return {"ok": True, "path": str(target), "name": entry["name"]}


def pick_directory(title: str = "选择要挂载的本地文件夹", initial_dir: str = "") -> dict[str, Any]:
    """Open a native Windows folder dialog with a visible TopMost owner so it never hides behind browser."""
    if sys.platform == "win32":
        ps_script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.StartPosition = 'CenterScreen'
$owner.Width = 1
$owner.Height = 1
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.Show()
$owner.Activate()
try {
    $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
    $dlg.Description = $env:FINDEX_PICK_TITLE
    $dlg.UseDescriptionForTitle = $true
    $dlg.ShowNewFolderButton = $true
    if ($env:FINDEX_PICK_INIT -and (Test-Path -LiteralPath $env:FINDEX_PICK_INIT -PathType Container)) {
        $dlg.SelectedPath = $env:FINDEX_PICK_INIT
    }
    $res = $dlg.ShowDialog($owner)
    if ($res -eq [System.Windows.Forms.DialogResult]::OK -and $dlg.SelectedPath) {
        [Console]::Out.WriteLine(($dlg.SelectedPath | ConvertTo-Json -Compress))
    } else {
        [Console]::Out.WriteLine('""')
    }
} finally {
    $owner.Close()
    $owner.Dispose()
}
"""
        env = os.environ.copy()
        env["FINDEX_PICK_TITLE"] = title
        env["FINDEX_PICK_INIT"] = initial_dir
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-STA",
                "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + ps_script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "无法打开系统文件夹选择窗口")
        lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        if not lines:
            return {"cancelled": True, "path": ""}
        chosen = json.loads(lines[-1])
        if not chosen:
            return {"cancelled": True, "path": ""}
        return {"cancelled": False, "path": os.path.normpath(str(chosen))}

    return {"cancelled": True, "path": ""}


def browse_directories(path: str = "") -> dict[str, Any]:
    """Read-only local directory browser for reliable in-app folder selection."""
    clean = path.strip()
    if not clean:
        drives: list[dict[str, Any]] = []
        if sys.platform == "win32":
            for code in range(ord("A"), ord("Z") + 1):
                letter = chr(code)
                root_p = Path(f"{letter}:\\")
                try:
                    if root_p.exists():
                        drives.append({"name": f"本地磁盘 ({letter}:)", "path": str(root_p), "is_drive": True})
                except OSError:
                    continue
        else:
            drives.append({"name": "/", "path": "/", "is_drive": True})
        return {
            "current": "",
            "parent": "",
            "breadcrumbs": [],
            "dirs": drives,
            "quick_dirs": list_quick_dirs(),
        }

    target = Path(clean).expanduser()
    if not target.exists() or not target.is_dir():
        raise FileNotFoundError(f"目录不存在或无法访问：{clean}")
    resolved = target.resolve()

    # Build breadcrumbs
    breadcrumbs: list[dict[str, str]] = []
    parts = resolved.parts
    acc: Path | None = None
    for part in parts:
        acc = Path(part) if acc is None else acc / part
        label = part.rstrip("\\/") if len(part) > 1 else part
        breadcrumbs.append({"name": label or part, "path": str(acc)})

    parent_path = "" if resolved.parent == resolved else str(resolved.parent)

    dirs: list[dict[str, Any]] = []
    try:
        with os.scandir(resolved) as it:
            for entry in it:
                try:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    if entry.name.startswith("$") or entry.name == "System Volume Information":
                        continue
                    dirs.append(
                        {
                            "name": entry.name,
                            "path": str(Path(entry.path).resolve()),
                            "is_drive": False,
                        }
                    )
                except OSError:
                    continue
    except PermissionError as exc:
        raise PermissionError(f"没有权限读取目录：{resolved}") from exc

    dirs.sort(key=lambda d: d["name"].lower())
    return {
        "current": str(resolved),
        "parent": parent_path,
        "breadcrumbs": breadcrumbs,
        "dirs": dirs,
        "quick_dirs": list_quick_dirs(),
    }


def list_quick_dirs() -> list[dict[str, str]]:
    """Return existing common user directories for one-click selection."""
    demo_root = os.environ.get("FINDEX_DEMO_ROOT", "").strip()
    if demo_root and Path(demo_root).is_dir():
        root = Path(demo_root).resolve()
        results: list[dict[str, str]] = []
        for sub in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if sub.is_dir():
                results.append({"label": sub.name, "path": str(sub)})
        return results[:6]

    home = Path.home()
    candidates = [
        ("桌面", home / "Desktop"),
        ("下载", home / "Downloads"),
        ("文档", home / "Documents"),
        ("图片", home / "Pictures"),
        ("视频", home / "Videos"),
    ]
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, p in candidates:
        try:
            if p.exists() and p.is_dir():
                norm = str(p.resolve())
                if norm not in seen:
                    seen.add(norm)
                    results.append({"label": label, "path": norm})
        except OSError:
            continue
    return results


def _sanitize_folder_name(name: str) -> str:
    invalid = '<>:"/\\|?*'
    out = "".join("_" if ch in invalid else ch for ch in name).strip().rstrip(".")
    out = out.rstrip(" .") or "未分类"
    if sys.platform == "win32":
        isreserved = getattr(os.path, "isreserved", None)
        if isreserved is not None:
            return "_" + out if isreserved(out) else out
        return "_" + out if Path(out).is_reserved() else out
    return out


def _create_windows_shortcuts(pairs: list[tuple[str, str]]) -> int:
    """Create Windows .lnk shortcuts in batch via WScript.Shell without touching originals."""
    if not pairs:
        return 0
    if sys.platform != "win32":
        # Fallback for non-Windows environments (creates symlinks)
        created = 0
        for src, dst in pairs:
            dst_p = Path(dst)
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(src, dst_p)
            created += 1
        return created

    payload = [{"target": src, "shortcut": dst} for src, dst in pairs]
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", encoding="utf-8", delete=False
    ) as tmp:
        json.dump(payload, tmp, ensure_ascii=False)
        tmp_path = tmp.name

    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$items = Get-Content -LiteralPath $env:FINDEX_SC_JSON -Raw -Encoding UTF8 | ConvertFrom-Json; "
        "$shell = New-Object -ComObject WScript.Shell; "
        "foreach ($item in $items) { "
        "  $sc = $shell.CreateShortcut($item.shortcut); "
        "  $sc.TargetPath = $item.target; "
        "  $sc.Save(); "
        "}"
    )
    try:
        env = os.environ.copy()
        env["FINDEX_SC_JSON"] = tmp_path
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Failed to create shortcuts")
        return len(pairs)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


MIRROR_LIMIT = 5000
_MIRROR_LOCK = threading.Lock()


def _check_output_dir(folder: Path) -> None:
    """Reject links and junctions, including dangling ones, before touching children."""
    if os.path.lexists(folder):
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"镜像目录必须是普通文件夹，不能使用链接或联接点：{folder}")


def _mirror_root(db: Database, target_dir: str) -> Path:
    target = Path(target_dir.strip()).expanduser()
    if not target.is_absolute() or target.parent == target:
        raise ValueError("请指定独立镜像文件夹的绝对路径，不能使用根目录")
    _check_output_dir(target)
    root = target.resolve()
    if root.parent == root:
        raise ValueError("镜像输出目录不能是根目录")
    for mount in db.list_mounts():
        mounted = Path(mount["path"]).resolve()
        if root.is_relative_to(mounted) or mounted.is_relative_to(root):
            raise ValueError("镜像目录不能与挂载目录相同或互相包含，请另选独立文件夹")
    return root


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _identity(path: Path) -> list[int]:
    info = path.lstat()  # Never resolve the final link into the original.
    return [info.st_dev, info.st_ino, info.st_mode]


def _still_owned(path: Path, record: dict[str, Any]) -> bool:
    try:
        if _identity(path) != record["identity"]:
            return False
        if record["kind"] == "hardlink":
            # Don't discard the user's last copy if the source was removed/replaced.
            return path.lstat().st_nlink > 1 and path.samefile(record["source"])
        if record["kind"] == "symlink":
            return os.readlink(path) == record["source"]
        return path.stat().st_size == record["size"] and _digest(path.read_bytes()) == record["sha256"]
    except OSError:
        return False


def _previous_mirror(db: Database, root: Path) -> tuple[bytes | None, dict[str, Any], int]:
    manifest = root / MANIFEST_NAME
    if not os.path.lexists(manifest):
        return None, {}, 0
    # The target directory is user-editable. A path list by itself proves no ownership.
    with db.connect() as conn:
        table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mirror_manifests'").fetchone()
        row = table and conn.execute(
            "SELECT digest FROM mirror_manifests WHERE target=?", (os.path.normcase(root),)
        ).fetchone()
    invalid = "无法核实旧版或已被修改的镜像清单。已保留原目录，请改用新文件夹"
    if not row or not stat.S_ISREG(manifest.lstat().st_mode) or manifest.is_symlink():
        raise ValueError(invalid)
    data = manifest.read_bytes()
    if _digest(data) != row["digest"]:
        raise ValueError(invalid)
    owned = {}
    preserved = 0
    for rel, record in json.loads(data)["links"].items():
        path = root / rel
        _check_output_dir(path.parent)
        if _still_owned(path, record):
            owned[rel] = record
        elif os.path.lexists(path):
            preserved += 1
    return data, owned, preserved


def _new_name(folder: Path, name: str, reserved: set[Path], replaceable: set[Path]) -> Path:
    candidate = folder / name
    stem, suffix = candidate.stem, candidate.suffix
    idx = 2
    while candidate in reserved or (candidate not in replaceable and os.path.lexists(candidate)):
        candidate = folder / f"{stem} ({idx}){suffix}"
        idx += 1
    reserved.add(candidate)  # Batch shortcuts do not exist on disk yet.
    return candidate


def _place_new(staged: Path, dest: Path) -> None:
    """Install exclusively: neither an unexpected file nor a dangling link may be replaced."""
    if os.name == "nt":
        os.rename(staged, dest)  # Windows refuses to replace an existing name.
    else:
        os.link(staged, dest, follow_symlinks=False)


def _publish_mirror(
    db: Database,
    root: Path,
    plan: list[tuple[Path, Path, bool]],
    mode: str,
    group_by: str,
    previous: bytes | None,
    owned: dict[str, Any],
    clean: bool,
) -> int:
    root.mkdir(parents=True, exist_ok=True)
    _check_output_dir(root)
    stage = Path(tempfile.mkdtemp(prefix=".findex-stage-", dir=root))
    manifest = root / MANIFEST_NAME
    staged: dict[Path, Path] = {}
    backups: dict[Path, Path] = {}
    published: dict[Path, list[int]] = {}
    created_dirs: list[Path] = []
    reserved = {manifest}
    replaceable = {root / name for name in owned} if clean else set()
    records = {} if clean else owned.copy()
    pairs = []
    hardlinks = 0
    new_manifest = stage / MANIFEST_NAME
    try:
        # All expensive/fallible link creation finishes before moving anything old.
        for idx, (source, folder, use_hardlink) in enumerate(plan):
            item = stage / f"new-{idx}.lnk"
            kind = "shortcut" if os.name == "nt" else "symlink"
            if use_hardlink:
                try:
                    os.link(source, item)
                    kind = "hardlink"
                    hardlinks += 1
                except OSError:
                    pass  # Cross-volume: put this item in the shortcut batch.
            if kind != "hardlink":
                pairs.append((str(source), str(item)))
            name = source.name + (".lnk" if kind == "shortcut" else "")
            dest = _new_name(folder, name, reserved, replaceable)
            staged[dest] = item
            records[str(dest.relative_to(root))] = {"kind": kind, "source": str(source)}

        _create_windows_shortcuts(pairs)
        for dest, item in staged.items():
            record = records[str(dest.relative_to(root))]
            record["identity"] = _identity(item)
            if record["kind"] == "shortcut":
                record.update(size=item.stat().st_size, sha256=_digest(item.read_bytes()))
            if not _still_owned(item, record) or not Path(record["source"]).exists():
                raise ValueError("原文件或临时链接已变化，请检查后重试")

        data = json.dumps({
            "version": 2, "mode": mode, "group_by": group_by,
            "created_files": list(records), "links": records,
        }, ensure_ascii=False, indent=2).encode("utf-8")
        new_manifest.write_bytes(data)
        staged[manifest] = new_manifest

        for folder in {dest.parent for dest in staged}:
            _check_output_dir(folder)
            if not folder.exists():
                folder.mkdir()
                created_dirs.append(folder)

        if previous is not None:
            if manifest.is_symlink() or manifest.read_bytes() != previous:
                raise ValueError("镜像清单已变化，请重新预览")
            for dest in [*replaceable, manifest]:
                _check_output_dir(dest.parent)
                if dest != manifest and not _still_owned(dest, owned[str(dest.relative_to(root))]):
                    raise ValueError("旧链接已变化，请重新预览")
                backup = stage / f"old-{len(backups)}"
                dest.rename(backup)
                backups[dest] = backup

        for dest, item in staged.items():
            _check_output_dir(dest.parent)
            identity = _identity(item)
            _place_new(item, dest)
            published[dest] = identity

        with db.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS mirror_manifests(target TEXT PRIMARY KEY, digest TEXT NOT NULL)")
            conn.execute("INSERT OR REPLACE INTO mirror_manifests VALUES (?, ?)", (os.path.normcase(root), _digest(data)))
    except Exception:
        # If a concurrent writer prevents rollback, leave backups for recovery.
        try:
            for dest, identity in reversed(published.items()):
                _check_output_dir(dest.parent)
                if _identity(dest) == identity:
                    dest.unlink()
            for dest, backup in backups.items():
                _check_output_dir(dest.parent)
                _place_new(backup, dest)
            for folder in created_dirs:
                with suppress(OSError):
                    folder.rmdir()
        except Exception as exc:
            raise RuntimeError(f"目录被其他程序修改，旧链接备份保留在：{stage}") from exc
        else:
            for backup in backups.values():
                backup.unlink(missing_ok=True)
        raise
    else:
        for backup in backups.values():
            backup.unlink(missing_ok=True)
    finally:
        # Never walk or recursively clean user directories.
        for item in [*staged.values(), new_manifest]:
            with suppress(OSError):
                item.unlink(missing_ok=True)
        with suppress(OSError):
            stage.rmdir()
    return hardlinks


def export_mirror(
    db: Database,
    *,
    target_dir: str,
    mode: str = "shortcut",
    group_by: str = "category",
    collection_id: int | None = None,
    category: str | None = None,
    mount_id: int | None = None,
    folder: str = "",
    folder_recursive: bool = True,
    q: str = "",
    tag_id: int | None = None,
    starred: bool | None = None,
    exts: str | None = None,
    min_size: int | None = None,
    max_size: int | None = None,
    modified_after: int | None = None,
    modified_before: int | None = None,
    has_note: bool | None = None,
    has_tags: bool | None = None,
    entry_ids: list[int] | None = None,
    clean_previous: bool = True,
    preview: bool = False,
    preview_token: str | None = None,
) -> dict[str, Any]:
    """Plan against the same filters as /entries; only publish a complete batch."""
    with _MIRROR_LOCK:
        root = _mirror_root(db, target_dir)
        if mode not in {"shortcut", "hardlink"} or group_by not in {"tag", "category", "flat"}:
            raise ValueError("不支持的镜像模式或分组方式")
        if entry_ids is not None:
            unique_ids = list(dict.fromkeys(int(i) for i in entry_ids))
            if not unique_ids:
                raise ValueError("未选择任何要导出的条目")
            if len(unique_ids) > MIRROR_LIMIT:
                raise ValueError(f"当前选择 {len(unique_ids)} 项，每次最多导出 {MIRROR_LIMIT} 项")
            if mount_id is not None:
                entries, _ = db.query_entries(
                    mount_id=mount_id, folder=folder, folder_recursive=folder_recursive,
                    selected_ids=unique_ids, limit=MIRROR_LIMIT,
                )
                if len(entries) != len(unique_ids):
                    raise ValueError("部分选中档案已不在当前目录范围，请重新选择")
            else:
                entries = db.get_entries_by_ids(unique_ids)
            total = len(entries)
        else:
            if category is not None and category not in CATEGORY_META:
                raise ValueError("不支持的分类")
            rules = None
            if collection_id is not None:
                col = db.get_collection(collection_id)
                if not col:
                    raise ValueError("智能合集不存在")
                rules = col["rules"]
            entries, total = db.query_entries(
                q=q, tag_id=tag_id, starred=starred, category=category, mount_id=mount_id,
                folder=folder, folder_recursive=folder_recursive,
                exts=exts, min_size=min_size, max_size=max_size, has_note=has_note, has_tags=has_tags,
                modified_after=modified_after, modified_before=modified_before,
                rules=rules, limit=MIRROR_LIMIT, offset=0,
            )
            if total > MIRROR_LIMIT:
                raise ValueError(f"当前匹配 {total} 项，每次最多导出 {MIRROR_LIMIT} 项。请缩小筛选范围后重试")
            if total != len(entries):
                raise ValueError("索引已变化，请重新预览")
        previous, owned, preserved = _previous_mirror(db, root)
        plan = []
        skipped = 0
        for entry in entries:
            try:
                _, src = ensure_entry_safe_path(db, entry["id"], indexed_entry=entry)
                if not (src.is_dir() if entry["is_project"] else src.is_file()):
                    raise ValueError
            except (OSError, RuntimeError, ValueError):
                skipped += 1
                continue
            if group_by == "tag":
                buckets = [t["name"] for t in entry["tags"]] or ["未打标"]
            elif group_by == "category":
                buckets = [CATEGORY_META[entry["category"]]["label"]]
            else:
                buckets = [""]
            for bucket in buckets:
                output_dir = root / _sanitize_folder_name(bucket) if bucket else root
                _check_output_dir(output_dir)
                plan.append((src, output_dir, mode == "hardlink" and not entry["is_project"]))

        if not plan:
            raise ValueError(f"没有可导出的条目（匹配 {total} 项，跳过 {skipped} 项），未更改镜像")
        if clean_previous and owned and skipped:
            raise ValueError(f"有 {skipped} 项无法访问。为保留旧镜像，请重新扫描或取消清理旧链接")
        token = _digest(json.dumps(
            [root, mode, group_by, clean_previous, plan, total, owned, preserved, _digest(previous or b"")],
            default=str, sort_keys=True,
        ).encode())
        result = {
            "target_dir": str(root), "mode": mode, "group_by": group_by,
            "matched": total, "skipped": skipped, "preserved": preserved,
            "planned": len(plan), "to_clean": len(owned) if clean_previous else 0,
            "preview": preview, "preview_token": token,
            "hardlinks_created": 0, "shortcuts_created": 0, "cleaned_previous": 0, "total_exported": 0,
        }
        if preview:
            return result
        if preview_token is not None and token != preview_token:
            raise ValueError("导出范围或旧镜像已变化，请重新预览")
        hardlinks = _publish_mirror(db, root, plan, mode, group_by, previous, owned, clean_previous)
        shortcuts = len(plan) - hardlinks
        db.log_activity(
            "mirror_exported",
            f"导出镜像：{hardlinks} 硬链接 + {shortcuts} 快捷方式，跳过 {skipped} 项",
            str(root),
        )
        result.update(hardlinks_created=hardlinks, shortcuts_created=shortcuts,
                      cleaned_previous=result["to_clean"], total_exported=len(plan))
        return result
