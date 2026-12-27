# AGENTS.md — 拾序 · Findex 项目记忆与开发约定

> 更新日期：2026-12-27（本文对应 `v2.0.0`）
> 本文件供跨端/跨会话 Agent（反重力客户端、T3 Code 等）快速接续上下文，记录架构决策、硬约束、已验证避坑经验与阶段进度。

---

## 1. 设计底线（不可突破）

1. **零侵入保证**：索引、分类、搜索、快览、体检功能严禁移动、重命名或修改用户原始文件。
2. **安全访问边界**：
   - 所有本地文件读取、缩略图生成、预览与外部打开/定位必须经过 `ensure_entry_safe_path` 校验归属已挂载目录。
   - 本地服务仅监听回环地址，由 `LocalAccessMiddleware`（`backend/app/local_access.py`）强制同源隔离，写操作需同源 `Origin` 或 `Sec-Fetch-Site: same-origin`。
3. **测试与构建护航**：提交 PR 前必须确认 `backend/.venv/Scripts/pytest.exe -q` 全绿与 `frontend` 下 `npm run build`（`tsc -b && vite build`）通过，且涉及交互改动须在隔离临时数据库与目录上做无头端到端实测（严禁污染本机真实索引与用户资料）。

---

## 2. 当前阶段与已交付成果（截至 v2.0.0）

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
| **PR #14 / v1.0.0** | **Findex MCP Agent 零侵入操作台**：零依赖标准 JSON-RPC 2.0 over stdio MCP Server（`Findex.exe --mcp` / `python -m app.mcp_server`）、19 个 L1/L2/L3 分级安全工具、桌面端回环 Token + SSE 实时联动、L3 人类审批提案箱（字段级冲突保护 + 文件身份校验 + 一键回滚）、前端三 Tab 操作台与一键复制客户端配置、200 文件基准测试靶场生成器（`scripts/create_mcp_benchmark_vault.py`） |
| **PR #15 / v1.1.0** | **云端 API 智能整理 + Windows 托盘常驻 + 10 万级中文检索加速**：DeepSeek / OpenAI / 自定义兼容 API 摘要与自动打标、目录级隐私授权与脱敏预览、密钥加密、缓存复用与整批撤销；Windows 托盘常驻、单例防多开、可选登录自启；汉字双字（Bigram）索引与高频/低频查询自适应加速 |
| **PR #16 / v1.2.0** | **本机正文检索、常用搜索与跨页批量整理**：按目录显式开启本机正文摘录（TXT/MD/CSV/TSV/DOCX/XLSX/PPTX/PDF），支持 `正文:` / `文件名:` / `标签:` / `备注:` / `摘要:` 字段语法与片段高亮；侧栏保存常用搜索；跨页全选匹配项（最多 5,000 项）与冲突校验的批量备注预览及 60 秒撤销 |
| **PR #17 / v1.3.0** | **标签库管理与档案清单 CSV 导出**：标签新建/改名/改色/合并/删空及受影响合集/常用搜索预览、自动打标路由跟随改名合并、冲突保护 60 秒撤销；隐私默认关闭敏感字段的 UTF-8 CSV 档案清单导出（最高 10 万条） |
| **PR #18 / v1.4.0** | **快览直达命中高亮与表格文本预览**：正文/关键词命中后按空格直接定位至文本/CSV/TSV/Office 首个匹配并支持 `Ctrl+F` 跳转；统一 UTF-8/GB18030/UTF-16/UTF-32 编码解码；CSV/TSV 表格与原文切换只读预览 |
| **PR #19 / v1.5.0** | **空间分析（只读索引洞察）**：基于单一 SQLite 一致性快照零盘扫描生成占用报告，支持按空间/数量切换与 6 维交互图表（分类、挂载目录、体积分段、Top 12 扩展名、Top 10 一级目录、12 个月趋势与冷热分层），点击图表直达工作台对应筛选视图 |
| **PR #20 / v1.6.0** | **整理记录备份与迁移（`.findexpack`）**：支持按目录导出/恢复星标、备注、标签记录包与挂载目录间直接迁移；恢复前预览匹配/变化/冲突项、保留目标已有备注、支持字段级选择与 60 秒撤销 |
| **PR #21 / v1.7.0** | **失联档案查找与安全标记找回**：从空间分析或目录菜单浏览完整同步后失联的档案，按大小/快速指纹（>64 KiB 同时核对修改时间）列出已启用目录中的候选副本；由用户手动选定并只读核验后补充星标/标签/备注，不自动选副本，保留旧记录并支持 60 秒撤销 |
| **v1.8.0** | **挂载目录层级浏览与子目录精准钻取**。按占用排列匹配的直接子目录，支持面包屑和含子目录/仅当前层切换。空间分析一级目录及根目录、常用搜索、跨页整理、CSV 清单和镜像预览共用目录范围。 |
| **v1.9.0** | **自定义本地自动打标规则**。标签侧栏配置挂载范围、层级、分类、扩展名、文件名与相对路径、大小和文件/工程条件。只读试跑、存量补标与 60 秒撤销、扫描自动补标、标签合并与撤销联动。 |
| **v2.0.0** | **版本家族、全局命令面板与 MCP 2.0**。按文件名主干与扩展名归组，跨挂载目录显示时间线，支持文本、表格和 Office 只读行级对比、可撤销版本标记。Ctrl / Cmd + K 直达视图、工具、目录、合集、标签、常用搜索与档案快览。新增两个 L1 只读工具。 |

