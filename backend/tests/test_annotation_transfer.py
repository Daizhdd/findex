import os
import shutil

import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.scanner import scan_mount
from app import annotation_transfer

ORIGIN = "http://127.0.0.1:8765"


def client_for(root):
    app = create_app(root / "index.db", enable_watcher=False)
    return TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})


def url(mid, action):
    return f"/api/mounts/{mid}/annotations/{action}"


def eid(db, mid, name):
    return db.query_entries(mount_id=mid, q="文件名:" + name)[0][0]["id"]


@pytest.fixture
def pair(tmp_path):
    src = tmp_path / "private-directory"
    dst = tmp_path / "moved"
    (src / "客户").mkdir(parents=True)
    for name in ["合同.txt", "进度.txt", "不一致.txt", "找不到.txt", "账单.txt"]:
        (src / "客户" / name).write_text("仅属于源文件的原文" + name, encoding="utf8")
    shutil.copytree(src, dst)
    (dst / "客户/找不到.txt").unlink()
    (dst / "客户/不一致.txt").write_text("新文件", encoding="utf8")
    with client_for(tmp_path / "source") as c1, client_for(tmp_path / "target") as c2:
        d1, d2 = c1.app.state.db, c2.app.state.db
        a = d1.create_mount(str(src))["id"]
        b = d2.create_mount(str(dst))["id"]
        scan_mount(d1, a)
        scan_mount(d2, b)
        label = d1.create_tag("重点", "#336655")
        for name in ["合同", "进度", "不一致", "找不到"]:
            num = eid(d1, a, name)
            d1.update_entry(num, starred=True, note="项目复核")
            d1.batch_update_tags([num], [label["id"]])
        d2.update_entry(eid(d2, b, "进度"), note="本机备注勿动")
        yield c1, c2, a, b, src, dst


def restore(client, mid, raw):
    plan = client.post(url(mid, "preview"), content=raw)
    assert plan.status_code == 200, plan.text
    return client.post(
        url(mid, "apply"),
        content=raw,
        headers={"X-Findex-Preview": plan.json()["token"]},
    )


def test_portable_between_databases_and_undo(pair):
    source, target, a, b, src, dst = pair
    db = target.app.state.db
    originals = {f: f.stat().st_mtime_ns for f in dst.rglob("*") if f.is_file()}
    r = source.post(url(a, "export"), json={})
    assert r.status_code == 200 and r.headers["x-findex-count"] == "4"
    assert all(
        text not in r.text
        for text in [
            "private-directory",
            "源文件的原文",
            "合同协议",
            "发票账单",
            "ai_summary",
            "api_key",
        ]
    )
    plan = target.post(url(b, "preview"), content=r.content).json()
    assert (plan["ready"], plan["missing"], plan["changed"], plan["conflicts"]) == (
        2,
        1,
        1,
        1,
    )
    assert (plan["stars"], plan["notes"], plan["tags"]) == (2, 1, 2)
    assert db.query_entries(starred=True)[1] == 0
    result = target.post(
        url(b, "apply"), content=r.content, headers={"X-Findex-Preview": plan["token"]}
    )
    assert result.json()["changed"] == 2
    assert (
        target.post(
            url(b, "apply"),
            content=r.content,
            headers={"X-Findex-Preview": plan["token"]},
        ).status_code
        == 409
    )
    assert db.query_entries(q="备注:项目复核")[1] == 1
    assert db.query_entries(q="标签:重点")[1] == 2
    assert db.query_entries(q="备注:本机备注")[1] == 1
    repeat = target.post(url(b, "preview"), content=r.content).json()
    assert repeat["ready"] == 0 and not repeat["token"]
    undo = target.post(
        "/api/entries/batch/undo", json={"token": result.json()["undo_token"]}
    )
    assert undo.json()["restored"] == 2
    assert (
        db.query_entries(q="项目复核")[1] == 0
        and db.query_entries(starred=True)[1] == 0
    )
    assert (
        db.query_entries(q="标签:重点")[1] == 0
        and db.query_entries(q="标签:合同协议")[1] == 1
    )
    assert db.query_entries(q="备注:本机备注")[1] == 1
    assert not any(t["name"] == "重点" for t in db.list_tags())
    assert originals == {f: f.stat().st_mtime_ns for f in dst.rglob("*") if f.is_file()}


