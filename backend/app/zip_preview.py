"""Read ZIP directory metadata without opening or extracting any member."""

from __future__ import annotations

import io
import re
import struct
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile, ZipInfo

MAX_DIRECTORY_BYTES = 2 * 1024 * 1024
MAX_MEMBERS = 2_000
MAX_PATH_CHARS = 128 * 1024


class DirectoryTooLarge(ValueError):
    pass


class DirectoryReader(io.FileIO):
    """ZipFile reads the central directory before infolist() can enforce a limit."""

    def read(self, size: int = -1) -> bytes:
        if size > MAX_DIRECTORY_BYTES:
            raise DirectoryTooLarge
        data = super().read(MAX_DIRECTORY_BYTES + 1 if size < 0 else size)
        if len(data) > MAX_DIRECTORY_BYTES:
            raise DirectoryTooLarge
        return data


def _member_name(info: ZipInfo) -> str:
    name = info.filename
    # Older Chinese Windows tools wrote GBK without the UTF-8 flag. Recover
    # only plausible Chinese names, leaving other undecorated ZIP names alone.
    if not (info.flag_bits & 0x800) and not name.isascii():
        try:
            legacy = name.encode("cp437").decode("gbk")
            if re.search(r"[\u3400-\u9fff]", legacy):
                name = legacy
        except UnicodeError:
            pass
    return name.replace("\\", "/")


def _display_path(name: str) -> str | None:
    # A path is a label only. Do not fold absolute or parent paths into
    # ordinary folders, or allow control characters to disguise a filename.
    if (len(name) > 1024 or name.startswith("/") or re.match(r"^[a-zA-Z]:", name)
            or re.search(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", name)):
        return None
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if not parts or ".." in parts or len(parts) > 64:
        return None
    return "/".join(parts)


def zip_preview(target: Path) -> dict[str, Any]:
    if not target.is_file():
        return {"kind": "none", "reason": "无法读取 ZIP 文件。"}
    members = []
    file_count = total_size = encrypted_count = 0
    remaining = MAX_PATH_CHARS
    truncated = False
    try:
        with DirectoryReader(target, "r") as stream, ZipFile(stream) as archive:
            for info in archive.infolist():
                name = _member_name(info)
                is_dir = name.endswith("/") or bool(info.external_attr & 0x10)
                encrypted = bool(info.flag_bits & 1)
                if not is_dir:
                    file_count += 1
                    total_size += info.file_size
                    encrypted_count += int(encrypted)

                if len(members) >= MAX_MEMBERS or not remaining:
                    truncated = True
                    continue
                path = _display_path(name)
                if not path or len(path) > remaining or "\x00" in info.orig_filename:
                    truncated = True
                    continue
                remaining -= len(path)
                members.append({
                    "path": path,
                    "is_dir": is_dir,
                    "size": 0 if is_dir else info.file_size,
                    "encrypted": encrypted,
                })
    except DirectoryTooLarge:
        return {"kind": "none", "reason": "ZIP 目录信息超过 2 MiB，请用压缩软件查看。"}
    except (BadZipFile, OSError, ValueError, NotImplementedError, OverflowError, struct.error):
        return {"kind": "none", "reason": "无法读取 ZIP 目录，文件可能已损坏或使用了不支持的格式。"}

    return {
        "kind": "zip",
        "members": members,
        "file_count": file_count,
        "total_size": total_size,
        "encrypted_count": encrypted_count,
        "truncated": truncated,
    }