- **当前验证基线**。25 个后端测试模块，Windows **360 passed, 1 skipped**（目录符号链接权限，另有 Starlette TestClient 弃用提示）。目录联接逃逸拦截测试通过。前端生产构建零告警、零报错，主包 485.63 kB。隔离 Chrome 在 1360px 与 390px 通过版本归组、连拍排除、文本和 Word 对比、交换顺序、变化筛选、一键标记与撤销、命令与文件跳转、快览和主题切换。8 个测试文件和 3 个目录修改时间不变。
- **打包状态**。本机 `dist/Findex.exe` 与 `dist/Findex-v2.0.0-Windows.zip` 已更新。临时目录独立验证 HTML / API 200、托盘后台启动与二次唤起、MCP 自检 2.0.0 / 21 工具及 stdio 调用。用 v1.7.0、v1.8.0、v1.9.0 历史代码生成的隔离样本库升级通过，保留星标、标签、备注及旧规则。ZIP 清单仅 EXE、使用说明、LICENSE，CRC 和解压自检通过。未发布 GitHub Release。
- **下一阶段路线（Roadmap）**：
  - [x] 系统托盘常驻、单例防多开与可选开机自启（v1.1.0 已交付）
  - [x] 内置可插拔 AI 智能摘要与自动打标（v1.1.0 已交付，默认云端 OpenAI/DeepSeek 兼容 API，支持自定义地址）
  - [ ] 发布 GitHub Release `v2.0.0`（已发布至 `v1.7.0`，新版本待确认后对外发版）
  - [ ] X 账号 `@mofangEnthusias` 分屏视频发版宣传 + 5 大模型驱动 Findex MCP 性价比横评（评测工具与 24 秒三版视频已就绪，待真实云模型 API 实测）

---

## 3. 核心架构与关键文件

