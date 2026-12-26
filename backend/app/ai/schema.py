SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_settings (
    id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_policies (
    mount_id INTEGER PRIMARY KEY REFERENCES mounts(id) ON DELETE CASCADE, policy TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, model TEXT NOT NULL,
    status TEXT NOT NULL, message TEXT NOT NULL DEFAULT '', spent INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS ai_one_running ON ai_batches(status) WHERE status='running';
CREATE TABLE IF NOT EXISTS ai_items (
    batch_id INTEGER NOT NULL REFERENCES ai_batches(id) ON DELETE CASCADE,
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    status TEXT NOT NULL, fingerprint TEXT NOT NULL, identity TEXT NOT NULL,
    kind TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '[]',
    error TEXT NOT NULL DEFAULT '', cached INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(batch_id, entry_id)
);
CREATE INDEX IF NOT EXISTS ai_results ON ai_items(entry_id, batch_id DESC) WHERE status='done';
CREATE TABLE IF NOT EXISTS ai_feedback (
    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
    name TEXT NOT NULL, PRIMARY KEY(entry_id,name)
);
CREATE TABLE IF NOT EXISTS ai_cache (
    fingerprint TEXT PRIMARY KEY, result TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_usage (
    day TEXT PRIMARY KEY, spent INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_meter (
    batch_id INTEGER PRIMARY KEY REFERENCES ai_batches(id) ON DELETE CASCADE,
    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS ai_purge_unmounted AFTER DELETE ON ai_items
WHEN NOT EXISTS (SELECT 1 FROM ai_items WHERE fingerprint=OLD.fingerprint)
BEGIN
    DELETE FROM ai_cache WHERE fingerprint=OLD.fingerprint;
END;
CREATE INDEX IF NOT EXISTS ai_item_cache_lookup ON ai_items(fingerprint);
CREATE VIEW IF NOT EXISTS ai_current AS SELECT i.* FROM ai_items i
WHERE i.status='done' AND i.batch_id=(SELECT MAX(j.batch_id) FROM ai_items j
WHERE j.entry_id=i.entry_id AND j.status='done');
CREATE TRIGGER IF NOT EXISTS ai_invalidate AFTER UPDATE OF file_key,size,mtime,quick_hash ON entries
WHEN OLD.file_key<>NEW.file_key OR OLD.size<>NEW.size OR OLD.mtime<>NEW.mtime OR OLD.quick_hash<>NEW.quick_hash
BEGIN
    UPDATE ai_items SET status='stale' WHERE entry_id=NEW.id AND status='done';
END;
"""
