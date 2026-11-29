from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .config import CATEGORY_META
from .db import Database

MANIFEST_NAME = ".findex_mirror_manifest.json"


def ensure_entry_safe_path(db: Database, entry_id: int) -> tuple[dict[str, Any], Path]:
    entry = db.get_entry(entry_id)
    if not entry:
        raise FileNotFoundError(f"Entry {entry_id} not found")
    target = Path(entry["path"]).resolve()
    mount_root = Path(entry["mount_path"]).resolve()
    try:
        target.relative_to(mount_root)
    except ValueError as exc:
        raise PermissionError("Entry path is outside mounted directory") from exc
    if not target.exists():
        raise FileNotFoundError(f"Original path no longer exists: {target}")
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
    return out or "未分类"


def _unique_dest_path(folder: Path, filename: str) -> Path:
    candidate = folder / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    idx = 2
    while True:
        alt = folder / f"{stem} ({idx}){suffix}"
        if not alt.exists():
            return alt
        idx += 1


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
            if not dst_p.exists():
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
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Failed to create shortcuts")
        return len(pairs)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _clean_previous_mirror(target_root: Path) -> int:
    manifest_path = target_root / MANIFEST_NAME
    if not manifest_path.exists():
        return 0
    removed = 0
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        for rel in data.get("created_files", []):
            p = (target_root / rel).resolve()
            try:
                p.relative_to(target_root.resolve())
            except ValueError:
                continue
            if p.exists() and (p.is_file() or p.is_symlink()):
                try:
                    p.unlink()
                    removed += 1
                except OSError:
                    pass
        # Clean empty subdirectories created inside mirror root
        for sub in sorted(target_root.rglob("*"), reverse=True):
            if sub.is_dir():
                try:
                    sub.rmdir()
                except OSError:
                    pass
    except Exception:
        pass
    return removed


def export_mirror(
    db: Database,
    *,
    target_dir: str,
    mode: str = "shortcut",
    group_by: str = "category",
    collection_id: int | None = None,
    category: str | None = None,
    mount_id: int | None = None,
    clean_previous: bool = True,
) -> dict[str, Any]:
    """Export a zero-intrusion virtual classification mirror directory."""
    target_root = Path(target_dir).resolve()
    # Guard against exporting directly into a mounted source root
    for m in db.list_mounts():
        if Path(m["path"]).resolve() == target_root:
            raise ValueError("镜像输出目录不能与已挂载的源目录完全相同，请指定一个独立子目录或新目录")

    target_root.mkdir(parents=True, exist_ok=True)
    cleaned = _clean_previous_mirror(target_root) if clean_previous else 0

    rules = None
    if collection_id is not None:
        col = db.get_collection(collection_id)
        if not col:
            raise ValueError(f"Smart collection {collection_id} not found")
        rules = col["rules"]

    entries, _ = db.query_entries(
        category=category,
        mount_id=mount_id,
        rules=rules,
        limit=5000,
        offset=0,
    )

    hardlinks_created = 0
    shortcut_pairs: list[tuple[str, str]] = []
    created_rel_paths: list[str] = []
    skipped = 0

    for entry in entries:
        src = Path(entry["path"])
        if not src.exists():
            skipped += 1
            continue

        if group_by == "flat":
            buckets = [""]
        elif group_by == "tag":
            tag_names = [t["name"] for t in entry.get("tags", [])]
            buckets = tag_names if tag_names else ["未打标"]
        else:
            meta = CATEGORY_META.get(entry["category"], {"label": entry["category"]})
            buckets = [meta["label"]]

        for bucket in buckets:
            dest_dir = target_root / _sanitize_folder_name(bucket) if bucket else target_root
            dest_dir.mkdir(parents=True, exist_ok=True)

            use_hardlink = mode == "hardlink" and not entry["is_project"] and src.is_file()
            if use_hardlink:
                dst = _unique_dest_path(dest_dir, entry["name"])
                try:
                    os.link(src, dst)
                    hardlinks_created += 1
                    created_rel_paths.append(str(dst.relative_to(target_root)))
                    continue
                except OSError:
                    # Cross-drive or filesystem fallback to shortcut
                    pass

            sc_name = f"{entry['name']}.lnk" if sys.platform == "win32" else entry["name"]
            dst_sc = _unique_dest_path(dest_dir, sc_name)
            shortcut_pairs.append((str(src), str(dst_sc)))
            created_rel_paths.append(str(dst_sc.relative_to(target_root)))

    shortcuts_created = _create_windows_shortcuts(shortcut_pairs)

    manifest = {
        "mode": mode,
        "group_by": group_by,
        "created_files": created_rel_paths,
    }
    (target_root / MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    db.log_activity(
        "mirror_exported",
        f"导出无损镜像视图：{hardlinks_created} 硬链接 + {shortcuts_created} 快捷方式",
        str(target_root),
    )
    return {
        "target_dir": str(target_root),
        "mode": mode,
        "group_by": group_by,
        "hardlinks_created": hardlinks_created,
        "shortcuts_created": shortcuts_created,
        "cleaned_previous": cleaned,
        "skipped": skipped,
        "total_exported": hardlinks_created + shortcuts_created,
    }