### 后端（`backend/`）
- `desktop.py` / `app/desktop_shell.py`：Windows 原生桌面窗口启动器（`pywebview` + Edge WebView2、DPI 感知、端口优先 `8765` 自动回退、托盘常驻、单例防多开、可选登录自启、`--smoke-test` 自检模式）。
- `app/config.py`：冻结/源码双模式路径解析（`IS_FROZEN` / `BUNDLE_DIR` / `FRONTEND_DIST_DIR` / `DATA_DIR`）、默认忽略目录、27 项全盘降噪黑名单（`WHOLE_DRIVE_IGNORE_DIRS`）、敏感目录黑名单（`SENSITIVE_USER_IGNORE_DIRS`）。
- `app/db.py` / `app/han_search.py`：SQLite Schema、幂等列迁移、`read_snapshot()` WAL 只读快照、`entries_fts`（FTS5 `trigram` 外部内容表 + 3 条原子同步触发器）、汉字双字（Bigram）索引、复合索引、筛选/搜索/智能合集查询构建器、批量操作撤销。
- `app/ai/`（`extractor.py` / `providers.py` / `routes.py` / `schema.py` / `service.py`）：云端 OpenAI / DeepSeek / 自定义兼容 API 智能摘要与自动打标、目录授权与脱敏、DPAPI/加密存储、用量预估、缓存复用与整批撤销。
- `app/content_search.py` / `app/document_jobs.py` / `app/search_tools.py`：本机正文摘录后台索引、字段限定检索语法、片段提取与常用搜索管理。
- `app/version_families.py` 从同一 WAL 只读快照归组及加载时间线。仅对比时用 `ensure_entry_safe_path` 校验后读取快览，每侧最多 400 行。版本标记在 `_batch_write` 的 annotations 事务中复核家族及客户端预期，复用 `write_annotations` 追加星标、标签并推送 SSE，空操作保留上次有效撤销。
- `app/auto_tag_rules.py` 的 `_query` 复用 `Database.entry_query`，以相对路径进行子串匹配。预览在单个只读快照中完成，手动补标在写事务中重新匹配并校验预览版本。全量扫描和 `scanner.refresh_modified` 均在入库事务内补标，部分扫描只处理已见路径。
- `app/folder_browser.py` 与 `Database.entry_query` 共用活跃条目条件。`GET /api/mounts/{mount_id}/folders` 和同路径 POST 在同一 WAL 快照内查挂载信息、筛选条件与目录汇总。前端用 POST 避免将搜索正文和长路径放进 URL。
- `app/tag_library.py` / `app/inventory.py` / `app/text_preview.py` / `app/space_report.py` / `app/annotation_transfer.py` / `app/missing_records.py`：标签库管理（含自动标签路由跟随与撤销）、隐私可控 CSV 档案清单、文本/CSV 只读预览与多编码解码、单快照空间分析报告、`.findexpack` 备份迁移与失联档案标记找回。
- `app/discovery.py` / `app/scan_jobs.py` / `app/scanner.py` / `app/watcher.py`：本机资料探测、异步批量扫描（可取消）、零侵入增量只读扫描与工程折叠、`realtime` / `interval` / `manual` 三模式调度。
- `app/office_preview.py` / `app/excel_formats.py` / `app/zip_preview.py` / `app/pinyin.py` / `app/batch_undo.py` / `app/actions.py` / `app/local_access.py`：只读快览、拼音检索、60 秒批量撤销（含星标/标签/备注）与安全本地动作。
- `app/agent_service.py` / `app/mcp_server.py` / `app/runtime_state.py`：21 个 L1/L2/L3 MCP 工具（含 `findex_get_version_families` 与 `findex_list_auto_tag_rules`）、安全只读内容摘录、零依赖 stdio MCP 服务、回环 `runtime.json` 发现与 SSE `AgentEventHub`（契约见 `docs/MCP_ARCHITECTURE.md`）。

