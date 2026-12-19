from __future__ import annotations

import ast
import sys
import time
from pathlib import Path

import pytest

from app import pinyin
from app.pinyin import (
    CHAR_COUNT,
    EXTRA_CHAR_COUNT,
    LEVEL1_CHAR_COUNT,
    MAX_NOTE_CHARS,
    PHRASE_COUNT,
    build_search_pinyin,
    get_coverage_stats,
    normalize_query_tokens,
    to_pinyin_abbr,
    to_pinyin_full,
)


def test_zero_third_party_dependencies() -> None:
    src_path = Path(pinyin.__file__)
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
    assert imported <= sys.stdlib_module_names
    assert imported == {"__future__", "unicodedata"}


def test_coverage_and_table_integrity() -> None:
    stats = get_coverage_stats()
    assert stats["level1_chars"] == LEVEL1_CHAR_COUNT == 3755
    assert stats["extra_chars"] == EXTRA_CHAR_COUNT >= 240
    assert stats["total_chars"] == CHAR_COUNT == LEVEL1_CHAR_COUNT + EXTRA_CHAR_COUNT
    assert stats["total_chars"] >= 4000
    assert stats["phrase_overrides"] == PHRASE_COUNT >= 60

    # Ensure every mapped syllable is lowercase ASCII alpha (a-z).
    for ch, syl in pinyin._PINYIN_MAP.items():
        assert len(ch) == 1
        assert syl and syl.isascii() and syl.islower() and syl.isalpha(), (ch, syl)


@pytest.mark.parametrize(
    ("char", "expected_full", "expected_abbr"),
    [
        ("拾", "shi", "s"),
        ("序", "xu", "x"),
        ("宣", "xuan", "x"),
        ("传", "chuan", "c"),
        ("片", "pian", "p"),
        ("投", "tou", "t"),
        ("标", "biao", "b"),
        ("文", "wen", "w"),
        ("件", "jian", "j"),
        ("合", "he", "h"),
        ("同", "tong", "t"),
        ("财", "cai", "c"),
        ("务", "wu", "w"),
        ("报", "bao", "b"),
        ("表", "biao", "b"),
        ("设", "she", "s"),
        ("计", "ji", "j"),
        ("稿", "gao", "g"),
        ("照", "zhao", "z"),
        ("视", "shi", "s"),
        ("频", "pin", "p"),
        ("音", "yin", "y"),
        ("代", "dai", "d"),
        ("码", "ma", "m"),
        ("备", "bei", "b"),
        ("忘", "wang", "w"),
        ("录", "lu", "l"),
        ("剪", "jian", "j"),
        ("辑", "ji", "j"),
        ("素", "su", "s"),
        ("材", "cai", "c"),
        ("厦", "xia", "x"),
        ("门", "men", "m"),
        ("霜", "shuang", "s"),
        ("钟", "zhong", "z"),
        ("盐", "yan", "y"),
        ("渡", "du", "d"),
        ("富", "fu", "f"),
        ("岳", "yue", "y"),
        ("图", "tu", "t"),
        ("谱", "pu", "p"),
        ("微", "wei", "w"),
        ("缩", "suo", "s"),
        ("沙", "sha", "s"),
        ("盘", "pan", "p"),
        ("绿", "lv", "l"),
        ("女", "nv", "n"),
        ("略", "lve", "l"),
        ("虐", "nve", "n"),
    ],
)
def test_common_hanzi_accuracy(char: str, expected_full: str, expected_abbr: str) -> None:
    assert to_pinyin_full(char) == expected_full
    assert to_pinyin_abbr(char) == expected_abbr


@pytest.mark.parametrize(
    ("char", "expected_full"),
    [
        ("睿", "rui"),
        ("宸", "chen"),
        ("鑫", "xin"),
        ("梓", "zi"),
        ("沐", "mu"),
        ("岚", "lan"),
        ("曦", "xi"),
        ("曜", "yao"),
        ("玥", "yue"),
        ("鹭", "lu"),
        ("茗", "ming"),
        ("淼", "miao"),
        ("璀", "cui"),
        ("璨", "can"),
        ("穹", "qiong"),
        ("鲲", "kun"),
        ("麒", "qi"),
        ("麟", "lin"),
        ("熵", "shang"),
        ("阈", "yu"),
        ("囧", "jiong"),
        ("怼", "dui"),
        ("喵", "miao"),
        ("嗯", "en"),
        ("嗨", "hai"),
        ("骁", "xiao"),
        ("煜", "yu"),
        ("吒", "zha"),
    ],
)
def test_extra_level2_hanzi(char: str, expected_full: str) -> None:
    assert to_pinyin_full(char) == expected_full
    assert to_pinyin_abbr(char) == expected_full[0]


