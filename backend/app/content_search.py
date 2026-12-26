"""Local, opt-in document search. Content is separate from filename and AI metadata."""
from __future__ import annotations

import re
import sqlite3


SCHEMA = """
CREATE TABLE IF NOT EXISTS saved_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
    params TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS document_text (
    entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
    mount_id INTEGER NOT NULL REFERENCES mounts(id) ON DELETE CASCADE,
    body TEXT NOT NULL, bytes INTEGER NOT NULL, status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS doc_mount ON document_text(mount_id, status);
CREATE TRIGGER IF NOT EXISTS invalidate_document AFTER UPDATE OF file_key,size,mtime,quick_hash,path,missing_since ON entries
WHEN OLD.file_key<>NEW.file_key OR OLD.size<>NEW.size OR OLD.mtime<>NEW.mtime
    OR OLD.quick_hash<>NEW.quick_hash OR OLD.path<>NEW.path OR NEW.missing_since IS NOT NULL
BEGIN
    DELETE FROM document_text WHERE entry_id=NEW.id;
END;
"""

FTS = """
CREATE VIRTUAL TABLE IF NOT EXISTS document_fts USING fts5(
    body, content='document_text', content_rowid='entry_id', tokenize='trigram'
);
CREATE TRIGGER IF NOT EXISTS doc_insert AFTER INSERT ON document_text BEGIN
    INSERT INTO document_fts(rowid,body) VALUES(NEW.entry_id,NEW.body);
END;
CREATE TRIGGER IF NOT EXISTS doc_delete AFTER DELETE ON document_text BEGIN
    INSERT INTO document_fts(document_fts,rowid,body) VALUES('delete',OLD.entry_id,OLD.body);
END;
"""


def initialize(conn: sqlite3.Connection, fts: bool):
    conn.executescript(SCHEMA)
    if fts:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='document_fts'").fetchone()
        conn.executescript(FTS)
        if not exists:
            conn.execute("INSERT INTO document_fts(document_fts) VALUES('rebuild')")


_SCOPE = re.compile(r"^(正文|摘要|标签|备注|文件名)[:：]\s*(.*)$", re.S)


def parse(term):
    match = _SCOPE.fullmatch(term)
    if not match:
        return None, []
    phrase = match[2].strip()
    if not phrase or len(phrase) > 512 or "\x00" in phrase:
        raise ValueError("请输入 1 至 512 个字符的检索内容")
    words = [phrase[1:-1].strip()] if len(phrase) >= 2 and phrase[0] == phrase[-1] == '"' else phrase.split()
    if len(words) > 16 or not all(words):
        raise ValueError("请使用 1 至 16 个关键词，可用英文双引号搜索短语")
    return match[1], list(dict.fromkeys(words))


def predicate(scope, words, fts):
    table, field, key = {
        "正文": ("document_text", "body", "entry_id"), "摘要": ("ai_current", "summary", "entry_id"),
        "备注": ("active_entries", "note", "id"), "文件名": ("active_entries", "name", "id"),
        "标签": ("entry_tags JOIN tags ON tags.id=entry_tags.tag_id", "name", "entry_id"),
    }[scope]
    clauses, values = [], []
    for word in words:
        if fts and scope == "正文" and len(word) >= 3:
            clauses.append("e.id IN (SELECT rowid FROM document_fts WHERE document_fts MATCH ?)")
            values.append('"' + word.replace('"', '""') + '"')
        else:
            clauses.append(f"e.id IN (SELECT {key} FROM {table} WHERE instr(lower({field}), lower(?)) > 0)")
            values.append(word)
    return " AND ".join(clauses), values


def attach_hits(conn, items, scope, words):
    if scope not in {"正文", "摘要", "备注"} or not items:
        return
    pattern = re.compile("|".join(map(re.escape, sorted(words, key=len, reverse=True))), re.I)
    for start in range(0, len(items), 100):
        chunk = items[start:start + 100]
        docs = {}
        if scope == "正文":
            ids = [e["id"] for e in chunk]
            docs = dict(conn.execute("SELECT entry_id,body FROM document_text WHERE entry_id IN "
                                     f"({','.join('?' for _ in ids)})", ids))
        for item in chunk:
            body = docs.get(item["id"], "") if scope == "正文" else item["ai_summary" if scope == "摘要" else "note"]
            hit = pattern.search(body)
            if not hit:
                continue
            left, right = max(0, hit.start() - 18), hit.end() + 90
            item["search_hit"] = {
                "scope": scope, "before": ("…" if left else "") + body[left:hit.start()],
                "match": hit.group(), "after": body[hit.end():right] + ("…" if right < len(body) else ""),
            }
