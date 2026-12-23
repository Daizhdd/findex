"""Generate a reproducible, realistic messy local vault for Findex MCP demos and multi-model benchmarks.

Usage:
    python scripts/create_mcp_benchmark_vault.py --out D:/tmp/findex-bench-vault --count 200
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

TOPICS = [
    ("AI模型性价比", "benchmark", ["GPT-6.3", "Gemini-4", "Claude-5.6", "DeepSeek", "Qwen3"]),
    ("年度财务报销", "finance", ["差旅费", "云服务账单", "API充值发票", "季度预算", "对账单"]),
    ("项目合作合同", "contract", ["技术服务协议", "保密协议NDA", "外包交付清单", "供应商报价", "验收报告"]),
    ("产品设计方案", "product", ["Findex-MCP架构", "交互线框说明", "用户增长复盘", "发布清单", "需求评审"]),
    ("内容运营素材", "content", ["X爆款选题", "Thread大纲", "视频分镜脚本", "数据复盘周报", "配图说明"]),
]


def _write_docx(path: Path, title: str, paragraphs: list[str]) -> None:
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    body = "".join(
        f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>"
        for p in [title, *paragraphs]
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("word/document.xml", doc_xml)


def _write_png(path: Path, label: str, idx: int) -> None:
    colors = [(200, 90, 50), (45, 110, 180), (50, 145, 105), (140, 85, 175), (210, 145, 40)]
    im = Image.new("RGB", (640, 360), color=colors[idx % len(colors)])
    draw = ImageDraw.Draw(im)
    draw.rectangle((24, 24, 616, 336), outline=(255, 255, 255), width=3)
    draw.text((48, 48), f"Findex Benchmark #{idx:03d} - {label}", fill=(255, 255, 255))
    im.save(path, format="PNG")


_GENERATOR_MARKER = "findex-mcp-benchmark"


def _ensure_safe_clean_target(out_dir: Path) -> None:
    resolved = out_dir.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"安全拦截：禁止对根目录执行 --clean：{resolved}")
    if not resolved.exists():
        return
    if not resolved.is_dir():
        raise ValueError(f"安全拦截：目标不是目录：{resolved}")
    marker_file = resolved / "_BENCHMARK_INFO.json"
    if marker_file.is_file():
        try:
            meta = json.loads(marker_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"安全拦截：标记文件损坏，拒绝清理 {resolved}") from exc
        if meta.get("generator") == _GENERATOR_MARKER:
            return
    if any(resolved.iterdir()):
        raise ValueError(
            f"安全拦截：{resolved} 为非空目录且不含 Findex 基准靶场标记，拒绝执行 --clean 递归删除！"
        )


def build_benchmark_vault(out_dir: Path, count: int = 200, clean: bool = False) -> dict[str, int]:
    if clean and out_dir.exists():
        _ensure_safe_clean_target(out_dir)
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    subdirs = [
        out_dir / "Downloads_Messy",
        out_dir / "Desktop_Temp",
        out_dir / "Archive_Old",
        out_dir / "Work_Drafts",
    ]
    for d in subdirs:
        d.mkdir(parents=True, exist_ok=True)

    stats = {"markdown": 0, "docx": 0, "code": 0, "zip": 0, "image": 0, "duplicates": 0, "projects": 0}
    created = 0

    # 1. Folded code projects (4 repos)
    project_specs = [
        ("findex-mcp-demo", "Python FastAPI + MCP local file agent organizer demo"),
        ("x-growth-tracker", "TypeScript analytics dashboard for X/Twitter engagement metrics"),
        ("llm-cost-calculator", "CLI benchmark comparing per-task token costs across frontier models"),
        ("invoice-ocr-helper", "Small script collection for sorting monthly cloud billing statements"),
    ]
    for pname, pdesc in project_specs:
        if created >= count:
            break
        pdir = out_dir / "Work_Drafts" / pname
        (pdir / ".git").mkdir(parents=True, exist_ok=True)
        (pdir / "README.md").write_text(f"# {pname}\n\n{pdesc}\n", encoding="utf-8")
        (pdir / "package.json").write_text(
            json.dumps({"name": pname, "version": "0.1.0", "description": pdesc}, indent=2),
            encoding="utf-8",
        )
        (pdir / "main.py").write_text(f'"""Entry point for {pname}."""\nprint("{pname}")\n', encoding="utf-8")
        stats["projects"] += 1
        created += 1

    # 2. Mixed realistic messy files with ambiguous filenames so Agent must inspect content
    idx = 0
    dup_seeds: list[Path] = []
    while created < count:
        topic_cn, topic_slug, subitems = TOPICS[idx % len(TOPICS)]
        sub = subitems[(idx // len(TOPICS)) % len(subitems)]
        folder = subdirs[idx % len(subdirs)]
        kind = idx % 5

        # Intentionally mix clear names and cryptic names ("新建文档 (3)", "final_v2", etc.)
        cryptic = idx % 3 == 0
        stem = f"未命名_材料_{idx:03d}_final" if cryptic else f"2026_{sub}_{idx:03d}"

        if kind == 0:
            p = folder / f"{stem}.md"
            p.write_text(
                f"# {topic_cn} · {sub}\n\n"
                f"- 归属主题：{topic_cn}\n"
                f"- 关键要点：记录 {sub} 的核心结论、成本对比与后续待办。\n"
                f"- 样本编号：{idx:03d}\n",
                encoding="utf-8",
            )
            stats["markdown"] += 1
            if len(dup_seeds) < 8:
                dup_seeds.append(p)
        elif kind == 1:
            p = folder / f"{stem}.docx"
            _write_docx(
                p,
                f"{topic_cn} - {sub}",
                [
                    f"本文档属于「{topic_cn}」专题，聚焦 {sub} 的详细条款与执行数据。",
                    f"建议分类标签：{topic_cn}、{topic_slug}。编号 #{idx:03d}。",
                ],
            )
            stats["docx"] += 1
        elif kind == 2:
            p = folder / f"script_{topic_slug}_{idx:03d}.py"
            p.write_text(
                f'"""Utility script for {topic_cn} ({sub})."""\n'
                f"TOPIC = {topic_cn!r}\n"
                f"SUBITEM = {sub!r}\n"
                "def run():\n"
                "    return {'topic': TOPIC, 'subitem': SUBITEM}\n",
                encoding="utf-8",
            )
            stats["code"] += 1
        elif kind == 3:
            p = folder / f"pack_{idx:03d}.zip"
            with zipfile.ZipFile(p, "w") as zf:
                zf.writestr(f"{topic_slug}/README.txt", f"Archive for {topic_cn} - {sub}\n")
                zf.writestr(f"{topic_slug}/data_{idx:03d}.json", json.dumps({"topic": topic_cn, "item": sub}, ensure_ascii=False))
            stats["zip"] += 1
        else:
            p = folder / f"IMG_202612_{idx:04d}.png"
            _write_png(p, f"{topic_slug}-{sub}", idx)
            stats["image"] += 1
            if len(dup_seeds) < 12:
                dup_seeds.append(p)

        created += 1
        idx += 1

        # Inject controlled exact duplicates (~8% of vault) in another folder
        if created < count and dup_seeds and idx % 13 == 0:
            src_file = dup_seeds[(idx // 13) % len(dup_seeds)]
            copy_target = subdirs[(idx + 2) % len(subdirs)] / f"Copy_of_{idx:03d}_{src_file.name}"
            shutil.copy2(src_file, copy_target)
            stats["duplicates"] += 1
            created += 1

    manifest = {
        "generator": _GENERATOR_MARKER,
        "total_created": created,
        "stats": stats,
        "checksum_seed": hashlib.sha256(f"{count}:{created}".encode()).hexdigest()[:12],
    }
    (out_dir / "_BENCHMARK_INFO.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a reproducible Findex MCP benchmark vault")
    parser.add_argument("--out", required=True, help="Output directory for generated messy files")
    parser.add_argument("--count", type=int, default=200, help="Approximate entry count (default 200)")
    parser.add_argument("--clean", action="store_true", help="Remove existing output directory first")
    args = parser.parse_args()
    stats = build_benchmark_vault(Path(args.out).expanduser().resolve(), count=args.count, clean=args.clean)
    print(json.dumps({"ok": True, "out": args.out, "stats": stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
