"""Read a bounded, text-only excerpt from standard OOXML parts in memory."""

from __future__ import annotations

import posixpath
import re
import zlib
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from .excel_formats import display_number, read_formats


class PreviewLimit(ValueError):
    pass


class TextTree(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("Document types are not supported")


class Excerpt:
    def __init__(self, archive: ZipFile):
        self.archive = archive
        self.bytes_left = 10 * 1024 * 1024
        self.chars_left = 65536
        self.rows_left = 250
        self.truncated = False
        self.pages: list[dict[str, Any]] = []

    def xml(self, name: str) -> ET.Element:
        info = self.archive.getinfo(name)
        if info.compress_type not in (ZIP_DEFLATED, ZIP_STORED) or info.flag_bits & 1:
            raise ValueError("Unsupported archive")
        if info.file_size > min(4 * 1024 * 1024, self.bytes_left):
            raise PreviewLimit
        self.bytes_left -= info.file_size
        return ET.fromstring(self.archive.read(info), parser=ET.XMLParser(target=TextTree()))

    def text(self, value: str, limit: int = 4096) -> str:
        n = min(self.chars_left, limit)
        if len(value) > n:
            self.truncated = True
            value = value[:n] + "…"
        self.chars_left = max(0, self.chars_left - len(value))
        return value

    def parts(self, root: ET.Element, folder: str, name: str, tag: str, pattern: str):
        rels = self.xml(f"{folder}/_rels/{name}.xml.rels")
        paths = {}
        for rel in rels:
            if rel.get("TargetMode", "Internal") != "Internal":
                continue
            target = rel.get("Target", "")
            path = posixpath.normpath(posixpath.join(folder, target)).lstrip("/")
            if re.fullmatch(pattern, path):
                paths[rel.get("Id")] = path
        for item in root.iterfind(tag):
            ref = next((v for k, v in item.attrib.items() if k.endswith("}id")), None)
            if ref in paths and item.get("state", "visible") == "visible":
                yield item.get("name", ""), paths[ref]

    def paragraph(self, blocks: list, element: ET.Element) -> None:
        text = _text(element)
        if not text:
            return
        style = element.find("./{*}pPr/{*}pStyle")
        heading = style is not None and any(
            val.lower().startswith(("heading", "title", "标题")) for val in style.attrib.values()
        )
        blocks.append({"kind": "heading" if heading else "paragraph", "text": self.text(text)})

    def word(self) -> None:
        body = self.xml("word/document.xml").find("{*}body")
        if body is None:
            raise ValueError("No document body")
        blocks: list = []
        for node in body:
            if not self.chars_left or len(blocks) >= 240:
                self.truncated = True
                break
            if node.tag.endswith("}p"):
                self.paragraph(blocks, node)
            elif node.tag.endswith("}tbl"):
                rows = []
                for row in node.iterfind("{*}tr"):
                    if not self.chars_left or not self.rows_left:
                        self.truncated = True
                        break
                    cells = row.findall("{*}tc")
                    self.truncated |= len(cells) > 16
                    rows.append([self.text(_text(cell), 1024) for cell in cells[:16]])
                    self.rows_left -= 1
                if any(any(row) for row in rows):
                    blocks.append({"kind": "table", "rows": rows})
        self.pages.append({"title": "正文", "blocks": blocks})

    def slides(self) -> None:
        root = self.xml("ppt/presentation.xml")
        parts = self.parts(root, "ppt", "presentation", "./{*}sldIdLst/{*}sldId", r"ppt/slides/slide\d+\.xml")
        for _, path in parts:
            if len(self.pages) >= 30 or not self.chars_left:
                self.truncated = True
                break
            slide = self.xml(path)
            if slide.get("show") in ("0", "false"):
                continue
            blocks: list = []
            for para in slide.iterfind(".//{*}p"):
                if len(blocks) >= 60 or not self.chars_left:
                    self.truncated = True
                    break
                self.paragraph(blocks, para)
            if blocks:
                blocks[0]["kind"] = "heading"
            self.pages.append({"title": f"幻灯片 {len(self.pages) + 1}", "blocks": blocks})

    def sheets(self) -> None:
        strings: list[str] = []
        if "xl/sharedStrings.xml" in self.archive.namelist():
            strings = [_text(item) for item in self.xml("xl/sharedStrings.xml").iterfind("{*}si")]
        book = self.xml("xl/workbook.xml")
        props = book.find("{*}workbookPr")
        epoch_1904 = props is not None and props.get("date1904") in ("true", "1")
        formats: list[str] = []
        if "xl/styles.xml" in self.archive.namelist():
            try:
                formats = read_formats(self.xml("xl/styles.xml"))
            except (ValueError, ET.ParseError, LookupError, BadZipFile, zlib.error):
                # Optional styles should not prevent the raw cells from being read.
                pass
        parts = self.parts(book, "xl", "workbook", "./{*}sheets/{*}sheet", r"xl/worksheets/sheet\d+\.xml")
        for title, path in parts:
            if len(self.pages) >= 10 or not self.chars_left or not self.rows_left:
                self.truncated = True
                break
            sheet = self.xml(path)
            hidden = set()
            for col in sheet.iterfind("./{*}cols/{*}col"):
                if col.get("hidden") in ("1", "true"):
                    start = max(0, int(col.get("min", "1")) - 1)
                    hidden.update(range(start, min(16, int(col.get("max", "16")))))
            rows = []
            display: dict[str, str] = {}
            for index, row in enumerate(sheet.iterfind("./{*}sheetData/{*}row"), 1):
                if row.get("hidden") in ("1", "true"):
                    continue
                if len(rows) >= 60 or not self.chars_left or not self.rows_left:
                    self.truncated = True
                    break
                cells: list[str] = []
                next_column = 0
                for cell in row.iterfind("{*}c"):
                    ref = re.fullmatch(r"([A-Z]{1,3})\d+", cell.get("r", ""))
                    column = next_column
                    if ref:
                        column = 0
                        for letter in ref[1]:
                            column = column * 26 + ord(letter) - 64
                        column -= 1
                    next_column = column + 1
                    if column in hidden:
                        continue
                    if column >= 16:
                        self.truncated = True
                        continue
                    while len(cells) <= column:
                        cells.append("")
                    raw = self.text(_cell(cell, strings), 1024)
                    cells[column] = raw
                    if cell.get("t", "n") == "n" and formats:
                        rendered = display_number(raw, cell.get("s", "0"), formats, epoch_1904)
                        if rendered != raw:
                            # Column zero in the preview is the worksheet row number.
                            display[f"{len(rows)}:{column + 1}"] = rendered
                if any(cells):
                    rows.append([row.get("r", str(index))[:10], *cells])
                    self.rows_left -= 1
            block: dict[str, Any] = {"kind": "sheet", "rows": rows}
            if display:
                block["display"] = display
            self.pages.append({"title": self.text(title, 64), "blocks": [block] if rows else []})


def _text(element: ET.Element) -> str:
    return "".join(
        (node.text or "") if node.tag.endswith("}t") else
        "\t" if node.tag.endswith("}tab") else
        "\n" if node.tag.endswith("}br") else ""
        for node in element.iter()
    ).strip()


def _cell(cell: ET.Element, strings: list[str]) -> str:
    kind = cell.get("t")
    value = cell.findtext("{*}v", "")
    if kind == "inlineStr":
        return _text(cell)
    if not value and cell.find("{*}f") is not None:
        return "（未缓存）"
    if kind == "s":
        i = int(value)
        return strings[i] if 0 <= i < len(strings) else ""
    if kind == "b":
        return "TRUE" if value == "1" else "FALSE"
    return value


def office_preview(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > 64 * 1024 * 1024:
            raise PreviewLimit
        with ZipFile(path) as archive:
            if len(archive.infolist()) > 5000:
                raise PreviewLimit
            view = Excerpt(archive)
            try:
                {".docx": view.word, ".pptx": view.slides, ".xlsx": view.sheets}[path.suffix.lower()]()
            except PreviewLimit:
                if not view.pages:
                    raise
                view.truncated = True
            if not any(page["blocks"] for page in view.pages):
                return {"kind": "none", "reason": "未找到可显示的正文，请用默认程序打开"}
            return {"kind": "office", "pages": view.pages, "truncated": view.truncated}
    except PreviewLimit:
        return {"kind": "none", "reason": "文档内容超出快速预览上限，请用默认程序打开"}
    except (OSError, BadZipFile, EOFError, RuntimeError, KeyError, ValueError, ET.ParseError, LookupError, zlib.error):
        return {"kind": "none", "reason": "文档已加密、损坏或格式不兼容，请用默认程序打开"}