def test_selection_and_conflict_on_both_sides(pair):
    source, target, a, b, src, dst = pair
    db = target.app.state.db
    raw = source.post(url(a, "export"), json={"stars": False, "notes": False}).content
    assert b'"star":true' not in raw and "项目复核" not in raw.decode()
    token = target.post(url(b, "preview"), content=raw).json()["token"]
    db.update_entry(eid(db, b, "合同"), note="新改动")
    assert (
        target.post(
            url(b, "apply"), content=raw, headers={"X-Findex-Preview": token}
        ).status_code
        == 409
    )
    token = target.post(url(b, "preview"), content=raw).json()["token"]
    assert (
        target.post(
            url(b, "apply"), content=raw + b" ", headers={"X-Findex-Preview": token}
        ).status_code
        == 409
    )
    assert db.query_entries(q="标签:重点")[1] == 0
    receipt = restore(target, b, raw).json()
    db.update_entry(eid(db, b, "进度"), note="手工新改动")
    undo = target.post(
        "/api/entries/batch/undo", json={"token": receipt["undo_token"]}
    ).json()
    assert undo["restored"] == 1 and undo["skipped"] == 1
    assert db.query_entries(q="手工新改动")[1] == 1


@pytest.mark.parametrize(
    "bad", ["../other", "C:/test", "/tmp/x", "a\\file", "a/../b", ""]
)
def test_reject_absolute_or_traversal_paths(pair, bad):
    source, target, a, b, *_ = pair
    archive = source.post(url(a, "export"), json={}).json()
    archive["items"][0]["path"] = bad
    assert target.post(url(b, "preview"), json=archive).status_code == 400


def test_invalid_archive_origin_and_disabled_mount(pair, monkeypatch):
    source, target, a, b, *_ = pair
    archive = source.post(url(a, "export"), json={}).json()
    assert target.post(url(b, "apply"), json=archive).status_code == 409
    assert (
        source.post(
            url(a, "export"), json={}, headers={"Origin": "https://bad.invalid"}
        ).status_code
        == 403
    )
    target.app.state.db.update_mount(b, {"enabled": False})
    assert target.post(url(b, "preview"), json=archive).status_code == 409
    archive["items"].append(archive["items"][0])
    assert target.post(url(b, "preview"), json=archive).status_code == 400
    monkeypatch.setattr(annotation_transfer, "MAX_BYTES", 10)
    assert target.post(url(b, "preview"), json=archive).status_code == 413


def test_preserve_annotations_from_offline_source_and_ignore_changed_large_file(
    tmp_path,
):
    src, dst = tmp_path / "old", tmp_path / "new"
    src.mkdir()
    (src / "big.txt").write_bytes(b"A" * 100000)
    shutil.copytree(src, dst)
    old = (src / "big.txt").stat()
    (dst / "big.txt").write_bytes(b"A" * 40000 + b"Z" * 20000 + b"A" * 40000)
    os.utime(dst / "big.txt", (old.st_atime, old.st_mtime + 10))
    with client_for(tmp_path / "local") as c:
        db = c.app.state.db
        a = db.create_mount(str(src))["id"]
        b = db.create_mount(str(dst))["id"]
        scan_mount(db, a)
        scan_mount(db, b)
        db.update_entry(eid(db, a, "big"), note="保留旧记录")
        (src / "big.txt").unlink()
        scan_mount(db, a)
        backup = c.post(url(a, "export"), json={}).content
        plan = c.post(url(b, "preview"), content=backup).json()
        assert plan["changed"] == 1 and plan["ready"] == 0


def test_selected_fields_bound_to_preview_and_archive_exclusion(pair):
    src, dst, a, b, root, _ = pair
    raw = src.post(url(a, "export"), json={}).content
    (root / "archive.findexpack").write_bytes(raw)
    scan_mount(src.app.state.db, a)
    assert src.app.state.db.query_entries(exts="findexpack")[1] == 0
    opts = "?notes=false&tags=false"
    plan = dst.post(url(b, "preview") + opts, content=raw).json()
    assert plan["stars"] == 2 and plan["notes"] == plan["tags"] == 0
    assert (
        dst.post(
            url(b, "apply"), content=raw, headers={"X-Findex-Preview": plan["token"]}
        ).status_code
        == 409
    )
    token = dst.post(url(b, "preview") + opts, content=raw).json()["token"]
    assert dst.post(
        url(b, "apply") + opts, content=raw, headers={"X-Findex-Preview": token}
    ).is_success
    assert dst.app.state.db.query_entries(starred=True)[1] == 2
    assert dst.app.state.db.query_entries(q="备注:项目复核")[1] == 0


def test_reused_tag_retained_after_undo(pair):
    src, dst, a, b, *_ = pair
    db = dst.app.state.db
    raw = src.post(url(a, "export"), json={}).content
    result = restore(dst, b, raw).json()
    tag = next(t for t in db.list_tags() if t["name"] == "重点")
    db.create_collection("独立用途", "layers", "", {"tag_names": ["重点"]})
    assert dst.post(
        "/api/entries/batch/undo", json={"token": result["undo_token"]}
    ).is_success
    assert any(t["id"] == tag["id"] for t in db.list_tags())
