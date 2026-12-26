from pathlib import Path

import pytest

from app.text_preview import LIMIT, preview_text


@pytest.mark.parametrize("enc", ["utf-8-sig", "utf-16", "utf-32", "gb18030"])
def test_preview_chinese_text(tmp_path: Path, enc: str):
    path = tmp_path / "文字.txt"
    text = "正文收据\n跨部门工作安排"
    path.write_bytes(text.encode(enc))
    result = preview_text(path)
    assert result["content"] == text and result["encoding"]
    assert not result["truncated"]


def test_cutoff_inside_gbk_multibyte_character(tmp_path):
    path = tmp_path / "旧数据.txt"
    text = "人事管理".encode("gb18030")
    data = text + b"a" * (LIMIT - len(text) - 1)
    path.write_bytes(data + "清单".encode("gb18030"))
    result = preview_text(path)
    assert result["content"] == data.decode("gb18030")
    assert result["truncated"] and result["encoding"] == "GB18030"


def test_delimited_preview_keeps_quotes_newlines_and_literals(tmp_path):
    path = tmp_path / "库存表.csv"
    path.write_bytes(
        '名称,说明,编号\r\n"甲,乙","首行\r\n下行","001"\r\n=1+2,"""报价""",'.encode(
            "utf-8-sig"
        )
    )
    table = preview_text(path)["table"]
    assert table["rows"][1] == ["甲,乙", "首行\r\n下行", "001"]
    assert table["rows"][2] == ["=1+2", '"报价"', ""]
    assert not table["clipped"]


def test_table_limits_and_fallback(tmp_path):
    path = tmp_path / "表格.tsv"
    path.write_text("\t".join(str(i) for i in range(45)) + "\n" + "A\tB\n" * 310)
    table = preview_text(path)["table"]
    assert (
        table["clipped"] and len(table["rows"]) == 300 and len(table["rows"][0]) == 40
    )
    path.write_bytes(b"abc\0xyz")
    assert preview_text(path)["kind"] == "none"
    path.write_bytes(b'field\t"unclosed')
    assert "table" not in preview_text(path)
    path.write_bytes(b"first\tline\n" + b"z" * LIMIT)
    assert preview_text(path)["table"]["rows"] == [["first", "line"]]


def test_mcp_and_opt_in_ai_decode_match_local_text(tmp_path):
    from app.db import Database
    from app.agent_service import read_entry_preview_text
    from app.ai.extractor import read_text
    from app.scanner import scan_mount
    root = tmp_path / "fixture"
    root.mkdir()
    path = root / "meeting.txt"
    text = "会议记录" + "常规事项" * 3000 + "下周复核"
    path.write_bytes(text.encode("utf-16"))
    db = Database(tmp_path / "isolated.db")
    scan_mount(db, db.create_mount(str(root))["id"])
    eid = db.query_entries()[0][0]["id"]
    assert read_entry_preview_text(db, eid)["content"].startswith("会议记录")
    sample = read_text(path)
    assert sample.startswith("会议记录") and sample.endswith("下周复核")
    assert "�" not in sample
