"""Explicit, local-only indexing of document excerpts, one mount at a time."""
from __future__ import annotations

import threading
from pathlib import Path

from fastapi import HTTPException

from .actions import ensure_entry_safe_path
from .agent_service import _decode_text_safe, read_entry_preview_text
from .ai.extractor import SENSITIVE
from .scanner import _file_key, is_index_artifact

EXTENSIONS = (".txt", ".md", ".markdown", ".csv", ".tsv", ".docx", ".pptx", ".xlsx", ".pdf")
MAX_BYTES = 64 * 1024**2
MAX_CHARS = 20000
SUPPORTED = "e.is_project=0 AND e.ext IN (" + ",".join("?" for _ in EXTENSIONS) + ")"


def read_document(db, eid: int):
    entry, path = ensure_entry_safe_path(db, eid)
    if Path(entry["path"]) != path or Path(entry["mount_path"]).resolve() != Path(entry["mount_path"]):
        return "", "changed"
    if (entry["is_project"] or entry["ext"] not in EXTENSIONS or is_index_artifact(path, db.db_path)
            or any(SENSITIVE.search(part) for part in Path(entry["rel_path"]).parts)):
        return "", "protected"
    st = path.stat()
    if (not path.is_file() or st.st_size != entry["size"] or st.st_mtime != entry["mtime"]
            or entry["file_key"] and entry["file_key"] != _file_key(st)):
        return "", "changed"
    if entry["ext"] == ".pdf":
        if st.st_size > 24 * 1024**2:
            return "", "oversize"
        try:
            from pypdf import PdfReader
        except ImportError:
            return "", "no_pdf"
        with path.open("rb") as stream:
            pdf = PdfReader(stream)
            if pdf.is_encrypted:
                return "", "protected"
            text = "\n".join((page.extract_text() or "")[:MAX_CHARS] for page in pdf.pages[:5])
    elif entry["ext"] in (".docx", ".pptx", ".xlsx"):
        text = read_entry_preview_text(db, eid, MAX_CHARS).get("content", "")
    else:
        with path.open("rb") as stream:
            data = stream.read(MAX_CHARS * 4)
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = data.decode("utf-16", errors="replace")
        else:
            text, binary = _decode_text_safe(data)
            if binary:
                return "", "binary"
    after = path.stat()
    if (after.st_size, after.st_mtime_ns, after.st_ino) != (st.st_size, st.st_mtime_ns, st.st_ino):
        return "", "changed"
    text = text.replace("\x00", "").strip()[:MAX_CHARS]
    if "PRIVATE KEY-----" in text:
        return "", "protected"
    return (text, "ok") if text else ("", "empty")


class DocumentJobs:
    def __init__(self, db, hub):
        self.db, self.hub = db, hub
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.worker = None
        self.job = None

    def status(self):
        with self.lock:
            job = self.job.copy() if self.job else None
        with self.db.read_snapshot() as conn:
            rows = conn.execute(f"""
                SELECT m.id,m.name,m.enabled,COUNT(e.id) AS eligible,COUNT(d.entry_id) AS processed,
                    COALESCE(SUM(d.status='ok'),0) AS indexed,COALESCE(SUM(d.bytes),0) AS bytes
                FROM mounts m LEFT JOIN active_entries e ON m.id=e.mount_id AND {SUPPORTED}
                LEFT JOIN document_text d ON d.entry_id=e.id GROUP BY m.id ORDER BY m.id
            """, EXTENSIONS)
            mounts = [dict(r) for r in rows]
            for mount in mounts:
                mount["skipped_reasons"] = dict(conn.execute(
                    "SELECT status,COUNT(*) FROM document_text WHERE mount_id=? AND status<>'ok' GROUP BY status",
                    (mount["id"],)))
            return {"mounts": mounts, "job": job, "max_bytes": MAX_BYTES}

    def start(self, mid: int, retry: bool = False):
        with self.lock:
            if self.worker and self.worker.is_alive():
                raise HTTPException(409, "已有正文索引任务正在进行")
            mount = self.db.get_mount(mid)
            if not mount or not mount["enabled"]:
                raise HTTPException(409, "请先启用对应目录")
            if retry:
                with self.db.connect() as conn:
                    conn.execute("DELETE FROM document_text WHERE mount_id=? AND status<>'ok'", (mid,))
            self.stop.clear()
            self.job = {"mount_id": mid, "status": "running", "processed": 0, "total": 0, "message": "正在准备"}
            self.worker = threading.Thread(target=self._run, args=(mid,), name="findex-documents", daemon=True)
            self.worker.start()
            return self.job.copy()

    def cancel(self):
        with self.lock:
            self.stop.set()
        return {"ok": True}

    def shutdown(self):
        self.cancel()
        if self.worker:
            self.worker.join(timeout=2)

    def clear(self, mid: int):
        with self.lock:
            if self.job and self.job["mount_id"] == mid:
                if self.job["status"] == "running":
                    raise HTTPException(409, "请先停止该目录的索引任务")
                self.job = None
            with self.db.connect() as conn:
                conn.execute("DELETE FROM document_text WHERE mount_id=?", (mid,))
        self._publish()
        return {"ok": True}

    def _publish(self):
        self.hub.publish(event_type="document_index", message="正文索引已更新",
                         pending_proposals=self.db.count_pending_proposals(), refresh_overview=False)

    def _run(self, mid):
        status, message = "completed", "处理完成"
        try:
            with self.db.read_snapshot() as conn:
                used = conn.execute("SELECT COALESCE(SUM(bytes),0) FROM document_text WHERE mount_id=?", (mid,)).fetchone()[0]
                ids = [r[0] for r in conn.execute(f"""
                    SELECT e.id FROM active_entries e LEFT JOIN document_text d ON e.id=d.entry_id
                    WHERE e.mount_id=? AND {SUPPORTED} AND d.entry_id IS NULL ORDER BY e.mtime DESC, e.id DESC
                """, (mid, *EXTENSIONS))]
            with self.lock:
                self.job.update(total=len(ids), message="正在读取文档")
            for i, eid in enumerate(ids):
                if self.stop.is_set():
                    status, message = "cancelled", "已停止，已完成的结果可继续搜索"
                    break
                with self.db.scan_lock(mid):
                    mount = self.db.get_mount(mid)
                    if not mount or not mount["enabled"]:
                        status, message = "cancelled", "目录已移除或停用"
                        break
                    try:
                        body, reason = read_document(self.db, eid)
                    except Exception:
                        body, reason = "", "unreadable"
                    size = len(body.encode("utf8"))
                    if used + size > MAX_BYTES:
                        status, message = "limited", "已达本目录 64 MiB 摘录上限，保留已完成的结果"
                        break
                    with self.db.connect() as conn:
                        inserted = conn.execute("""
                            INSERT OR IGNORE INTO document_text(entry_id,mount_id,body,bytes,status)
                            SELECT id,mount_id,?,?,? FROM active_entries WHERE id=? AND mount_id=?
                        """, (body, size, reason, eid, mid))
                        if inserted.rowcount:
                            used += size
                with self.lock:
                    self.job.update(processed=i + 1)
        except Exception:
            status, message = "failed", "写入索引失败，请检查磁盘空间和权限后重试"
        finally:
            with self.lock:
                self.job.update(status=status, message=message)
            self._publish()
