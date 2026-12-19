# 拾序 · Findex Roadmap #3 架构蓝图：可插拔 AI 智能摘要与自动打标 + 10 万级性能演进

> 本架构方案由多模型协同推演产出（零外部中间件、严守 Zero-Intrusion 零侵入与本地隐私底线）。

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
| **已在本迭代落地** | WAL PRAGMA 调优（`synchronous=NORMAL`/`cache_size`/`temp_store=MEMORY`）、`ensure_auto_tags_bulk` 单事务批量打标、增量 `quick_hash` 复用、`_attach_tags` 500 分块、`set_entry_tags` 差量更新保来源 | 自动打标 30k 文件从 60~300s 降至 ~50ms；增量重扫免去重复 6.4GB 读盘 |
| **下一阶段（P1）** | 单遍 `os.scandir` + 仅对重复 `size` 惰性哈希 + Watchdog 单文件事件级增量同步 + 线程本地读写连接分离 | 增量重扫 <1.5s，单文件变动同步 <50ms，扫描期间 UI 读写零阻塞 |
| **下一阶段（P2）** | SQLite FTS5（`trigram` + 中文 2-gram 补偿列）+ `COLLATE NOCASE` 索引 + `get_duplicate_candidates` CTE 单查询 + 智能合集计数版本缓存 | 全文/摘要/拼音搜索 <20ms，查重聚合 <15ms |
