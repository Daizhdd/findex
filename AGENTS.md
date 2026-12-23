# AGENTS.md — 拾序 · Findex 项目记忆与开发约定

> 更新日期：2026-12-23（当前主分支版本：`v1.0.0`）
> 本文件供跨端/跨会话 Agent（反重力客户端、T3 Code 等）快速接续上下文，记录架构决策、硬约束、已验证避坑经验与阶段进度。

---

## 1. 设计底线（不可突破）

1. **零侵入保证**：索引、分类、搜索、快览、体检功能严禁移动、重命名或修改用户原始文件。
2. **安全访问边界**：
   - 所有本地文件读取、缩略图生成、预览与外部打开/定位必须经过 `ensure_entry_safe_path` 校验归属已挂载目录。
   - 本地服务仅监听回环地址，由 `LocalAccessMiddleware`（`backend/app/local_access.py`）强制同源隔离，写操作需同源 `Origin` 或 `Sec-Fetch-Site: same-origin`。
3. **测试与构建护航**：提交 PR 前必须确认 `backend/.venv/Scripts/pytest.exe -q` 全绿与 `frontend` 下 `npm run build`（`tsc -b && vite build`）通过，且涉及交互改动须在隔离临时数据库与目录上做无头端到端实测（严禁污染本机真实索引与用户资料）。

---

## 2. 当前阶段与已交付成果（截至 v0.3.0）

| 版本 / PR | 核心交付 |
| :--- | :--- |
| **PR #3** | Office 只读快览（`.docx/.xlsx/.pptx`、跨页 `Ctrl+F`、Excel 易读/原始值切换）、60 秒批量撤销（`Ctrl+Z`）与覆盖确认、多路径粘贴检索、无损体检筛选对照与 CSV 导出 |
| **PR #4** | 高级多维组合筛选（扩展名 / 大小 / 修改日期 / 标签 / 备注）及筛选结果全范围镜像导出 |
| **PR #6** | ZIP 压缩包只读目录快览（层级浏览、跨目录搜索跳转高亮、旧版中文 GBK 兼容） |
| **PR #7** | 智能合集可视化编辑器（新建 / 编辑 / 复制副本、实时 8 项样例预览、完整规则表单与保存后保留搜索刷新） |
| **PR #8 / v0.2.0** | Windows 单文件独立便携桌面版 `Findex.exe`（Edge WebView2 原生窗口、便携 `data/` 目录、一键打包脚本） |
| **PR #9** | 中英文 `README.md` / `README_EN.md` 结构化重构与 GitHub Topics 完善 |
| **PR #10** | 「一键收纳本机资料」向导（自动探测常用个人目录与非系统固定数据盘、父子重叠检测、27 项全盘降噪与敏感目录黑名单）、后台异步批量扫描引擎与顶部实时进度条（支持安全取消） |
| **PR #11 / v0.3.0** | SQLite FTS5 Trigram 全文检索加速（含 3 条触发器自动同步与 5 条复合覆盖索引、旧库自动重建）+ 挂载目录三模式同步开关（`realtime` / `interval` / `manual`，数据盘默认每 30 分钟定时同步） |
| **v1.0.0** | **Findex MCP Agent 零侵入操作台**：零依赖标准 JSON-RPC 2.0 over stdio MCP Server（`Findex.exe --mcp` / `python -m app.mcp_server`）、19 个 L1/L2/L3 分级安全工具、桌面端回环 Token + SSE 实时联动、L3 人类审批提案箱（字段级冲突保护 + 文件身份校验 + 一键回滚）、前端三 Tab 操作台与一键复制客户端配置、200 文件基准测试靶场生成器（`scripts/create_mcp_benchmark_vault.py`） |

- **当前验证基线**：14 个后端测试模块，**238 passed, 1 skipped**；前端 `tsc -b && vite build` 零报错；独立单文件 `Findex.exe`（25.53 MB）已通过脱离源码目录 `--smoke-test`、真机原生窗口 SSE 实时联动与 `--mcp` 管道端到端实测。
- **下一阶段路线（Roadmap）**：
  - [ ] X 账号 `@mofangEnthusias` 分屏视频发版宣传 + 5 大模型驱动 Findex MCP 性价比横评
  - [ ] 系统托盘常驻、单例防多开与可选开机自启
  - [ ] 内置可插拔 AI 智能摘要与自动打标（本地 Ollama / OpenAI 兼容接口，设计蓝图见 `docs/AI_ARCHITECTURE.md`）

