import os
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.scanner import scan_mount
from app.version_families import MAX_LINES, normalize_family_stem

ORIGIN = "http://127.0.0.1:8765"
API = "/api/version-families"


@pytest.mark.parametrize("stem,expected", [
    ("2026-11-20_报价单-第1版（2）", "报价单"),
    ("预算_修订版_v2.3-2026.12.27", "预算"),
    ("2026_01_31-预算（最终版）", "预算"),
    ("交付清单版2_第2稿", "交付清单"),
    ("Design-Brief_20261227_REV2 (1)", "design brief"),
    ("Report.R3.wip_backup", "report"),
    ("合同v1副本", "合同"),
    ("Finalist", "finalist"), ("renew", "renew"), ("threshold", "threshold"),
    ("cover3", "cover3"), ("report2025", "report2025"),
])
def test_stems(stem, expected):
    assert normalize_family_stem(stem) == expected


@pytest.mark.parametrize("stem", [
    "A-v1", "1_2_3-v2", "20260101", "最终版", "v2.3", "IMG_20261115", "IMG_1234 (1)",
    "DSC01234_副本", "Screenshot_2026-12-31_143500", "photo-20260101", "微信图片_20260101121000",
    "新建文本文档（2）", "Untitled-1", "DSCN-0001", "draft", "copy (2)",
])
def test_generic_and_burst_stems(stem):
    assert normalize_family_stem(stem) == ""


@pytest.fixture()
def library(tmp_path):
    app = create_app(db_path=tmp_path / "data" / "index.db", enable_watcher=False)
    db = app.state.db
    roots = [tmp_path / "客户", tmp_path / "交付"]
    for i, root in enumerate(roots):
        root.mkdir()
        version = i + 1
        for name, content in (
            (f"清单_v{version}.txt", "相同\n" + ("待确认" if i == 0 else "已确认\n新增")),
            ("常量.txt", "不变"),
            ("同名.md", str(i)),
            (f"表格_第{version}稿.csv", "a,b\n1,2"),
            (f"样本_v{version}.bin", "\0二进制"),
            (f"IMG_2026122{version}.jpg", "burst"),
        ):
            (root / name).write_text(content, encoding="utf-8")
        with ZipFile(root / f"协议_v{version}.docx", "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="urn:word"><w:body>'
                             f'<w:p><w:r><w:t>协议第{version}版</w:t></w:r></w:p></w:body></w:document>')
        for file in root.iterdir():
            mtime = 1700000000 if file.name == "常量.txt" else 1700000000 + i * 10
            os.utime(file, (mtime, mtime))
        scan_mount(db, db.create_mount(str(root), name=root.name)["id"])
    ids = {e["name"]: e["id"] for e in db.query_entries()[0]}
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client, db, ids, roots


def test_cross_mount_scope_paging_and_fingerprint(library, monkeypatch):
    client, db, ids, roots = library
    monkeypatch.setattr("app.version_families.ensure_entry_safe_path", lambda *a, **k: pytest.fail("disk lookup"))
    data = client.get(API).json()
    assert {g["stem"] for g in data["items"]} == {"同名", "清单", "表格", "协议", "样本"}
    assert data["total"] == 5 and data["total_files"] == 10
    assert data["history_bytes"] == sum(g["members"][1]["size"] for g in data["items"])
    assert data["items"][0]["history_bytes"] == max(g["history_bytes"] for g in data["items"])
    for group in data["items"]:
        latest, old = group["members"]
        assert [latest["mount_name"], old["mount_name"]] == ["交付", "客户"]
        assert latest["is_latest"] and not old["is_latest"]
        assert old["same_fingerprint_as_latest"] == (group["stem"] in ("表格", "样本"))
    assert client.get(API, params={"mount_id": latest["mount_id"]}).json()["total"] == 0
    by_name = client.get(API, params={"q": "清单_v1", "sort": "latest"}).json()
    assert by_name["total_files"] == 2 and by_name["items"][0]["latest_id"] == ids["清单_v2.txt"]
    assert client.get(API, params={"q": "客户", "limit": 1, "offset": 4, "sort": "count"}).json()["total"] == 5
    assert client.get(API, params={"category": "image"}).json()["total"] == 0
    assert client.get(API, params={"limit": 0}).status_code == 422


