from __future__ import annotations

import hashlib
import json
import re

from ..actions import ensure_entry_safe_path
from ..agent_service import read_entry_preview_text
from ..text_preview import decode_prefix
from ..config import TEXT_PREVIEW_EXTS
from ..scanner import _file_key, is_index_artifact
from .providers import Profile, VERSION

SENSITIVE = re.compile(
    r"(^\.env(?:\.|$)|\.(?:pem|key|pfx|p12|kdbx|jks|ovpn)$|^id_(?:rsa|ed25519)|"
    r"password|credential|secret|token|密码|密钥|身份证|私钥|助记词|银行卡)", re.I)
PRIVATE = re.compile(
    r"(?i)(?:[\w.+-]{1,128}@[\w.-]{1,255}\.[a-z]{2,}|(?<!\d)(?:\d{17}[\dx]|1[3-9]\d{9}|\d{15,19})(?!\d)|"
    r"(?:sk-|ghp_|github_pat_)[\w-]{8,}|(?:bearer\s+)[\w.-]+|"
    r"(?:password|passwd|api[_-]?key|secret|token|密码|密钥)['\" ]*[:=]\s*['\"]?[^\s,;'\"]+|"
    r"(?:[a-z]:[\\/]|/home/|/Users/)[^\r\n\t\"<>]+)"
)


def read_text(path):
    with path.open("rb") as f:
        raw = f.read(12288)
        tail = b""
        if len(raw) == 12288:
            end = f.seek(0, 2)
            if end <= 16384:
                f.seek(12288)
                raw += f.read(4096)
            else:
                f.seek(end - 4096)
                tail = f.read(4096)
    text, encoding = decode_prefix(raw, bool(tail))
    if encoding == "binary":
        return ""
    if tail:
        if encoding in ("UTF-16", "UTF-32"):
            bom = raw[:2 if encoding == "UTF-16" else 4]
            tail_text = (bom + tail).decode(encoding, errors="replace")
        elif b"\0" in tail:
            return ""
        else:
            tail_text = tail.decode("gb18030" if encoding == "GB18030" else "utf-8", errors="replace")
        text += "\n…\n" + tail_text
    if path.suffix.lower() in (".html", ".htm"):
        text = re.sub(r"<(script|style)\b[^>]*>.*?(?:</\1>|$)", "", text, flags=re.I | re.S)
        text = re.sub(r"<[^>]+>", " ", text)
    return text.strip()


def extract(db, entry_id: int, profile: Profile):
    item, path = ensure_entry_safe_path(db, entry_id)
    mount = db.get_mount(item["mount_id"])
    policy = profile.policies.get(item["mount_id"], "off")
    if not mount or not mount["enabled"] or policy == "off" or is_index_artifact(path, db.db_path):
        raise ValueError("目录未授权，请在「模型与隐私」中设置")
    if policy == "local_only" and not (profile.local and profile.provider == "ollama"):
        raise ValueError("目录仅允许本机 Ollama，请检查隐私设置")
    if SENSITIVE.search(item["name"]):
        raise ValueError("敏感文件已跳过")
    stat = path.stat()
    if not item["is_project"] and (stat.st_size != item["size"] or stat.st_mtime != item["mtime"]
                                    or (item["file_key"] and item["file_key"] != _file_key(stat))):
        raise ValueError("文件已变化，请重新扫描")
    kind, content = "metadata", ""
    if policy != "metadata_only":
        ext = item["ext"]
        if not item["is_project"] and (ext in TEXT_PREVIEW_EXTS or not ext):
            content = read_text(path)
            if content:
                kind = "text"
        elif ext == ".pdf" and stat.st_size <= 24 * 1024**2:
            try:
                from pypdf import PdfReader
                with path.open("rb") as stream:
                    reader = PdfReader(stream)
                    content = "\n".join((p.extract_text() or "")[:3000] for p in reader.pages[:5]).strip()
                if content:
                    kind = "pdf"
            except Exception:
                pass  # Encrypted, scanned, unsupported, or optional reader unavailable.
        else:
            data = read_entry_preview_text(db, entry_id, 10000)
            fields = {"office": ["content"], "zip": ["members"], "image": ["width", "height", "format"],
                      "project": ["top_level_items", "manifests"]}
            if data["kind"] in fields and not data.get("error") and not data.get("reason"):
                kind = data["kind"]
                content = json.dumps({k: data[k] for k in fields[kind]}, ensure_ascii=False)
    if kind == "metadata":
        content = json.dumps({"name": item["name"], "category": item["category"], "size": item["size"]},
                             ensure_ascii=False)
    if "-----BEGIN " in content and "PRIVATE KEY-----" in content:
        raise ValueError("可能含有私钥，已跳过")
    clean = PRIVATE.sub("[已隐藏]", content).replace("<", "＜").replace(">", "＞")
    document = f"{kind}\n{clean[:10000]}"
    digest = hashlib.sha256(json.dumps(
        [VERSION, profile.provider, profile.endpoint, profile.model, document], ensure_ascii=False
    ).encode()).hexdigest()
    return {"entry_id": entry_id, "name": item["name"], "kind": kind,
            "identity": json.dumps(db._entry_identity(item)), "fingerprint": digest,
            "tokens": 1100 + len(document.encode()), "document": document}