---

## 3. 核心架构与关键文件

### 后端（`backend/`）
- `desktop.py`：Windows 原生桌面窗口启动器（`pywebview` + Edge WebView2、DPI 感知、端口优先 `8765` 自动回退、`--smoke-test` 自检模式）。
- `app/config.py`：冻结/源码双模式路径解析（`IS_FROZEN` / `BUNDLE_DIR` / `FRONTEND_DIST_DIR` / `DATA_DIR`）、默认忽略目录、27 项全盘降噪黑名单（`WHOLE_DRIVE_IGNORE_DIRS`）、敏感目录黑名单（`SENSITIVE_USER_IGNORE_DIRS`）。
- `app/db.py`：SQLite Schema、幂等列迁移、`entries_fts`（FTS5 `trigram` 外部内容表 + 3 条原子同步触发器）、复合索引、筛选/搜索/智能合集查询构建器、批量操作撤销。
- `app/discovery.py`：本机常用个人目录（Windows 优先读 `User Shell Folders`）与非系统固定数据盘探测，输出 `ready / mounted / covered / contains_mounted` 重叠分析。
- `app/scan_jobs.py`：单任务串行后台异步收纳管理器（同批次父子去重、实时进度快照、可取消中断、409 并发互斥、应用退出优雅停机）。
- `app/scanner.py`：零侵入只读扫描器、工程折叠、可选 `progress_cb` 节流回调与 `cancel_event` 安全取消（`ScanCancelledError`）、分段 SHA-256 查重。
- `app/watcher.py`：支持 `realtime`（Watchdog 实时监听）、`interval`（后台周期增量同步）、`manual`（仅手动触发）三模式调度。
- `app/office_preview.py` / `app/excel_formats.py` / `app/zip_preview.py` / `app/pinyin.py` / `app/batch_undo.py` / `app/actions.py` / `app/local_access.py`：只读快览、拼音检索、撤销（含星标/标签/备注）与安全本地动作。
- `app/agent_service.py` / `app/mcp_server.py` / `app/runtime_state.py`：19 个 L1/L2/L3 MCP 工具、安全只读内容摘录、零依赖 stdio MCP 服务、回环 `runtime.json` 发现与 SSE `AgentEventHub`（契约见 `docs/MCP_ARCHITECTURE.md`）。

### 前端（`frontend/src/`）
- `App.tsx` / `api.ts` / `types.ts` / `useEntries.ts` / `hooks/useAgentEvents.ts`：工作台主控、SSE 实时同步与防抖刷新、后台任务轮询、全局快捷键。
- 核心新组件：`AgentWorkbenchModal.tsx`、`AgentProposalCard.tsx`、`DiscoveryModal.tsx`、`ScanJobBanner.tsx`、`MountSyncModeControl.tsx`、`CollectionModal.tsx`、`CollectionRulesEditor.tsx`、`collectionRulesModel.ts`、`OfficePreview.tsx`、`ZipPreview.tsx`、`HealthDuplicates.tsx`、`EntryFilters.tsx`。

### 桌面打包（`packaging/`）
- `packaging/build_exe.ps1`：一键构建前端、生成 `findex.ico`、调用 PyInstaller 输出单文件便携 `dist/Findex.exe`。
- `packaging/make_icon.py`：基于 Pillow 渲染多尺寸（16–256px）品牌 `.ico`。
- `packaging/requirements-desktop.txt`：独立于运行依赖的打包依赖（`pyinstaller`、`pywebview`）。

---

## 4. 已实测避坑经验（重要）

1. **PyInstaller `--noconsole` 与 Uvicorn**：
   - 无控制台模式下 `sys.stdout`/`sys.stderr` 为 `None`，Uvicorn 必须配置 `log_config=None, access_log=False`，否则默认日志格式化器调用 `isatty()` 崩溃。
   - `actions.py` 中所有 Windows PowerShell 子进程（系统文件夹选择、快捷方式批量创建）必须加 `creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)`，防止桌面版闪黑窗。