def test_inactive_missing_and_projects(library):
    client, db, ids, _ = library
    left, right = ids["清单_v1.txt"], ids["清单_v2.txt"]
    pair = {"left_id": left, "right_id": right}
    with db.connect() as conn:
        conn.execute("UPDATE entries SET missing_since=100 WHERE id=?", (left,))
        conn.execute("UPDATE entries SET is_project=1 WHERE id=?", (ids["协议_v1.docx"],))
    assert client.get(API).json()["total"] == 3
    assert client.get(API + "/diff", params=pair).status_code == 404
    db.update_mount(db.get_entry(right)["mount_id"], {"enabled": False})
    assert client.get(API).json()["total"] == 0
    pair = {"left_id": ids["样本_v1.bin"], "right_id": ids["样本_v2.bin"]}
    assert client.get(API + "/diff", params=pair).status_code == 404
    assert client.post(API + "/mark", json={"latest_id": pair["left_id"],
                      "archive_ids": [pair["right_id"]]}).status_code == 404


@pytest.mark.parametrize("pattern,added,removed", [
    ("清单_v{}.txt", ["已确认", "新增"], ["待确认"]),
    ("协议_v{}.docx", ["协议第2版"], ["协议第1版"]),
    ("表格_第{}稿.csv", [], []),
])
def test_text_diff(library, pattern, added, removed):
    client, db, ids, roots = library
    before = {f: f.stat().st_mtime_ns for root in roots for f in root.iterdir()}
    pair = {"left_id": ids[pattern.format(1)], "right_id": ids[pattern.format(2)]}
    data = client.get(API + "/diff", params=pair).json()
    assert data["kind"] == "text" and not data["truncated"] and data["mtime_delta"] == 10
    assert data["size_delta"] == data["right"]["size"] - data["left"]["size"]
    assert (data["insertions"], data["deletions"]) == (len(added), len(removed))
    assert [l["text"] for l in data["lines"] if l["kind"] == "insert" and not l["left_line"]] == added
    assert [l["text"] for l in data["lines"] if l["kind"] == "delete" and not l["right_line"]] == removed
    if pattern.endswith(".txt"):
        assert data["lines"][0] == {"kind": "equal", "left_line": 1, "right_line": 1, "text": "相同"}
    assert all(f.stat().st_mtime_ns == stamp for f, stamp in before.items())


def test_fallback_and_bounds(library):
    client, db, ids, roots = library
    data = client.get(API + "/diff", params={"left_id": ids["样本_v1.bin"], "right_id": ids["样本_v2.bin"]}).json()
    assert data["kind"] == "metadata" and data["reason"] and not data["lines"]
    (roots[0] / "清单_v1.txt").write_text("old\n" * 50000)
    assert client.get(API + "/diff", params={"left_id": ids["清单_v1.txt"],
                      "right_id": ids["清单_v2.txt"]}).status_code == 409
    scan_mount(db, db.get_entry(ids["清单_v1.txt"])["mount_id"])
    data = client.get(API + "/diff", params={"left_id": ids["清单_v1.txt"], "right_id": ids["清单_v2.txt"]}).json()
    assert data["truncated"] and data["deletions"] == MAX_LINES


