from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import scanner
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as test_client:
        yield test_client


def mount(client: TestClient, root: Path) -> int:
    res = client.post("/api/mounts", json={"path": str(root), "name": "测试目录"})
    assert res.status_code == 200, res.text
    return res.json()["mount"]["id"]


def test_search_literal_characters_and_pasted_paths(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "档案"
    (root / "财务!").mkdir(parents=True)
    sample = root / "财务!" / "预算_50%.txt"
    sample.write_bytes(b"x")
    (root / "财务!" / "预算A50元.txt").write_bytes(b"y")
    mount(client, root)

    for term in ("%", "_", "预算_50%", r"财务!\预算_", str(sample).replace("\\", "/")):
        found = client.get("/api/entries", params={"q": term}).json()
        assert [item["name"] for item in found["items"]] == [sample.name]
    for rules in ({"name_contains": "_"}, {"path_contains": r"财务!\预算_50%"}):
        res = client.post("/api/collections/preview", json={"name": "测试", "rules": rules})
        assert res.json()["total"] == 1


def test_explorer_quoted_paths_match_only_requested_files(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "报价 2026"
    root.mkdir()
    a, b = root / "预算_50%.txt", root / "会议 记录.txt"
    for file in (a, b, root / (a.name + ".bak"), root / "其他.txt"):
        file.write_bytes(b"x")
    mount(client, root)
    for separator in ("\r\n", " ", ""):
        query = f'"{a}"{separator}"{b.as_posix()}"{separator}"{a}"'
        result = client.get("/api/entries", params={"q": query}).json()
        assert result["total"] == 2
        assert {row["name"] for row in result["items"]} == {a.name, b.name}
    result = client.get("/api/entries", params={"q": f'"{a}"'}).json()
    assert [row["name"] for row in result["items"]] == [a.name]


def test_path_list_body_preserves_paging_and_filters(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "多路径"
    root.mkdir()
    a, b = root / "first.txt", root / "second.txt"
    for file in (a, b, root / "omitted.txt"):
        file.write_bytes(b"sample")
    mount_id = mount(client, root)
    paths = [a, b, a, *(root / f"未索引的文件 {i}.txt" for i in range(700))]
    body = {"q": "\r\n".join(f'"{p}"' for p in paths), "limit": 1, "offset": 1,
            "mount_id": mount_id, "sort_by": "name", "sort_dir": "asc"}
    endpoint = "/api/entries/search"
    result = client.post(endpoint, json=body).json()
    assert result["total"] == 2 and result["items"][0]["name"] == b.name
    assert client.post(endpoint, json={**body, "starred": True}).json()["total"] == 0
    for bad in ({"limit": 501}, {"offset": -1}, {"sort_by": "invalid"}):
        assert client.post(endpoint, json=bad).status_code == 422
        assert client.get("/api/entries", params=bad).status_code == 422
    assert client.post(endpoint, json={"q": " ".join(map(str, range(1000)))}).status_code == 400


def test_filter_ranges_and_collection_intersect_before_paging(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "files"
    root.mkdir()
    start = 1_750_000_000
    for name, size, delta in [
        ("a.PDF", 2, 0), ("b.pdf", 3, 86399.5), ("c.pdf", 2, 86400),
        ("d.pdf", 2, -1), ("e.pdf", 4, 10), ("f.txt", 2, 10), ("g.xlsx", 3, 10),
        ("small.pdf", 1, 0),
    ]:
        path = root / name
        path.write_bytes(b"x" * size)
        os.utime(path, (start, start + delta))
    mount(client, root)
    collection = client.post("/api/collections", json={
        "name": "报表", "rules": {"exts": ["pdf", "txt"], "min_size": 2},
    }).json()
    params = {
        "collection_id": collection["id"], "exts": ".PDF, xlsx,pdf", "min_size": 1, "max_size": 3,
        "modified_after": start, "modified_before": start + 86400,
        "sort_by": "name", "sort_dir": "asc", "limit": 1,
    }
    first = client.get("/api/entries", params=params).json()
    last = client.post("/api/entries/search", json={**params, "offset": 1}).json()
    assert first["total"] == last["total"] == 2
    assert [e["name"] for e in first["items"] + last["items"]] == ["a.PDF", "b.pdf"]
    exact = {**params, "q": f'"{root / "f.txt"}" "{root / "b.pdf"}"'}
    assert client.post("/api/entries/search", json=exact).json()["total"] == 1
    assert client.get("/api/entries", params={**params, "max_size": 1}).json()["total"] == 0


def test_filter_tag_note_and_zero_byte_states(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "files"
    root.mkdir()
    for name in ("invoice.txt", "manual.txt", "blank.txt"):
        (root / name).write_bytes(b"")
    mount(client, root)
    entries = {e["name"]: e["id"] for e in client.get("/api/entries").json()["items"]}
    tag = client.post("/api/tags", json={"name": "资料"}).json()
    manual = "/api/entries/" + str(entries["manual.txt"])
    client.put(manual + "/tags", json={"tag_ids": [tag["id"]]})
    client.patch(manual, json={"note": "备忘"})
    client.patch("/api/entries/" + str(entries["blank.txt"]), json={"note": " \n\t　"})

    def names(**params):
        page = client.get("/api/entries", params=params).json()
        return {item["name"] for item in page["items"]}

    assert names(has_tags=True) == {"invoice.txt", "manual.txt"}
    assert names(has_tags=False, has_note=False, max_size=0) == {"blank.txt"}
    assert names(has_tags=True, has_note=False) == {"invoice.txt"}
    assert names(has_note=True, min_size=0, max_size=0) == {"manual.txt"}
    assert names(has_tags=False, tag_id=tag["id"]) == set()
    assert names(min_size=1) == set()


@pytest.mark.parametrize("bad", [
    {"min_size": -1}, {"min_size": 2, "max_size": 1}, {"max_size": 2**63},
    {"modified_after": 0, "modified_before": 0}, {"exts": "pdf,../txt"},
    {"exts": ",".join(str(i) for i in range(33))}, {"exts": "x" * 33},
])
def test_invalid_filters_rejected_for_search_and_mirror(client: TestClient, bad: dict) -> None:
    assert client.get("/api/entries", params=bad).status_code == 422
    assert client.post("/api/entries/search", json=bad).status_code == 422
    mirror = {**bad, "target_dir": "unused", "preview": True}
    assert client.post("/api/actions/export-mirror", json=mirror).status_code == 422


def test_stable_paging_with_tied_sizes(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "files"
    root.mkdir()
    for i in range(227):
        (root / f"文件{i}.txt").write_bytes(b"a")
    mount(client, root)
    params = {"limit": 200, "sort_by": "size"}
    first = client.get("/api/entries", params=params).json()
    last = client.get("/api/entries", params={**params, "offset": 200}).json()
    assert first["total"] == last["total"] == 227
    ids = [item["id"] for item in first["items"] + last["items"]]
    assert len(ids) == len(set(ids)) == 227
    assert ids == sorted(ids, reverse=True)


def test_bounded_utf8_preview(tmp_path: Path, client: TestClient, monkeypatch) -> None:
    root = tmp_path / "files"
    root.mkdir()
    target = root / "预览.txt"
    text = "x" * (65536 - 1)
    target.write_text(text + "好" * 20000, encoding="utf-8")
    mount(client, root)
    entry = client.get("/api/entries").json()["items"][0]
    original_open = Path.open
    reads = []

    class GuardedFile:
        def __enter__(self):
            self.stream = original_open(target, "rb")
            return self

        def __exit__(self, *_args):
            self.stream.close()

        def read(self, size: int = -1) -> bytes:
            reads.append(size)
            return self.stream.read(size)

    def guarded_open(path: Path, *args, **kwargs):
        if path == target.resolve():
            return GuardedFile()
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    preview = client.get(f"/api/entries/{entry['id']}/preview").json()
    assert reads == [65537]
    assert preview == {"kind": "text", "content": text, "truncated": True}


def test_duplicate_detail_and_same_mtime_edits(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "files"
    root.mkdir()
    a, b = root / "a.txt", root / "b.txt"
    for path in (a, b):
        path.write_bytes(b"x" * 100_000)
    mount_id = mount(client, root)
    entry_id = client.get("/api/entries").json()["items"][0]["id"]
    tag = client.post("/api/tags", json={"name": "复核"}).json()
    client.put(f"/api/entries/{entry_id}/tags", json={"tag_ids": [tag["id"]]})
    check = client.get("/api/health-checkup").json()
    assert check["duplicate_group_count"] == 1
    for item in check["duplicate_groups"][0]["items"]:
        assert item["mount_path"] == str(root.resolve())
        assert item["starred"] is False and item["is_project"] is False
        assert isinstance(item["tags"], list)
        if item["id"] == entry_id:
            assert item["tags"][0]["name"] == tag["name"]
        # Simulate a database upgraded from a version with persisted full hashes.
        client.app.state.db.update_full_hash(item["id"], item["full_hash"])

    before = b.stat()
    with b.open("r+b") as stream:
        stream.seek(50_000)
        stream.write(b"y")
    os.utime(b, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert client.post(f"/api/mounts/{mount_id}/scan").status_code == 200
    assert client.get("/api/health-checkup").json()["duplicate_groups"] == []


def test_duplicate_coverage_and_changed_files(tmp_path: Path, client: TestClient, monkeypatch) -> None:
    root = tmp_path / "files"
    root.mkdir()
    for name in ("a", "b", "c", "d"):
        (root / name).write_bytes(b"long" if name < "c" else b"xy")
    mount(client, root)
    monkeypatch.setattr(scanner, "DUPLICATE_GROUP_LIMIT", 1)
    summary = client.get("/api/health-checkup").json()
    assert summary["duplicate_check"] == {"checked_groups": 1, "truncated": True, "skipped_files": 0}
    assert summary["duplicate_group_count"] == 1
    full = client.get("/api/health-checkup?full=true").json()
    assert full["duplicate_group_count"] == 2
    assert full["duplicate_check"]["truncated"] is False

    # A concurrent change must not contribute a stale match or a false all-clear.
    original_hash = scanner.compute_full_hash

    def hash_then_change(path: Path) -> str:
        digest = original_hash(path)
        if path.name == "a":
            path.write_bytes(b"changed")
        return digest

    monkeypatch.setattr(scanner, "compute_full_hash", hash_then_change)
    changed = client.get("/api/health-checkup").json()
    assert changed["duplicate_group_count"] == 0
    assert changed["duplicate_check"]["skipped_files"] == 1


def test_preview_headers_keep_originals_isolated(tmp_path: Path, client: TestClient) -> None:
    root = tmp_path / "docs"
    root.mkdir()
    (root / "书签.html").write_text("<p>书签</p>", encoding="utf-8")
    (root / "图形.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    (root / "样例.pdf").write_bytes(b"%PDF-1.4")
    mount(client, root)
    for item in client.get("/api/entries").json()["items"]:
        base = f"/api/entries/{item['id']}"
        raw = client.get(base + "/raw")
        assert raw.status_code == 200
        assert raw.headers["x-content-type-options"] == "nosniff"
        if item["ext"] == ".pdf":
            assert "content-disposition" not in raw.headers
            assert raw.headers["content-type"] == "application/pdf"
            continue
        assert "sandbox" in raw.headers["content-security-policy"]
        if item["ext"] == ".html":
            assert raw.headers["content-disposition"].startswith("attachment")
        else:
            thumb = client.get(base + "/thumbnail")
            assert "sandbox" in thumb.headers["content-security-policy"]
