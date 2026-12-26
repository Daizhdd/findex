"""Measure representative searches over a disposable 100k-row index."""
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db import Database


def measure(directory: Path):
    db = Database(directory / "benchmark.db")
    mid = db.create_mount(str(directory))["id"]
    with db.connect() as conn:
        conn.executemany(
            "INSERT INTO entries(mount_id,path,rel_path,parent_dir,name,mtime,indexed_at,pinyin_full,pinyin_abbr) "
            "VALUES(?,?,?,'演示',?,?,0,?,?)",
            ((mid, str(i), "演示/"+str(i), ("项目归档" if i % 7000 == 0 else "日常资料")+str(i)+".md", i,
              "xiangmuguidang" if i % 7000 == 0 else "richangziliao",
              "xmgd" if i % 7000 == 0 else "rczl") for i in range(100000)))
    for q, expected in (("项目归档",15), ("xmgd",15), ("不存在的全文词",0), ("资料",99985),
                        ("项目",15), ("日常资料",99985)):
        times = []
        for _ in range(4):
            start = perf_counter()
            _, total = db.query_entries(q=q)
            times.append((perf_counter()-start)*1000)
            assert total == expected
        print(f"{q:<14} {total:>6}  {median(times[1:]):.1f} ms")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-search-") as tmp:
        measure(Path(tmp))
