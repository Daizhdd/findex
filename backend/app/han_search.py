"""Exact two-character Chinese search, complementary to the trigram index."""
import re
import sqlite3

PAIR = re.compile(r"[\u4e00-\u9fff]{2}")
_PAIRS = re.compile(r"(?=([\u4e00-\u9fff]{2}))")


def _terms(name, relative, note):
    # Delimit fields; never form a pair across a filename/remark boundary.
    return " ".join(dict.fromkeys(_PAIRS.findall(f"{name}\n{relative}\n{note}")))


def initialize(conn: sqlite3.Connection):
    existing = conn.execute("SELECT 1 FROM sqlite_master WHERE name='entries_han'").fetchone()
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS entries_han USING fts5(terms,detail=none,columnsize=0)")
    conn.execute("CREATE TABLE IF NOT EXISTS han_pending(entry_id INTEGER PRIMARY KEY)")
    # The triggers deliberately require no Python functions. Other SQLite writers
    # can update the database; pending rows remain searchable via literal matching.
    for suffix, event, ref in (
        ("ai", "INSERT", "new"), ("au", "UPDATE OF name,rel_path,note", "new"), ("ad", "DELETE", "old")
    ):
        conn.execute(f"""CREATE TRIGGER IF NOT EXISTS han_{suffix} AFTER {event} ON entries BEGIN
            INSERT INTO han_pending VALUES({ref}.id) ON CONFLICT(entry_id) DO NOTHING;
        END""")
    if not existing:
        conn.execute("INSERT OR IGNORE INTO han_pending SELECT id FROM entries")
    flush(conn)


def flush(conn: sqlite3.Connection):
    if not conn.execute("SELECT 1 FROM han_pending LIMIT 1").fetchone():
        return
    conn.create_function("findex_pairs", 3, _terms, deterministic=True)
    conn.execute("DELETE FROM entries_han WHERE rowid IN (SELECT entry_id FROM han_pending)")
    conn.execute("""INSERT INTO entries_han(rowid,terms)
        SELECT id,findex_pairs(name,rel_path,note) FROM entries
        WHERE id IN (SELECT entry_id FROM han_pending)""")
    conn.execute("DELETE FROM han_pending")


MATCH = """
    SELECT rowid FROM entries_han WHERE entries_han MATCH ?
    AND rowid NOT IN (SELECT entry_id FROM han_pending)
    UNION ALL SELECT id FROM entries WHERE id IN (SELECT entry_id FROM han_pending)
    AND (instr(name,?) OR instr(rel_path,?) OR instr(note,?))
"""
