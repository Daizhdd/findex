from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.office_preview import office_preview


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"


def package(path: Path, parts: dict[str, str]) -> Path:
    """Write only the OOXML parts needed by the reader, with no external dependencies."""
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for name, xml in parts.items():
            archive.writestr(name, xml)
    return path


def word(root: Path, body: str) -> Path:
    return package(root / "正文.DOCX", {
        "word/document.xml": f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>',
    })


def slides(root: Path, pages: dict[int, str]) -> Path:
    # Presentation order is independent of both filename order and archive order.
    ids = "".join(f'<p:sldId id="{256 + i}" r:id="r{i}"/>' for i in pages)
    links = "".join(
        f'<Relationship Id="r{i}" Type="{R}/slide" Target="slides/slide{i}.xml"/>'
        for i in sorted(pages)
    )
    parts = {
        "ppt/presentation.xml": (
            f'<p:presentation xmlns:p="{P}" xmlns:r="{R}">'
            f'<p:sldIdLst>{ids}</p:sldIdLst></p:presentation>'
        ),
        "ppt/_rels/presentation.xml.rels": f'<Relationships xmlns="{RELS}">{links}</Relationships>',
    }
    for i in sorted(pages):
        parts[f"ppt/slides/slide{i}.xml"] = pages[i]
    return package(root / "演示.pptx", parts)


def slide(text: str, show: int = 1) -> str:
    return (
        f'<p:sld xmlns:p="{P}" xmlns:a="{A}" show="{show}"><p:cSld><p:spTree>'
        f'<p:sp><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'
    )


def book(root: Path, rows: str, cols: str = "", *, styles: str = "", date1904: bool = False) -> Path:
    parts = {
        "xl/workbook.xml": (
            f'<workbook xmlns="{S}" xmlns:r="{R}"><workbookPr date1904="{int(date1904)}"/><sheets>'
            '<sheet name="隐藏" sheetId="1" state="hidden" r:id="r1"/>'
            '<sheet name="很隐藏" sheetId="3" state="veryHidden" r:id="r3"/>'
            '<sheet name="费用" sheetId="2" r:id="r2"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{RELS}">'
            f'<Relationship Id="r1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="r2" Type="{R}/worksheet" Target="/xl/worksheets/sheet2.xml"/>'
            f'<Relationship Id="r3" Type="{R}/worksheet" Target="worksheets/sheet3.xml"/>'
            '</Relationships>'
        ),
        "xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><r><t>项</t></r><r><t>目</t></r></si></sst>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData/></worksheet>',
        "xl/worksheets/sheet2.xml": f'<worksheet xmlns="{S}">{cols}<sheetData>{rows}</sheetData></worksheet>',
        "xl/worksheets/sheet3.xml": f'<worksheet xmlns="{S}"><sheetData/></worksheet>',
    }
    if styles:
        parts["xl/styles.xml"] = styles
    return package(root / "清单.xlsx", parts)


STYLES = f"""<styleSheet xmlns="{S}">
  <numFmts>
    <numFmt numFmtId="164" formatCode='yyyy"年"m"月"d"日"'/>
    <numFmt numFmtId="165" formatCode="0.0%"/>
    <numFmt numFmtId="166" formatCode="000000"/>
    <numFmt numFmtId="167" formatCode='0"m"'/>
    <numFmt numFmtId="168" formatCode="0.00;[Red](0.00)"/>
  </numFmts>
  <cellXfs>
    <xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="22"/><xf numFmtId="21"/>
    <xf numFmtId="9"/><xf numFmtId="10"/><xf numFmtId="4"/><xf numFmtId="46"/>
    <xf numFmtId="164"/><xf numFmtId="165"/><xf numFmtId="166"/><xf numFmtId="167"/>
    <xf numFmtId="168"/><xf numFmtId="14" applyNumberFormat="0"/>
  </cellXfs>
</styleSheet>"""