### 前端（`frontend/src/`）
- `App.tsx` / `api.ts` / `types.ts` / `useEntries.ts` / `hooks/useAgentEvents.ts`：工作台主控、SSE 实时同步与防抖刷新、后台任务轮询、全局快捷键。
- `components/VersionFamiliesView.tsx` 与 `components/CommandPalette.tsx` 均按需加载。版本视图与普通档案列表互斥。Ctrl / Cmd + K 打开命令面板，/ 聚焦普通搜索。命令面板复用本地导航与收藏数据，档案搜索防抖并取消过期请求，最多显示 6 条。跳转时等待全局搜索页就绪再打开快览。
- `components/AutoTagRulesModal.tsx` 按需加载。单条及全部启用规则运行前展示预览，按档案与标签组合去重，复用主界面撤销条。
- `components/FolderBrowser.tsx` 按需加载。挂载导航的 `folder` / `folderRecursive` 经 `entryScope` 序列化，`components/searchState.ts` 还原。旧常用搜索默认从根目录递归查看。
- 核心组件（大型弹窗与分析视图均按 `React.lazy` 拆包以保持主包 < 500 KB）：`AgentWorkbenchModal.tsx`、`AssistantModal.tsx`、`SpaceReport.tsx`、`TransferModal.tsx`、`MissingModal.tsx`、`SearchTools.tsx`、`TagLibrary.tsx`、`InventoryModal.tsx`、`TextPreview.tsx`、`OfficePreview.tsx`、`ZipPreview.tsx`、`DiscoveryModal.tsx`、`CollectionModal.tsx`、`HealthView.tsx`、`EntryFilters.tsx`。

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
7. **测试与快照一致性细节**：
   - `TestClient` 测试必须使用 `base_url="http://127.0.0.1:8765"`（写请求同时带同源 `Origin`），否则会被 `LocalAccessMiddleware` 拦截返回 403。
   - 只读聚合报表（如 `space_report.py`）和迁移/找回预览须统一走 `db.read_snapshot()`，确保多条 SQL 读同一 WAL 快照且不阻塞后台扫描。
   - 失联档案与 `.findexpack` 恢复中，>64 KiB 文件以 `size + quick_hash + mtime` 核验并显式向用户说明首尾指纹局限，绝不在多副本场景自动猜测写入。
   - `auto_tag_rules.tag_id` 限制删除。标签合并时先重定向规则再删除源标签，冲突快照须包含规则配置，排除扫描统计。停用规则仍占用目标标签。批量撤销仅撤销手动运行的关联，扫描时可能再次命中。
   - 子目录必须绑定挂载 ID，按规范化后的 `folder + "/"` 做字面前缀匹配。根目录 `folder=""` 且 `folder_recursive=false` 时仅取不含斜杠的条目。折叠工程计为单条档案。子目录卡片始终统计匹配的后代，切换层级仅影响列表和操作范围。

---

## 5. 常用开发与发布命令

```powershell
# 后端全量测试（从仓库根目录执行，使用临时数据目录）
$previousDataDir = $env:FINDEX_DATA_DIR
$env:FINDEX_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("findex-tests-" + [guid]::NewGuid())
Push-Location backend
try { .\.venv\Scripts\pytest.exe -q } finally {
    Pop-Location
    $env:FINDEX_DATA_DIR = $previousDataDir
}

# 前端类型检查与生产构建
npm --prefix frontend run build

# 回到仓库根目录，使用带 Playwright 的后端环境和本机 Chrome 实测目录导航
.\backend\.venv\Scripts\python.exe .\scripts\check_folder_browser.py
.\backend\.venv\Scripts\python.exe .\scripts\check_auto_tag_rules.py
.\backend\.venv\Scripts\python.exe .\scripts\check_v2_release.py

# Windows 一键启动网页版
.\start.ps1

# 打包 Windows 单文件独立便携 EXE（产物：dist\Findex.exe）
.\packaging\build_exe.ps1

# 使用隔离数据目录自检。独立验收时将 EXE 复制到仓库外并改用该路径。
$previousDataDir = $env:FINDEX_DATA_DIR
$env:FINDEX_DATA_DIR = Join-Path ([IO.Path]::GetTempPath()) ("findex-smoke-" + [guid]::NewGuid())
try {
    .\dist\Findex.exe --smoke-test | Out-Host
    .\dist\Findex.exe --mcp --self-test | Out-Host
} finally { $env:FINDEX_DATA_DIR = $previousDataDir }
```