def test_ties_and_snapshot_consistency(library, monkeypatch):
    client, db, ids, roots = library
    older, newer = ids["清单_v1.txt"], ids["清单_v2.txt"]
    with db.connect() as conn:
        conn.execute("UPDATE entries SET mtime=1, size=10 WHERE id IN (?,?)", (older, newer))
    original = db._attach_tags

    def concurrent_edit(conn, members):
        # A writer commits after grouping but before the timeline query is complete.
        with db.connect() as writer:
            writer.execute("UPDATE entries SET size=20 WHERE id=?", (older,))
            writer.execute("UPDATE entries SET note='新备注' WHERE id=?", (newer,))
        return original(conn, members)

    monkeypatch.setattr(db, "_attach_tags", concurrent_edit)
    report = client.get(API, params={"q": str(roots[0] / "清单_v1.txt")}).json()
    assert report["items"][0]["latest_id"] == max(older, newer)
    assert not report["items"][0]["members"][0]["note"]
    monkeypatch.setattr(db, "_attach_tags", original)
    assert client.get(API, params={"q": "清单"}).json()["items"][0]["latest_id"] == older
    expected = [{"id": eid, "mtime": 1, "size": 10} for eid in (older, newer)]
    assert client.post(API + "/mark", json={"latest_id": newer, "archive_ids": [older],
                      "expected": expected}).status_code == 409
    assert not db.get_entry(newer)["starred"]


def test_path_escape_and_disk_missing(library):
    client, db, ids, roots = library
    left = ids["清单_v1.txt"]
    pair = {"left_id": left, "right_id": ids["清单_v2.txt"]}
    (roots[0] / "清单_v1.txt").unlink()
    assert client.get(API + "/diff", params=pair).status_code == 404
    outside = roots[0].parent / "outside.txt"
    outside.write_text("private")
    with db.connect() as conn:
        conn.execute("UPDATE entries SET path=? WHERE id=?", (str(roots[0] / ".." / outside.name), left))
    assert client.get(API + "/diff", params=pair).status_code == 403


def test_link_outside_mount(library):
    client, db, ids, roots = library
    link = roots[0] / "link"
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(roots[1]), str(link))
    else:
        link.symlink_to(roots[1], target_is_directory=True)
    left = ids["清单_v1.txt"]
    with db.connect() as conn:
        conn.execute("UPDATE entries SET path=? WHERE id=?", (str(link / "清单_v2.txt"), left))
    pair = {"left_id": left, "right_id": ids["清单_v2.txt"]}
    assert client.get(API + "/diff", params=pair).status_code == 403


def test_mark_is_additive_atomic_and_reversible(library):
    client, db, ids, roots = library
    # Choose the older file explicitly.
    latest, old = ids["清单_v1.txt"], ids["清单_v2.txt"]
    db.set_entry_tags(old, [db.create_tag("保留")["id"]])
    db.update_entry(latest, note="人工备注")
    before = [db.get_entry(eid) for eid in (latest, old)]
    versions = {"latest_id": latest, "archive_ids": [old]}
    response = client.post(API + "/mark", json=versions).json()
    assert response["changed"] == 2 and response["undo_seconds"] == 60
    a, b = client.get(API, params={"q": "清单"}).json()["items"][0]["members"]
    assert b["starred"] and b["note"] == "人工备注"
    assert any(t["name"] == "当前版本" for t in b["tags"])
    assert {t["name"] for t in a["tags"] if t["source"] == "manual"} == {"保留", "历史版本"}
    assert db.list_activities()[0]["event_type"] == "version_mark"
    assert client.post(API + "/mark", json=versions).json()["changed"] == 0
    assert client.post(API + "/mark", json={**versions, "archive_ids": [ids["协议_v1.docx"]]}).status_code == 409
    assert client.post(API + "/mark", json={**versions, "archive_ids": [latest]}).status_code == 422
    undo = client.post("/api/entries/batch/undo", json={"token": response["undo_token"]}).json()
    assert undo["restored"] == 2
    assert before == [db.get_entry(eid) for eid in (latest, old)]
    assert not any(t["name"] in ("当前版本", "历史版本") for t in db.list_tags())
    custom = {**versions, "latest_tag": None, "star_latest": False, "archive_tag": "归档"}
    assert client.post(API + "/mark", json=custom).json()["changed"] == 1
    assert not db.get_entry(latest)["starred"]
    assert any(t["name"] == "归档" for t in db.get_entry(old)["tags"])