@pytest.mark.parametrize("date1904,serial", [(False, "46375"), (True, "44913")])
def test_sheet_display_formats_preserve_raw_values(tmp_path, date1904, serial):
    path = book(tmp_path, (
        '<row r="1" hidden="1"><c s="1"><v>222</v></c></row>'
        f'<row r="3"><c r="A3" s="1"><v>{serial}</v></c><c r="B3" s="6"><v>1234.565</v></c>'
        '<c r="C3" s="5"><f>1/8</f><v>0.125</v></c><c r="D3" s="3"><v>0.5</v></c>'
        f'<c r="E3" s="2"><v>{serial}.75</v></c></row>'
        f'<row r="7"><c s="8"><v>{serial}</v></c><c s="9"><v>-0.1055</v></c>'
        '<c s="10"><v>37</v></c><c s="7"><v>1.5</v></c><c s="4"><v>0.5</v></c></row>'
    ), styles=STYLES, date1904=date1904)
    block = office_preview(path)["pages"][0]["blocks"][0]
    assert block["rows"][0] == ["3", serial, "1234.565", "0.125", "0.5", serial + ".75"]
    assert block["display"] == {
        "0:1": "2026-12-19", "0:2": "1,234.57", "0:3": "12.50%", "0:4": "12:00:00",
        "0:5": "2026-12-19 18:00:00", "1:1": "2026-12-19", "1:2": "-10.6%",
        "1:3": "000037", "1:4": "36:00:00", "1:5": "50%",
    }


def test_sheet_does_not_guess_formats_or_leak_hidden_columns(tmp_path):
    path = book(tmp_path, (
        '<row><c s="1" t="str"><v>46375</v></c><c s="4"><v>0.125</v></c>'
        '<c s="11"><v>3</v></c><c s="12"><v>-1</v></c><c s="13"><v>1</v></c>'
        '<c s="99"><v>9</v></c><c s="4"><f>1/2</f></c><c s="1"><v>1e200000</v></c></row>'
    ), '<cols><col min="2" max="2" hidden="1"/></cols>', styles=STYLES)
    block = office_preview(path)["pages"][0]["blocks"][0]
    assert block == {"kind": "sheet", "rows": [
        ["1", "46375", "", "3", "-1", "1", "9", "（未缓存）", "1e200000"],
    ]}


def test_excel_calendar_boundary_and_invalid_optional_styles(tmp_path):
    rows = '<row>' + ''.join(f'<c s="1"><v>{n}</v></c>' for n in (1, 59, 60, 61, 2999999)) + '</row>'
    result = office_preview(book(tmp_path, rows, styles=STYLES))
    assert result["pages"][0]["blocks"][0]["display"] == {
        "0:1": "1900-01-01", "0:2": "1900-02-28", "0:4": "1900-03-01",
    }
    result = office_preview(book(tmp_path, rows, styles="<invalid"))
    assert result["pages"][0]["blocks"][0]["rows"] == [["1", "1", "59", "60", "61", "2999999"]]


def test_word_paragraph_heading_table_and_breaks(tmp_path):
    path = word(tmp_path, (
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>说明</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>甲</w:t><w:tab/><w:t>乙</w:t></w:r><w:r><w:br/><w:t>丙</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>金额</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p/></w:tc></w:tr></w:tbl>'
    ))
    assert office_preview(path) == {
        "kind": "office", "truncated": False, "pages": [{"title": "正文", "blocks": [
            {"kind": "heading", "text": "说明"},
            {"kind": "paragraph", "text": "甲\t乙\n丙"},
            {"kind": "table", "rows": [["金额", ""]]},
        ]}],
    }


def test_sheet_sparse_cells_rich_text_hidden_rows_and_cached_values(tmp_path):
    path = book(tmp_path, (
        '<row r="1" hidden="true"><c r="A1"><v>999</v></c></row>'
        '<row r="2" hidden="1"><c r="A2"><v>888</v></c></row>'
        '<row r="4"><c r="B4" t="s"><v>0</v></c>'
        '<c r="D4" t="inlineStr"><is><r><t>差</t></r><r><t>旅</t></r></is></c></row>'
        '<row r="9"><c r="A9"><f>SUM(3,4)</f><v>7</v></c><c r="B9"><f>2+2</f></c>'
        '<c r="C9" t="b"><v>0</v></c><c r="D9" t="b"><v>1</v></c></row>'
    ))
    assert office_preview(path) == {
        "kind": "office", "truncated": False, "pages": [{"title": "费用", "blocks": [
            {"kind": "sheet", "rows": [["4", "", "项目", "", "差旅"], ["9", "7", "（未缓存）", "FALSE", "TRUE"]]},
        ]}],
    }


@pytest.mark.parametrize("explicit", [True, False])
def test_hidden_sheet_columns_preserve_positions(tmp_path, explicit):
    cells = []
    for i, letter in enumerate("ABCD", 1):
        ref = f' r="{letter}1"' if explicit else ""
        cells.append(f'<c{ref}><v>{i}</v></c>')
    path = book(tmp_path, '<row r="1">' + "".join(cells) + '</row>',
                cols='<cols><col min="2" max="3" hidden="1"/></cols>')
    result = office_preview(path)
    assert result["pages"][0]["blocks"][0]["rows"] == [["1", "1", "", "", "4"]]


