"""Storage statistics based solely on a consistent snapshot of the local index."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from typing import Any

from .config import CATEGORY_META

_VALID_EXT_RE = re.compile(r'[^.\s,，/\\:*?"<>|\x00-\x1f\x7f]{1,32}')


def midnight(day: date) -> int:
    return int(datetime.combine(day, time.min).timestamp())


def month_start(day: date, offset: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def bucket(
    label: str,
    filters: dict[str, Any] | None = None,
    nav: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "label": label,
        "bytes": 0,
        "count": 0,
        "filters": filters or {},
        "nav": nav or {"type": "all"},
        **extra,
    }


def space_report(db, today: date | None = None) -> dict[str, Any]:
    day = today or date.today()
    sizes = [0, 1, 1024**2, 10 * 1024**2, 100 * 1024**2, 1024**3]
    size_labels = [
        "空文件或空工程",
        "不足 1 MB",
        "1 至 10 MB",
        "10 至 100 MB",
        "100 MB 至 1 GB",
        "1 GB 及以上",
    ]
    size_groups = [
        bucket(
            label,
            {"min_size": n, **({"max_size": sizes[i + 1] - 1} if i + 1 < len(sizes) else {})},
        )
        for i, (label, n) in enumerate(zip(size_labels, sizes))
    ]
    ages = [midnight(day - timedelta(days=d)) for d in (6, 29, 89, 364)]
    age_groups = [
        bucket(
            label,
            {
                **({"modified_after": ages[i]} if i < len(ages) else {}),
                **({"modified_before": ages[i - 1]} if i else {}),
            },
        )
        for i, label in enumerate(["最近 7 天", "8 至 30 天", "31 至 90 天", "91 至 365 天", "超过 365 天"])
    ]
    starts = [month_start(day, i) for i in range(-11, 2)]
    months = [
        bucket(
            d.strftime("%Y-%m"),
            {"modified_after": midnight(d), "modified_before": midnight(starts[i + 1])},
        )
        for i, d in enumerate(starts[:-1])
    ]
    month_map = {m["label"]: m for m in months}
    mounts: dict[int, dict[str, Any]] = {}
    categories: dict[str, dict[str, Any]] = {}
    total = bucket("全部档案")
    files = bucket("散落单文件")
    projects = bucket("工程项目", nav={"type": "category", "category": "project"})
    untagged = bucket("未打标签", {"has_tags": False})
    starred = bucket("星标收藏", nav={"type": "starred"})
    large = bucket("100 MB 及以上", {"min_size": 100 * 1024**2})

    def add(target: dict[str, Any], count: int, size: int) -> None:
        target["count"] += int(count or 0)
        target["bytes"] += int(size or 0)

    extensions: list[dict[str, Any]] = []
    folders: list[dict[str, Any]] = []

    with db.read_snapshot() as conn:
        for row in conn.execute("SELECT id, name, path FROM mounts WHERE enabled = 1 ORDER BY id"):
            mounts[row["id"]] = bucket(
                row["name"],
                nav={"type": "mount", "mountId": row["id"]},
                id=row["id"],
                path=row["path"],
            )

        # Reduce cardinality in SQLite before crossing into Python.
        rows = conn.execute(
            """
            SELECT e.mount_id, e.category, e.is_project,
                COUNT(*) AS amount, COALESCE(SUM(e.size), 0) AS bytes,
                CASE WHEN e.size = 0 THEN 0 WHEN e.size < ? THEN 1 WHEN e.size < ? THEN 2
                     WHEN e.size < ? THEN 3 WHEN e.size < ? THEN 4 ELSE 5 END AS sz,
                CASE WHEN e.mtime >= ? THEN 0 WHEN e.mtime >= ? THEN 1 WHEN e.mtime >= ? THEN 2
                     WHEN e.mtime >= ? THEN 3 ELSE 4 END AS age,
                CASE WHEN e.mtime >= ? AND e.mtime < ? THEN strftime('%Y-%m', e.mtime, 'unixepoch', 'localtime') END AS month,
                COALESCE(SUM(e.starred), 0) AS stars,
                COALESCE(SUM(e.size * e.starred), 0) AS star_bytes,
                COALESCE(SUM(et.entry_id IS NULL), 0) AS untouched,
                COALESCE(SUM(CASE WHEN et.entry_id IS NULL THEN e.size ELSE 0 END), 0) AS untagged_bytes
            FROM active_entries e
            JOIN mounts m ON m.id = e.mount_id
            LEFT JOIN (SELECT DISTINCT entry_id FROM entry_tags) et ON et.entry_id = e.id
            WHERE m.enabled = 1
            GROUP BY e.mount_id, e.category, e.is_project, sz, age, month
            """,
            (*sizes[2:], *ages, midnight(starts[0]), midnight(starts[-1])),
        )
        for r in rows:
            key = r["category"]
            if key not in categories:
                categories[key] = bucket(
                    CATEGORY_META.get(key, {"label": key})["label"],
                    nav={"type": "category", "category": key},
                    key=key,
                )
            bins = [total, mounts[r["mount_id"]], categories[key], size_groups[r["sz"]], age_groups[r["age"]]]
            if r["is_project"]:
                bins.append(projects)
            else:
                bins.append(files)
            if r["sz"] >= 4:
                bins.append(large)
            if r["month"] in month_map:
                bins.append(month_map[r["month"]])
            for target in bins:
                add(target, r["amount"], r["bytes"])
            add(starred, r["stars"], r["star_bytes"])
            add(untagged, r["untouched"], r["untagged_bytes"])

        ext_rows = conn.execute(
            """
            SELECT LOWER(e.ext) AS ext, COUNT(*) AS amount, COALESCE(SUM(e.size), 0) AS bytes
            FROM active_entries e
            JOIN mounts m ON m.id = e.mount_id
            WHERE m.enabled = 1 AND e.is_project = 0 AND e.ext <> ''
            GROUP BY LOWER(e.ext)
            ORDER BY bytes DESC, amount DESC, ext ASC
            LIMIT 12
            """
        )
        for r in ext_rows:
            raw_ext = str(r["ext"])
            clean = raw_ext.removeprefix(".")
            clickable = bool(_VALID_EXT_RE.fullmatch(clean))
            item = bucket(
                raw_ext.upper(),
                {"exts": clean} if clickable else {},
                ext=raw_ext,
                clickable=clickable,
            )
            add(item, r["amount"], r["bytes"])
            extensions.append(item)

        folder_rows = conn.execute(
            """
            SELECT e.mount_id, m.name AS mount_name,
                CASE
                    WHEN instr(REPLACE(e.rel_path, char(92), '/'), '/') > 0
                    THEN substr(
                        REPLACE(e.rel_path, char(92), '/'),
                        1,
                        instr(REPLACE(e.rel_path, char(92), '/'), '/') - 1
                    )
                    ELSE ''
                END AS top_folder,
                COUNT(*) AS amount,
                COALESCE(SUM(e.size), 0) AS bytes
            FROM active_entries e
            JOIN mounts m ON m.id = e.mount_id
            WHERE m.enabled = 1
            GROUP BY e.mount_id, top_folder
            ORDER BY bytes DESC, amount DESC, e.mount_id ASC, top_folder ASC
            LIMIT 10
            """
        )
        for r in folder_rows:
            folder = str(r["top_folder"])
            label = folder if folder else "（根目录）"
            item = bucket(
                label,
                nav={"type": "mount", "mountId": r["mount_id"],
                     "folder": folder, "folderRecursive": bool(folder)},
                mount_id=r["mount_id"],
                mount_name=r["mount_name"],
                folder=folder,
            )
            add(item, r["amount"], r["bytes"])
            folders.append(item)

        missing_row = conn.execute(
            """
            SELECT COUNT(*) AS amount,
                COALESCE(SUM(
                    starred OR note <> '' OR EXISTS(
                        SELECT 1 FROM entry_tags et
                        WHERE et.entry_id = e.id AND et.source <> 'auto'
                    )
                ), 0) AS annotated
            FROM entries e
            JOIN mounts m ON m.id = e.mount_id
            WHERE m.enabled = 1 AND missing_since IS NOT NULL
            """
        ).fetchone()
        missing = {
            "amount": int(missing_row["amount"] or 0),
            "annotated": int(missing_row["annotated"] or 0),
        }

    sorted_categories = sorted(
        categories.values(),
        key=lambda item: (-item["bytes"], -item["count"], item["label"]),
    )
    sorted_mounts = sorted(
        mounts.values(),
        key=lambda item: (-item["bytes"], -item["count"], item["id"]),
    )
    return {
        "total": total,
        "files": files,
        "projects": projects,
        "categories": sorted_categories,
        "mounts": sorted_mounts,
        "extensions": extensions,
        "folders": folders,
        "age": age_groups,
        "size": size_groups,
        "months": months,
        "untagged": untagged,
        "large": large,
        "starred": starred,
        "missing": missing,
        "active_mount_count": len(sorted_mounts),
    }