2. **PyInstaller `--onefile` 与 `pywebview`**：
   - 打包命令必须包含 `--collect-all webview`、`--collect-all pythonnet`、`--collect-all clr_loader`。
   - `webview.settings["ALLOW_DOWNLOADS"] = True` 必须开启（否则体检 CSV 导出无法下载）；`storage_path` 指向便携 `DATA_DIR / "webview"` 且 `private_mode=False` 以持久化主题/视图偏好。
   - `--onefile` 运行时会产生父（bootloader）+ 子（真实窗口）两个 `Findex.exe` 进程，自动化窗口测试须定位带 `MainWindowTitle` 的子进程。
3. **Windows 端口绑定**：
   - 优先绑定 `127.0.0.1:8765` 时，Windows 下必须使用 `SO_EXCLUSIVEADDRUSE`（不能用 `SO_REUSEADDR`，否则可能与已有监听进程抢绑同端口），失败时回退到端口 `0` 由系统分配空闲回环端口。
4. **测试 monkeypatch 契约保护**：
   - `tests/test_local_access.py` 会 `monkeypatch` `app.main.BASE_DIR`，因此 `main.py` 必须保留 `dist_dir = FRONTEND_DIST_DIR if IS_FROZEN else BASE_DIR.parent / "frontend" / "dist"`。
   - `tests/test_scan_reliability.py` 会将 `scanner._scan_locked` 替换为 3 参函数 `(db, mount, background)`，因此 `scan_mount` 仅在传入 `progress_cb` 或 `cancel_event` 时才透传这两个关键字参数。
5. **SQLite FTS5 Trigram 细节**：
   - 外部内容虚拟表与 `CREATE TRIGGER ... BEGIN ...; END` 不能在 `BEGIN IMMEDIATE` 中用 `executescript()`，也不能按 `";\n"` 拆分，必须以显式语句元组 `FTS5_STATEMENTS` 逐条执行。
   - `idx_entries_active_*` 依赖迁移新增列 `missing_since`，必须在 `ALTER TABLE` 迁移之后创建。
   - `trigram` 仅加速 ≥3 字符的检索词（用双引号转义防语法注入）；1–2 字符超短词自动回退精确 `LIKE`。
6. **MCP 单文件打包与安全边界细节**：
   - `desktop.py` 必须在 `--mcp` 分流之后再 `from app.main import create_app`（保留 `from app.config import DATA_DIR, FRONTEND_DIST_DIR` 在顶层兼容 `test_desktop.py`），避免 `--mcp --db` 启动时误创建默认库；`build_exe.ps1` 须显式加 `--hidden-import app.mcp_server / app.agent_service / app.runtime_state`。
   - `runtime.json` 必须纳入 `scanner.is_index_artifact` 排除并限制权限（Windows `icacls` 仅授予当前用户 `(F)` 完全控制，切忌只给 `(R,W)` 否则 `os.replace` / 退出删除会触发 `WinError 5`），内部回环 Token 仅在 `/api/agent/mcp-call` 放行，客户端须校验纯回环 URL 并禁用系统代理与 3xx 重定向。
   - MCP 写操作须带 `request_id` 持久化幂等；遇到超时/5xx 严禁静默降级重放本地 DB，仅只读工具或明确 `ConnectionRefusedError` 可安全降级。
   - L3 提案箱须校验文件身份 + 字段级前后快照，回滚时绝不覆盖后续人工修改的无关字段或已修改字段。

---

## 5. 常用开发与发布命令

```powershell
# 后端全量测试
cd backend; .\.venv\Scripts\pytest.exe -q

# 前端类型检查与生产构建
cd frontend; npm run build

# Windows 一键启动网页版
.\start.ps1

# 打包 Windows 单文件独立便携 EXE（产物：dist\Findex.exe）
.\packaging\build_exe.ps1

# 独立验证打包成品（脱离源码目录烟雾测试）
.\dist\Findex.exe --smoke-test
```