def test_slide_order_follows_relationships_and_omits_hidden_pages(tmp_path):
    path = slides(tmp_path, {12: slide("开场"), 2: slide("隐藏页", 0), 5: slide(""), 1: slide("结尾")})
    preview = office_preview(path)
    assert [page["blocks"] for page in preview["pages"]] == [
        [{"kind": "heading", "text": "开场"}], [], [{"kind": "heading", "text": "结尾"}],
    ]
    assert preview["truncated"] is False


def test_word_long_paragraph_and_uncompressed_part_limit(tmp_path):
    text = "字" * 5000
    preview = office_preview(word(tmp_path, f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"))
    assert preview["truncated"] is True
    assert preview["pages"][0]["blocks"][0]["text"] == text[:4096] + "…"
    limited = office_preview(word(tmp_path, "x" * (4 * 1024 * 1024)))
    assert limited["kind"] == "none" and "上限" in limited["reason"]


def test_sheet_truncation_retains_visible_rows_and_bounded_columns(tmp_path):
    rows = "".join(f'<row r="{i}"><c r="A{i}"><v>{i}</v></c></row>' for i in range(1, 62))
    preview = office_preview(book(tmp_path, rows))
    assert preview["truncated"] is True
    assert preview["pages"][0]["blocks"][0]["rows"] == [[str(i), str(i)] for i in range(1, 61)]
    wide = office_preview(book(tmp_path, '<row r="5"><c r="P5"><v>16</v></c><c r="AA5"><v>27</v></c></row>'))
    assert wide["truncated"] is True
    assert wide["pages"][0]["blocks"][0]["rows"] == [["5", *([""] * 15), "16"]]


def test_slide_partial_preview_retains_earlier_pages(tmp_path):
    path = slides(tmp_path, {3: slide("保留"), 4: slide("a" * (4 * 1024 * 1024))})
    preview = office_preview(path)
    assert preview["truncated"] is True and len(preview["pages"]) == 1
    assert preview["pages"][0]["blocks"][0]["text"] == "保留"


def test_encrypted_part_is_not_opened(tmp_path, monkeypatch):
    path = word(tmp_path, "<w:p><w:r><w:t>保密</w:t></w:r></w:p>")
    original = ZipFile.getinfo

    def encrypted_info(archive, name):
        info = original(archive, name)
        info.flag_bits |= 1  # Simulate the encrypted marker without needing a ZIP writer dependency.
        return info

    monkeypatch.setattr(ZipFile, "getinfo", encrypted_info)
    monkeypatch.setattr(ZipFile, "read", lambda *args: pytest.fail("Encrypted part read"))
    result = office_preview(path)
    assert result["kind"] == "none" and "加密" in result["reason"]


@pytest.mark.parametrize("ext", ["docx", "xlsx", "pptx"])
def test_no_displayable_content(tmp_path, ext):
    if ext == "docx":
        path = word(tmp_path, "<w:p/><w:tbl><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>")
    elif ext == "xlsx":
        path = book(tmp_path, '<row hidden="1"><c><v>9</v></c></row>')
    else:
        path = slides(tmp_path, {1: slide(""), 2: slide("隐藏", 0)})
    result = office_preview(path)
    assert result["kind"] == "none" and result["reason"]


def test_preview_api_for_indexed_office_and_broken_documents(tmp_path):
    root = tmp_path / "档案"
    root.mkdir()
    files = [
        word(root, "<w:p><w:r><w:t>说明</w:t></w:r></w:p>"),
        book(root, '<row><c><v>0</v></c></row>'),
        slides(root, {1: slide("封面")}),
    ]
    (root / "损坏.docx").write_bytes(b"invalid ZIP")
    package(root / "损坏.xlsx", {"xl/workbook.xml": "<workbook>"})
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    origin = "http://127.0.0.1:8765"
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        assert client.post("/api/mounts", json={"path": str(root)}).is_success
        entries = {item["name"]: item["id"] for item in client.get("/api/entries").json()["items"]}
        assert entries.keys() == before.keys()
        for name, eid in entries.items():
            response = client.get(f"/api/entries/{eid}/preview")
            assert response.status_code == 200
            result = response.json()
            if name.startswith("损坏"):
                assert result["kind"] == "none" and "损坏" in result["reason"]
            else:
                assert result["kind"] == "office" and result == office_preview(root / name)
        assert client.get("/api/entries/999999/preview").status_code == 404
        assert before == {p.name: p.read_bytes() for p in root.iterdir()}
        removed = files[0]
        removed.unlink()
        assert client.get(f"/api/entries/{entries[removed.name]}/preview").status_code == 404
