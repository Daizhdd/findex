from __future__ import annotations

import struct
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.zip_preview import MAX_DIRECTORY_BYTES, MAX_MEMBERS, MAX_PATH_CHARS, zip_preview


def test_zip_preview_api_never_opens_members(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "source"
    root.mkdir()
    path = root / "资料.ZIP"
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("资料/报价.xlsx", b"abc")
        archive.writestr("empty/", b"")
        archive.writestr("notes.txt", b"x" * 1_000_000)
        archive.comment = b"file comment"

    def unexpected_open(*args, **kwargs):
        pytest.fail("preview must not open, extract or decompress members")

    monkeypatch.setattr(ZipFile, "open", unexpected_open)
    original = path.read_bytes()
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        assert client.post("/api/mounts", json={"path": str(root)}).status_code == 200
        entry = client.get("/api/entries").json()["items"][0]
        endpoint = f"/api/entries/{entry['id']}/preview"
        assert client.get(endpoint).json() == {
            "kind": "zip", "file_count": 2, "total_size": 1_000_003,
            "encrypted_count": 0, "truncated": False,
            "members": [
                {"path": "资料/报价.xlsx", "size": 3, "is_dir": False, "encrypted": False},
                {"path": "empty", "size": 0, "is_dir": True, "encrypted": False},
                {"path": "notes.txt", "size": 1_000_000, "is_dir": False, "encrypted": False},
            ],
        }
        assert path.read_bytes() == original and list(root.iterdir()) == [path]
        path.unlink()
        assert client.get(endpoint).status_code == 404


def test_zip_old_chinese_names_and_encryption_marker(tmp_path: Path) -> None:
    path = tmp_path / "legacy.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("abcd.pdf", b"test")
    # Fixture with a legacy GBK path and the encrypted bit set in the directory.
    data = bytearray(path.read_bytes().replace(b"abcd.pdf", "合同.pdf".encode("gbk")))
    data[data.index(b"PK\x01\x02") + 8] |= 1
    path.write_bytes(data)
    preview = zip_preview(path)
    assert preview["encrypted_count"] == 1
    assert preview["members"] == [
        {"path": "合同.pdf", "size": 4, "is_dir": False, "encrypted": True},
    ]


def test_zip_paths_are_virtual_and_unsafe_names_are_omitted(tmp_path: Path) -> None:
    path = tmp_path / "paths.zip"
    with ZipFile(path, "w") as archive:
        for name in ("../outside.txt", "/abs.txt", "C:/root.txt", "a/../b", "\u202efile", "a/" * 70 + "b"):
            archive.writestr(name, b"0")
        archive.writestr("./a//b.txt", b"1")
        archive.writestr(r"a\c.txt", b"2")
    preview = zip_preview(path)
    assert preview["truncated"] and preview["file_count"] == 8
    assert [m["path"] for m in preview["members"]] == ["a/b.txt", "a/c.txt"]


@pytest.mark.parametrize("count,width", [(MAX_MEMBERS + 2, 5), (250, 700)])
def test_zip_truncation_still_counts_whole_directory(tmp_path: Path, count: int, width: int) -> None:
    path = tmp_path / "many.zip"
    with ZipFile(path, "w") as archive:
        for i in range(count):
            archive.writestr(str(i).zfill(width), b"ab")
    preview = zip_preview(path)
    assert preview["file_count"] == count and preview["total_size"] == count * 2
    assert preview["truncated"]
    assert len(preview["members"]) == min(MAX_MEMBERS, MAX_PATH_CHARS // width)


def test_zip_large_payload_small_directory_and_large_directory_limit(tmp_path: Path) -> None:
    path = tmp_path / "large.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("payload", b"x" * (MAX_DIRECTORY_BYTES + 1))
    assert zip_preview(path)["total_size"] == MAX_DIRECTORY_BYTES + 1
    with ZipFile(path, "w") as archive:
        for i in range(36):
            archive.writestr(str(i) + "x" * 60000, b"")
    result = zip_preview(path)
    assert result["kind"] == "none" and "2 MiB" in result["reason"]


def test_empty_zip_and_unreadable_directory(tmp_path: Path) -> None:
    path = tmp_path / "empty.zip"
    with ZipFile(path, "w"):
        pass
    preview = zip_preview(path)
    assert preview["kind"] == "zip" and preview["members"] == [] and not preview["truncated"]
    for broken in (b"not a zip", b"PK\x05\x06", struct.pack("<4s18s", b"PK\x05\x06", b"\xff" * 18)):
        path.write_bytes(broken)
        assert zip_preview(path)["kind"] == "none"
