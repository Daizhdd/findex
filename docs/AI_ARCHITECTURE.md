# 拾序 · Findex Roadmap #3 架构蓝图：可插拔 AI 智能摘要与自动打标 + 10 万级性能演进

> 本文保留原始设计目标。已交付范围与操作方式见 [v1.1 使用说明](./V1_1.md)。当前优先接入云端 API，所有目录默认禁止分析。Windows 用户密钥由 DPAPI 按服务地址隔离。批次按顺序派发，按预留 tokens 控制预算，退出后不会自动重放。

## 一、可插拔 AI 引擎零侵入架构（Ollama / OpenAI 兼容）

### 1.1 模块划分（`backend/app/ai/`）

```text
backend/app/ai/
├── __init__.py
├── schemas.py              # Pydantic v2 请求/输出/Structured Output Schema
├── secrets.py              # SecretStore 协议 + Keyring / Windows DPAPI / Env
├── extractor.py            # 分类型只读抽取 + PrivacyPolicy + PII 脱敏
├── providers/
│   ├── base.py             # AIProvider Protocol + 能力描述
│   ├── ollama.py           # 本地 Ollama /api/chat (原生 JSON Schema format)
│   └── openai_compat.py    # OpenAI 兼容 /chat/completions (3 级 Schema 降级)
├── queue.py                # SQLite 持久队列 + asyncio WorkerPool + 熔断 + SSE Broker
├── migrations.py           # schema_migrations 幂等版本迁移
└── service.py              # Dry-run 预估、入队、缓存命中、采纳/拒绝、回滚
```

### 1.2 零侵入内容抽取与隐私策略

- **硬约束**：复用 `actions.py::ensure_entry_safe_path`，严格只读打开、禁止独占锁、绝不在源目录写入任何 `.findex` sidecar 文件。
- **分格式策略**：
  - **代码 / 文本**：头 12KB + 尾 4KB，NUL 二进制检测，UTF-8 → GB18030 回退，HTML 剔除 `<script>/<style>`。
  - **Office（docx/xlsx/pptx）**：纯标准库 `zipfile` + `xml.etree` 只读解析前段核心文本/表头。
  - **PDF**：可选懒加载 `pypdf`/`pymupdf` 抽取前 5 页；无依赖或扫描件优雅降级 `metadata_only`。
  - **图片**：L1 恒可用（Pillow 宽高 + 非 GPS EXIF，默认剥离经纬度与序列号）；L2 可选多模态（复用 `THUMB_DIR` 或内存缩放到 ≤1024px 发给 Vision 模型）。
  - **折叠工程**：严禁全仓遍历！仅采目录名、`project_type`、顶层列表 + 白名单清单（`README*` 前 8KB、`package.json`/`pyproject.toml`/`Cargo.toml` 核心字段）。
- **Mount 级隐私策略**：`off` / `local_only`（默认，仅回环 Ollama）/ `metadata_only` / `allow_remote`（带 PII 正则脱敏 + 敏感文件名黑名单）。
- **Prompt Injection 隔离**：不可信文件内容用 `<untrusted_document>` 严格定界，AI 输出仅能写受 Schema 约束的摘要/建议标签，无权触发任何本地系统动作。

### 1.3 API Key 安全隔离与 Structured Output

- **绝不明文入库、绝不回传前端**：SQLite `ai_profiles` 仅存 `secret_source`、`secret_ref` 与末 4 位提示 `api_key_hint`；真实密钥优先存 OS Keyring，其次 Windows DPAPI 本地加密保险箱（`ctypes` 零依赖），或环境变量引用。
- **3 级 Structured Output 协商降级**：`json_schema (strict)` → `json_object` → Markdown fence JSON 提取 + Pydantic v2 强校验 + 最多 1 次 repair 重试。

### 1.4 异步队列、缓存去重、预算熔断与 SSE

- **内容指纹缓存（`ai_cache`）**：缓存键 `(content_hash, prompt_version, profile_fingerprint)`，重复文件/重命名/重扫 100% 命中缓存、0 Token 消耗。
- **并发与熔断**：本地 Ollama 默认并发 `1`（防显存 OOM），远程 OpenAI 兼容默认并发 `2~4` + RPM 令牌桶；入队前强制 Dry-run 预估；支持批次级 & 日级 Token/费用上限熔断、连续 5 次错误或鉴权 401/403 立即熔断停派。
- **实时进度**：主通道 `GET /api/ai/batches/{id}/events`（SSE），备用 `GET /api/ai/batches/{id}` 轮询，支持随时取消并保留已完成条目。

### 1.5 AI 标签与手工标签隔离机制

- AI 建议标签写入独立暂存表 `entry_ai_tag_suggestions`（不污染全局 `tags` 表）；AI 摘要写入 `entry_ai_metadata.summary`（不覆写手工 `entries.note`）。
- 负反馈记忆：被用户拒绝的建议标签置为 `rejected`，重扫/重跑绝不重复推送。
- 仅在用户采纳或显式开启高置信自动应用（默认关闭）时关联至 `entry_tags`，并记录 `batch_id` 支持一键精准回滚。

---

## 二、50,000 ~ 100,000 文件规模性能演进清单

| 阶段 | 已落地 / 规划项 | 预期收益（10 万文件） |
| :--- | :--- | :--- |
| 已实现 | WAL、单事务批量打标、按 500 行读取标签、保留标签来源、重复候选 CTE | 降低重复查询和写入 |
| v1.1 扫描 | 单遍目录枚举、已知普通文件修改事件局部更新、未变条目跳过 FTS 重写、搜索使用独立 WAL 快照 | 文件新增、删除、重命名、折叠工程内容变化等仍做完整核对 |
| v1.1 搜索 | FTS5 trigram、相邻汉字双字索引、名称 NOCASE 索引、摘要匹配、合集只统计数量 | 常见词和少量命中走不同排序策略 |
| 后续研究 | 更低开销的高频词检索、智能合集计数缓存、跨盘惰性指纹 | 保留同大小且修改时间不变的改写检测后再考虑替换全量指纹读取 |