@pytest.mark.parametrize(
    ("text", "expected_full", "expected_abbr"),
    [
        ("音乐.mp3", "yinyuemp3", "yymp3"),
        ("银行流水.xlsx", "yinhangliushuixlsx", "yhlsxlsx"),
        ("重新命名_v2.txt", "chongxinmingmingv2txt", "cxmmv2txt"),
        ("重命名工具.exe", "chongmingminggongjuexe", "cmmgjexe"),
        ("厦门旅游攻略.pdf", "xiamenlvyougonglvepdf", "xmlyglpdf"),
        ("大厦平面图.dwg", "dashapingmiantudwg", "dspmtdwg"),
        ("调色预设.cube", "tiaoseyushecube", "tsyscube"),
        ("Shader着色器.glsl", "shaderzhuoseqiglsl", "shaderzsqglsl"),
        ("会计报表.xlsx", "kuaijibaobiaoxlsx", "kjbbxlsx"),
        ("出差报销单.pdf", "chuchaibaoxiaodanpdf", "ccbxdpdf"),
        ("还款计划.docx", "huankuanjihuadocx", "hkjhdocx"),
        ("成都美食地图.png", "chengdumeishiditupng", "cdmsdtpng"),
        ("还", "hai", "h"),
        ("都", "dou", "d"),
        ("着", "zhe", "z"),
        ("角色设定.psd", "jueseshedingpsd", "jssdpsd"),
        ("校对稿.docx", "jiaoduigaodocx", "jdgdocx"),
        ("模板库", "mubanku", "mbk"),
        ("分辨率测试.png", "fenbianlvceshipng", "fblcspng"),
    ],
)
def test_polyphone_and_phrase_overrides(text: str, expected_full: str, expected_abbr: str) -> None:
    assert to_pinyin_full(text) == expected_full
    assert to_pinyin_abbr(text) == expected_abbr


def test_real_project_filenames() -> None:
    f1 = "拾序_Findex_16x9_横版开源宣传片.mp4"
    full1, abbr1 = build_search_pinyin(f1)
    assert full1 == "shixufindex16x9hengbankaiyuanxuanchuanpianmp4"
    assert abbr1 == "sxfindex16x9hbkyxcpmp4"
    for kw in ("shixu", "findex", "16x9", "hengban", "kaiyuan", "xuanchuanpian", "shixufindex", "mp4"):
        assert kw in full1
    for kw in ("sx", "xcp", "sxfindex", "findex", "16x9", "hbky", "mp4"):
        assert kw in abbr1

    f2 = "购买超龄人员劳务服务项目_投标文件.docx"
    full2, abbr2 = build_search_pinyin(f2)
    assert full2 == "goumaichaolingrenyuanlaowufuwuxiangmutoubiaowenjiandocx"
    assert abbr2 == "gmclrylwfwxmtbwjdocx"
    assert "toubiaowenjian" in full2
    assert "tbwj" in abbr2

    f3 = "霜钟盐渡.html"
    full3, abbr3 = build_search_pinyin(f3)
    assert full3 == "shuangzhongyanduhtml"
    assert abbr3 == "szydhtml"

    f4 = "雨夜日式街区微缩沙盘.html"
    full4, abbr4 = build_search_pinyin(f4)
    assert full4 == "yuyerishijiequweisuoshapanhtml"
    assert abbr4 == "yyrsjqwssphtml"

    f5 = "2026_打车发票.pdf"
    full5, abbr5 = build_search_pinyin(f5)
    assert full5 == "2026dachefapiaopdf"
    assert abbr5 == "2026dcfppdf"


def test_mixed_text_fullwidth_emoji_and_rare_hanzi() -> None:
    # Fullwidth alphanumeric normalized via NFKC
    assert to_pinyin_full("Ｆｉｎｄｅｘ＿２０２６宣传") == "findex2026xuanchuan"
    assert to_pinyin_abbr("Ｆｉｎｄｅｘ＿２０２６宣传") == "findex2026xc"

    # Punctuation & emoji only
    assert to_pinyin_full("🎉🔥_---.!!!") == ""
    assert to_pinyin_abbr("🎉🔥_---.!!!") == ""

    # Rare/extension Hanzi outside dictionary preserved verbatim without crash
    rare = "测试龘靐_v1.txt"
    assert to_pinyin_full(rare) == "ceshi龘靐v1txt"
    assert to_pinyin_abbr(rare) == "cs龘靐v1txt"

    # Empty strings
    assert to_pinyin_full("") == ""
    assert to_pinyin_abbr("") == ""


