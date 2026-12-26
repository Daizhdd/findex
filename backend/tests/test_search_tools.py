from __future__ import annotations

import time
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import document_jobs
from app.db import Database
from app.main import create_app
from app.scanner import scan_mount

ORIGIN = "http://127.0.0.1:8765"


@pytest.fixture
def sample(tmp_path):
    root = tmp_path / "files"
    root.mkdir()
    (root / "说明.md").write_text("项目合同 2026\n期末清点原材料，新品 ALPHA-SKU。", encoding="utf8")
    (root / "保密密码.txt").write_text("敏感不可见", encoding="utf8")
    (root / "另一个.txt").write_text("期末报告", encoding="utf-16")
    (root / "分区.csv").write_bytes("区域,清点结果".encode("gb18030"))
    app = create_app(tmp_path / "index"/"vault.db", enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(root))["id"]
    scan_mount(db, mid)
    with TestClient(app, base_url=ORIGIN, headers={"Origin":ORIGIN}) as client:
        yield db, mid, root, client


def wait_job(client):
    for _ in range(300):
        info = client.get("/api/search/documents").json()
        if info["job"]["status"] != "running":
            return info
        time.sleep(.01)
    pytest.fail("Document worker never settled")


def test_fulltext_consent_search_clear_and_mount_removal(sample):
    db, mid, root, client = sample
    base = f"/api/search/documents/{mid}"
    assert db.query_entries(q="正文:期末")[1] == 0
    assert client.post(base, headers={"Origin":"https://outside.invalid"}).status_code == 403
    assert client.post(base).is_success
    state=wait_job(client)
    assert state["mounts"][0]["indexed"] == 3 and state["mounts"][0]["processed"] == 4
    assert db.query_entries(q="期末")[1] == 0
    assert db.query_entries(q="正文：期末")[1] == 2
    assert db.query_entries(q="正文:清点")[1] == 2
    assert db.query_entries(q="正文:敏感不可见")[1] == 0
    assert db.query_entries(q="正文:期末 原材料")[1] == 1
    hits = client.post("/api/entries/search",json={"q":"正文:alpha-sku","exts":"md"}).json()
    assert hits["items"][0]["search_hit"]["match"] == "ALPHA-SKU"
    assert db.query_entries(q='正文:"项目合同 2026"')[1] == 1
    assert db.query_entries(q='正文:"项目合同 2025"')[1] == 0
    assert db.query_entries(q="正文:期末",mount_id=mid,exts="txt")[1] == 1
    assert not client.post("/api/entries/search",json={"q":"正文:"}).is_success
    assert Database(db.db_path).query_entries(q="正文:清点原材料")[1] == 1
    (root / "说明.md").write_text("改成新版正文",encoding="utf8")
    scan_mount(db,mid)
    assert db.query_entries(q="正文:清点原材料")[1] == 0
    client.post(base)
    assert wait_job(client)["job"]["total"] == 1
    assert db.query_entries(q="正文:新版正文")[1] == 1
    db.update_mount(mid,{"enabled":False})
    assert db.query_entries(q="正文:新版正文")[1] == 0
    assert client.post(base).status_code == 409
    db.update_mount(mid,{"enabled":True})
    assert client.delete(base).is_success
    assert db.query_entries(q="正文:新版正文")[1] == 0
    assert db.query_entries()[1] == 4
    client.post(base)
    wait_job(client)
    db.delete_mount(mid)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM document_text").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM document_fts WHERE document_fts MATCH '新版正文'").fetchone()[0] == 0


def test_cancel_and_mutex(sample,monkeypatch):
    db,mid,root,client=sample
    arrived,go=threading.Event(),threading.Event()
    def slow(db,eid):
        arrived.set()
        go.wait(3)
        return "测试", "ok"
    monkeypatch.setattr(document_jobs,"read_document",slow)
    base=f"/api/search/documents/{mid}"
    client.post(base)
    assert arrived.wait(2)
    try:
        assert client.post(base).status_code == client.delete(base).status_code == 409
        assert client.post("/api/search/documents/cancel").is_success
    finally:
        go.set()
    assert wait_job(client)["job"]["status"] == "cancelled"


def test_saved_queries_and_fields(sample):
    db,mid,root,client=sample
    eid=db.query_entries(q="文件名:说明")[0][0]["id"]
    db.update_entry(eid,note="财务记录")
    db.set_entry_tags(eid,[db.create_tag("财务复核")["id"]])
    assert db.query_entries(q="标签:财务")[1] == 1
    assert db.query_entries(q="备注:记录")[1] == 1
    assert db.query_entries(q="文件名:财务")[1] == 0
    assert db.query_entries(q="摘要:记录")[1] == 0
    url="/api/search/saved"
    body={"name":"复核","params":{"q":"标签:财务","mount_id":mid,"exts":"md","sort_by":"name"}}
    assert client.post(url,json=body).is_success
    assert client.post(url,json=body).status_code==409
    item=client.get(url).json()[0]
    assert item["params"]["mount_id"] == mid and item["params"]["sort_by"] == "name"
    assert client.delete(url+"/"+str(item["id"])).is_success and not client.get(url).json()


def test_cross_page_and_note_preview_guard(sample):
    db,mid,root,client=sample
    for i in range(225):
        (root/f"合同{i:03}.txt").write_text("demo")
    scan_mount(db,mid)
    params={"q":"合同","mount_id":mid,"exts":"txt","sort_by":"name","sort_dir":"asc","offset":100}
    rows=client.post("/api/entries/selection",json=params).json()["items"]
    assert len(rows)==225 and rows[0]["name"]=="合同000.txt" and "note" not in rows[0]
    eid=rows[0]["id"]
    db.update_entry(eid,note="原注释  ")
    url="/api/entries/batch/notes"
    body={"entry_ids":[r["id"] for r in rows],"mode":"append","note":"已校对"}
    assert client.post(url,json=body).status_code==409
    plan=client.post(url+"/preview",json=body).json()
    assert plan["changed"]==225 and plan["existing"]==1
    db.update_entry(rows[-1]["id"], note="另一个窗口刚改的备注")
    assert client.post(url,json={**body,"revision":plan["revision"]}).status_code==409
    assert db.get_entry(eid)["note"]=="原注释  "
    plan=client.post(url+"/preview",json=body).json()
    receipt=client.post(url,json={**body,"revision":plan["revision"]}).json()
    assert receipt["changed"]==225 and db.get_entry(eid)["note"]=="原注释  \n已校对"
    assert db.query_entries(q="备注:已校对")[1]==225
    assert client.post("/api/entries/batch/undo",json={"token":receipt["undo_token"]}).json()["restored"]==225
    assert db.get_entry(eid)["note"]=="原注释  "
