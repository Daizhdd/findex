"""Evaluate up to five API models on identical synthetic MCP inputs, offline by default."""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from create_mcp_benchmark_vault import build_benchmark_vault

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.ai.providers import ModelError, Profile, request
from app.mcp_server import FindexMcpServer
from app.scanner import scan_mount

TOPICS = {
    "差旅报销": ["贴好机场大巴的票根", "出差住宿发票还缺一张", "二等座票价按实列支", "外地培训餐补每天80元", "财务已退回异地打车凭证"],
    "采购合同": ["供货方须在签字后十日交付", "买卖双方约定违约金上限", "设备到货验收后结清尾款", "请供应商盖骑缝章", "质保期内更换配件由卖方承担"],
    "产品设计": ["收藏图标需要选中状态", "补齐移动端空列表线框图", "评审新版导航原型", "表单字段的提示色对比度偏低", "给搜索框补充键盘交互说明"],
    "内容运营": ["周三发布视频剪辑花絮", "整理上周评论区高频问题", "公众号排版需要新版封面", "对比两个标题的打开率", "调整下周社媒选题日历"],
    "模型评测": ["记录百万输入词元报价", "测量首字延迟和解码速度", "比较长文本召回准确率", "同一推理题重复采样三次", "在盲测中记录幻觉率"],
}


def call(server, name, **args):
    response = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                      "params": {"name": name, "arguments": args}})["result"]
    if response["isError"]:
        raise RuntimeError(response["content"][0]["text"])
    return json.loads(response["content"][0]["text"])


def fixture(directory):
    vault = directory / "vault"
    build_benchmark_vault(vault, count=175)
    answers = [(topic, text) for topic, sentences in TOPICS.items() for text in sentences]
    random.Random(1219).shuffle(answers)
    gold = {}
    for index, (topic, sentence) in enumerate(answers):
        name = f"样本记录-{index:02}.txt"
        (vault / name).write_text(sentence, encoding="utf-8")
        gold[name] = topic
    server = FindexMcpServer(db_path=directory/"isolated.db", enable_live_proxy=False)
    mid = server.db.create_mount(str(vault), ignore_patterns=["_BENCHMARK_INFO.json"])["id"]
    scan_mount(server.db, mid)
    entries = call(server, "findex_search_entries", q="样本记录")["items"]
    samples = {}
    for e in entries:
        text = call(server, "findex_read_file_preview", entry_id=e["id"])["content"]
        samples[e["name"]] = (e["id"], text, gold[e["name"]])
    assert len(samples) == len(gold)
    return server, [samples[name] for name in sorted(samples)]


def classify(config, samples):
    profile = Profile(endpoint=config["endpoint"], model=config["model"])
    if profile.local or not profile.endpoint.startswith("https://"):
        raise ValueError("基准测试仅支持 HTTPS 云端 API")
    env = config["key_env"]
    if not env.startswith("FINDEX_BENCH_") or not os.getenv(env):
        raise ValueError("请为此服务配置专用 FINDEX_BENCH_ 环境变量")
    docs = [text for _, text, _ in samples]
    prompt = ("按顺序给每个句子选择一个主题，仅返回 JSON 对象，labels 字段为等长字符串数组。候选主题为"
              + json.dumps(list(TOPICS), ensure_ascii=False) + "\n" + json.dumps(docs,ensure_ascii=False))
    payload = {"model":profile.model,"messages":[{"role":"user","content":prompt}],
               "response_format":{"type":"json_object"}, "stream":False}
    limit = "max_completion_tokens" if profile.endpoint == "https://api.openai.com/v1" else "max_tokens"
    payload[limit] = 1024
    if profile.endpoint == "https://api.deepseek.com":
        payload["thinking"] = {"type":"disabled"}
    start = time.perf_counter()
    response = request(profile, os.environ[env], "/chat/completions", payload)
    elapsed = time.perf_counter() - start
    usage = response.get("usage") or {}
    report = {"seconds": round(elapsed, 3), "input": usage.get("prompt_tokens"), "output": usage.get("completion_tokens")}
    if all(isinstance(report[k], int) for k in ("input","output")) and "prices_per_million" in config:
        prices = config["prices_per_million"]
        report["estimated_cost"] = round((report["input"]*prices[0] + report["output"]*prices[1])/1e6, 8)
        report["currency"] = config["currency"]
    try:
        labels = json.loads(response["choices"][0]["message"]["content"])["labels"]
        if not isinstance(labels, list) or len(labels) != len(docs):
            raise ValueError
    except (KeyError, ValueError, IndexError, TypeError):
        labels = []
        report["invalid_format"] = True
    return labels, report


def score(server, samples, labels):
    groups = defaultdict(list)
    hits = 0
    for (eid, _, expected), label in zip(samples, labels):
        if isinstance(label, str) and label in TOPICS:
            groups[label].append(eid)
            hits += int(label == expected)
    restored = conflicts = 0
    if groups:
        plan = call(server, "findex_submit_organization_plan", title="模拟资料归类验证", actions=[
            {"type":"tag", "entry_ids":entries, "tag_names":[name]} for name,entries in groups.items()])
        server.db.apply_agent_proposal(plan["id"])
        _, restored, _, conflicts = server.db.revert_agent_proposal(plan["id"])
        if conflicts or restored != sum(map(len, groups.values())):
            raise RuntimeError("回滚不完整，终止本轮比较")
    return {"correct":hits, "samples":len(samples), "accuracy":hits/len(samples), "restored":restored}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-config", type=Path, help="显式联网，每个模型一次请求，可能计费。省略则离线自检。")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="findex-benchmark-") as tmp:
        server, samples = fixture(Path(tmp))
        if not args.live_config:
            print(json.dumps({"mode":"offline-pipeline-check", "entries":server.db.query_entries()[1],
                              "samples":len(samples), "restored":score(server,samples,[r[2] for r in samples])["restored"],
                              "model_calls":0}))
            return
        configs = json.loads(args.live_config.read_text(encoding="utf-8-sig"))
        if not isinstance(configs, list) or not 1 <= len(configs) <= 5:
            parser.error("需要 1 到 5 个模型配置")
        for config in configs:
            report = {"model":config["model"],"endpoint":config["endpoint"]}
            try:
                labels, metrics = classify(config,samples)
                report.update(metrics)
                report.update(score(server,samples,labels))
            except (KeyError, ValueError, OSError) as exc:
                report["error"] = type(exc).__name__
            except ModelError as exc:
                report["error"] = str(exc)
            print(json.dumps(report,ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