def test_build_search_pinyin_segments_and_note_truncation() -> None:
    full, abbr = build_search_pinyin(
        name="拾序_宣传片.mp4",
        rel_path=r"视频素材\2026项目\拾序_宣传片.mp4",
        note="厦门 出差 音乐 备份",
    )
    # Trailing segment matching name is deduplicated; segments are space-separated.
    assert full == "shixuxuanchuanpianmp4 shipinsucai 2026xiangmu xiamenchuchaiyinyuebeifen"
    assert abbr == "sxxcpmp4 spsc 2026xm xmccyybf"

    # POSIX path also supported
    full_posix, abbr_posix = build_search_pinyin(
        name="合同.pdf",
        rel_path="财务/合同.pdf",
    )
    assert full_posix == "hetongpdf caiwu"
    assert abbr_posix == "htpdf cw"

    # Note truncation protects SQLite index size
    long_note = "拾" * (MAX_NOTE_CHARS + 500) + "尾"
    full_long, abbr_long = build_search_pinyin("a.txt", note=long_note)
    note_full = full_long.split(" ", 1)[1]
    note_abbr = abbr_long.split(" ", 1)[1]
    assert note_full == "shi" * MAX_NOTE_CHARS
    assert note_abbr == "s" * MAX_NOTE_CHARS
    assert "wei" not in note_full

    # Blank inputs
    assert build_search_pinyin("") == ("", "")
    assert build_search_pinyin("  ", "///", "🎉") == ("", "")


def test_normalize_query_tokens() -> None:
    assert normalize_query_tokens("") == []
    assert normalize_query_tokens("   \t\n\u3000  ") == []
    assert normalize_query_tokens("  SX   Findex  ") == ["sx", "findex"]
    assert normalize_query_tokens("拾序\u3000xcp 宣传片") == ["拾序", "xcp", "宣传片"]
    assert normalize_query_tokens("Ｆｉｎｄｅｘ report.pdf my-app") == [
        "findex",
        "report.pdf",
        "my-app",
    ]


def test_benchmark_10000_filenames() -> None:
    samples = [
        ("拾序_Findex_16x9_横版开源宣传片.mp4", "视频项目/宣传片/拾序_Findex_16x9_横版开源宣传片.mp4", "厦门剪辑素材"),
        ("购买超龄人员劳务服务项目_投标文件.docx", "办公文档/招投标/购买超龄人员劳务服务项目_投标文件.docx", "法务审核"),
        ("霜钟盐渡.html", "前端作品/交互页面/霜钟盐渡.html", "微缩视觉"),
        ("雨夜日式街区微缩沙盘.html", "3D沙盘/WebGL/雨夜日式街区微缩沙盘.html", "Blender导出"),
        ("2026_打车发票_报销单.pdf", "财务/2026Q1/2026_打车发票_报销单.pdf", "出差报销"),
        ("音乐素材_重命名_v2.wav", "音频/配乐/音乐素材_重命名_v2.wav", "银行广告片"),
        ("Shader着色器调色预设.cube", "设计资源/LUT/Shader着色器调色预设.cube", "校色用"),
        ("会计报表_年度汇总.xlsx", "财务/年终/会计报表_年度汇总.xlsx", "财务核对"),
        ("README_部署文档.md", "projects/findex/README_部署文档.md", "开源仓库"),
        ("富岳图谱_微缩沙盘_概念稿.png", "设计稿/富岳图谱_微缩沙盘_概念稿.png", "睿宸曦曜"),
    ]
    dataset = [samples[i % len(samples)] for i in range(10_000)]

    start = time.perf_counter()
    results = [build_search_pinyin(name, rel, note) for name, rel, note in dataset]
    elapsed = time.perf_counter() - start

    assert len(results) == 10_000
    assert results[0][0].startswith("shixufindex16x9")
    assert results[0][1].startswith("sxfindex16x9")
    print(f"\n[benchmark] 10,000 build_search_pinyin calls took {elapsed * 1000:.1f} ms")
    # Guard against accidental O(n^2) regressions while staying comfortable on slow CI boxes.
    assert elapsed < 2.0
