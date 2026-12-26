"""Bounded, read-only text and delimiter-separated table previews."""

from __future__ import annotations

import codecs
import csv
import io
from pathlib import Path

LIMIT = 64 * 1024
MAX_ROWS = 300
MAX_COLUMNS = 40
MAX_CELLS = 6000


def decode_prefix(raw: bytes, truncated: bool) -> tuple[str, str]:
    """A cutoff through the last character must not change detection for the entire file."""

    def decode(encoding, errors="strict"):
        return codecs.getincrementaldecoder(encoding)(errors=errors).decode(
            raw, final=not truncated
        )

    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return decode("utf-32", "replace"), "UTF-32"
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return decode("utf-16", "replace"), "UTF-16"
    if b"\x00" in raw:
        return "", "binary"
    if raw.startswith(codecs.BOM_UTF8):
        return decode("utf-8-sig", "replace"), "UTF-8 BOM"
    for encoding in ("utf-8", "gb18030"):
        try:
            return decode(encoding), encoding.upper()
        except UnicodeDecodeError:
            continue
    return decode("utf-8", "replace"), "编码未识别"


def _table(text, ext, truncated):
    delimiter = "\t" if ext == ".tsv" else ","
    first = text.split("\n", 1)[0]
    if ext == ".csv" and "," not in first:
        if "\t" in first:
            delimiter = "\t"
        elif ";" in first:
            delimiter = ";"
    stream = io.StringIO(text, newline="")
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    rows, cells = [], 0
    clipped = truncated
    try:
        for row in reader:
            if not row:
                continue
            if (
                truncated
                and stream.tell() == len(text)
                and not text.endswith(("\n", "\r"))
            ):
                break  # Do not present an incomplete record as a valid data row.
            if len(rows) >= MAX_ROWS or cells + min(len(row), MAX_COLUMNS) > MAX_CELLS:
                clipped = True
                break
            if len(row) > MAX_COLUMNS:
                clipped = True
            rows.append(row[:MAX_COLUMNS])
            cells += len(rows[-1])
    except csv.Error:
        if not truncated:
            return None
    if not rows:
        return None
    return {"rows": rows, "clipped": clipped, "delimiter": delimiter}


def preview_text(path: Path) -> dict:
    with path.open("rb") as file:
        data = file.read(LIMIT + 1)
    truncated = len(data) > LIMIT
    text, encoding = decode_prefix(data[:LIMIT], truncated)
    if encoding == "binary":
        return {"kind": "none", "reason": "检测到二进制内容，无法按文本预览"}
    result = {"kind": "text", "content": text, "truncated": truncated}
    if encoding != "UTF-8":
        result["encoding"] = encoding
    ext = path.suffix.lower()
    if ext in (".csv", ".tsv"):
        table = _table(text, ext, truncated)
        if table:
            result["table"] = table
    return result
