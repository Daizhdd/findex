from collections import Counter
from pathlib import Path

from app import scanner
from app.db import Database


def test_each_directory_enumerated_once_and_unchanged_fts_skipped(tmp_path, monkeypatch):
    root = tmp_path / "files"
    normal = root / "normal"
    project = normal / "site"
    project.mkdir(parents=True)
    (project / "package.json").write_text("{}")
    (project / "main.js").write_text("console.log(3)")
    (normal / "memo.txt").write_text("searchable")
    db = Database(tmp_path / "test.db")
    mount = db.create_mount(str(root))["id"]
    original = scanner.os.scandir
    calls = Counter()

    def counted(path):
        calls[Path(path)] += 1
        return original(path)

    monkeypatch.setattr(scanner.os, "scandir", counted)
    scanner.scan_mount(db, mount)
    assert calls == {root: 1, normal: 1, project: 1}
    before = db.query_entries(q="memo")[0][0]
    assert db.query_entries(q="site")[0][0]["project_file_count"] == 2
    scanner.scan_mount(db, mount)
    assert db.query_entries(q="memo")[0][0]["indexed_at"] == before["indexed_at"]
    (normal / "memo.txt").write_text("longer document")
    assert scanner.refresh_modified(db, mount, {normal / "memo.txt"})
    assert db.query_entries(q="memo")[0][0]["size"] == 15
    assert not scanner.refresh_modified(db, mount, {project / "main.js"})


def test_two_han_characters_cover_notes_tags_and_external_changes(tmp_path):
    import sqlite3
    root = tmp_path / "中文资料"
    root.mkdir()
    (root / "设计稿.txt").write_text("data")
    db = Database(tmp_path / "test.db")
    mid = db.create_mount(str(root))["id"]
    scanner.scan_mount(db, mid)
    eid = db.query_entries(q="计稿")[0][0]["id"]
    db.update_entry(eid, note="财务预算")
    assert db.query_entries(q="预算 设计")[1] == 1
    tid = db.create_tag("季度报销")["id"]
    db.set_entry_tags(eid, [tid])
    assert db.query_entries(q="报销")[1] == db.query_entries(q="jdbx")[1] == 1
    with sqlite3.connect(db.db_path) as conn:
        conn.execute("UPDATE entries SET note='内容修订' WHERE id=?", (eid,))
    conn.close()
    assert db.query_entries(q="预算")[1] == 0
    assert db.query_entries(q="修订")[1] == 1
    db = Database(db.db_path)
    assert db.query_entries(q="修订")[1] == 1
    db.delete_mount(mid)
    assert db.query_entries(q="修订")[1] == 0
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM entries_han").fetchone()


def test_common_han_terms_preserve_filters_and_secondary_matches(tmp_path):
    db = Database(tmp_path / "frequent.db")
    mid = db.create_mount(str(tmp_path))["id"]
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO entries(mount_id,path,rel_path,parent_dir,name,category,mtime,indexed_at) "
            "VALUES(?,?,?,'test',?,'document',?,0)",
            ((mid, str(i), str(i), "暑期预算" if i < 2100 else "发票", i) for i in range(2102)),
        )
    tag = db.create_tag("暑期预算")["id"]
    db.set_entry_tags(2101, [tag])
    for term in ("暑期", "暑期预算"):
        items, total = db.query_entries(q=term, category="document", mount_id=mid, limit=3)
        assert total == 2101 and [r["id"] for r in items] == [2101, 2100, 2099]
