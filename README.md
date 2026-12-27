<div align="center">

# 拾序 · Findex

**零侵入本地文件智能索引中心 · AI Agent 的本地文件安全操作台（MCP）**

*把资料留在原来的文件夹里，用搜索、标签、智能合集或任意 AI Agent（MCP）安全整理它们。索引与 Agent 均不会移动、重命名或删除原文件。*

<p>
  <strong>简体中文</strong> · <a href="./README_EN.md">English</a>
</p>

<p>
  <a href="https://github.com/Daizhdd/findex/releases/latest"><strong>下载 Windows 便携版 (Findex.exe)</strong></a>
  · <a href="#ai-agent-零侵入操作台mcp">MCP 操作台</a>
  · <a href="#核心特性">核心特性</a>
  · <a href="#快速开始">快速开始</a>
  · <a href="#常用快捷键">快捷键</a>
  · <a href="#技术架构">技术架构</a>
  · <a href="#roadmap">Roadmap</a>
</p>

<p>
  <a href="https://github.com/Daizhdd/findex/releases/latest">
    <img src="https://img.shields.io/github/v/release/Daizhdd/findex?style=flat-square&label=Release&color=B74B28" alt="Latest Release" />
  </a>
  <a href="https://github.com/Daizhdd/findex/actions/workflows/checks.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/Daizhdd/findex/checks.yml?branch=main&style=flat-square&label=CI" alt="CI Status" />
  </a>
  <img src="https://img.shields.io/badge/MCP-19%20Tools%20%28stdio%29-7C3AED?style=flat-square" alt="MCP 19 Tools" />
  <img src="https://img.shields.io/badge/Python-3.11+-2B6294?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-2D7554?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19%20%2B%20Tailwind%20v4-C5522D?style=flat-square&logo=react&logoColor=white" alt="React 19" />
  <img src="https://img.shields.io/badge/SQLite-FTS5%20Index-5A564D?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite FTS5" />
  <img src="https://img.shields.io/badge/License-MIT-B27816?style=flat-square" alt="MIT License" />
</p>

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/screenshots/hero-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="./docs/screenshots/hero-light.png" />
  <img alt="拾序 Findex 主界面预览" src="./docs/screenshots/hero-light.png" width="100%" />
</picture>

<sub>截图使用演示数据：<a href="./docs/screenshots/hero-light.png">浅色工作台</a> · <a href="./docs/screenshots/hero-dark.png">深色工作台</a></sub>

</div>

---

## v1.8.0 按挂载目录逐层浏览

在侧栏选择挂载目录，点击子目录卡片进入下一层。点击路径上的任一级可返回，左侧硬盘图标可直达根目录。卡片按占用从大到小排列，显示该分支中符合搜索和筛选条件的档案数与总大小。

- **含子目录** 默认列出整个分支。切换到 **仅当前层** 后，列表只显示直属文件和折叠工程，子目录卡片仍可进入。目录来自本机索引的只读快照，空目录、失联档案和没有匹配项的分支不显示。浏览不会触发扫描。
- **常用搜索** 会记住路径和层级模式。跨页全选、批量整理、CSV 清单及镜像预览都沿用当前范围。例如进入 `docs` 后，`docs-2026` 中的文件不会被选中。
- 在 **空间分析 → 一级目录占用 Top 10** 中点击目录可查看整个分支，点击 **（根目录）** 只查看挂载根目录直属档案。

## v1.7 失联档案与标记找回

打开 **空间分析 → 查看失联档案**，或从单个挂载目录的管理菜单进入。完整同步后不再收录的档案会列在这里，可能是移动、改名或忽略规则变化造成的。可以按目录、旧路径、备注、标签筛选，复制旧路径，查看原来的星标和备注。

1. 同步新旧目录，在失联档案里点「查看记录」。拾序从已启用的挂载目录中列出大小和快速指纹相符的候选文件。空文件和折叠工程不推断副本。
2. 核对新旧路径并点「核对并补充」。超过 64 KiB 的文件还需修改时间相同，首尾指纹不能保证中间字节相同。拾序只读核验用户选中的目标，不自动选择副本。
3. 确认后只补充目标缺少的星标、标签和备注。保留原失联记录和目标已有备注，60 秒内可撤销最近一批。此操作不能找回已经删除的文件内容。

失联超过 30 天且没有星标、备注或非扫描自动标签的条目会在后续完整同步时清理。移除挂载会清除该目录的全部索引记录，请先备份。若原磁盘整体离线导致同步失败，旧索引会保留，可从「备份与迁移」导出记录。

## v1.6 备份与迁移

换电脑或移动资料目录前，打开侧栏 **备份与迁移**，勾选星标、备注和已关联标签，下载 `.findexpack`。在新电脑上挂载并同步对应目录，选择 **从备份恢复**，核对预览后确认。新旧目录都已挂载时可选 **目录间迁移**，无需另存记录包。原始文件需要自行复制，拾序只迁移整理信息。

- 记录包是明文文件，含相对路径、索引特征和所选字段。请只导入可信来源的包。每次最多 10,000 条、16 MiB。支持导出失联档案保留的记录。排除自动扫描规则标签、AI 摘要、正文索引、API 密钥和服务配置。已采纳的 AI 和 Agent 标签按普通关联恢复。
- 请先同步目标。仅匹配同一相对路径，非空文件核对大小和索引快速指纹，超过 64 KiB 另核对修改时间。空文件核对修改时间，折叠工程核对类型、文件数、大小、修改时间。全程只读索引特征，不做原件逐字节校验。文件改名、目录层级变化或特征不一致时会跳过。
- 恢复只补充缺少的内容，保留已有备注与同名标签颜色。预览有效期 5 分钟，记录包或目标索引相关记录变动后需重试。60 秒内可按 Ctrl + Z 撤销最近一次批量操作，之后编辑过的条目会保留。

## v1.5 空间分析（只读索引洞察）

从侧栏点击 **空间分析**，直接基于本地 SQLite 索引的单一一致性快照生成可视化占用报告，全程零磁盘扫描、不移动或触碰任何原始文件：

- **双维度自由切换**：一键在「按占用空间」与「按档案数量」之间切换，全局概览卡片展示活跃档案总数（细分单文件与折叠工程）、≥100 MB 大档案、尚未打标签与星标收藏占比；如存在离线/失联档案也会清晰提示受保护的批注条目数。
- **六维交互下钻**：覆盖 **分类堆叠比例条**、**挂载目录占用**、**6 档体积分段**、**主要扩展名 Top 12**、**一级目录占用 Top 10**、**近 12 个月修改趋势柱状图** 与 **修改时间冷热分层**。点击任意图表或指标卡片即可带着精确筛选条件和排序直达对应档案列表。

## v1.4 从匹配结果直达快览

用 `正文:验收` 找到档案后，按空格打开快览。文本、CSV/TSV 和 Office 会在可预览内容中定位首个匹配，PDF 会在阅读器上方显示索引片段。用 Ctrl + F 查找，Enter / Shift + Enter 依次跳到下一个或上一个匹配。

- 文本优先识别 UTF-8，再尝试 GB18030，同时支持带 BOM 的 UTF-16 和 UTF-32。显示匹配行号，支持换行和复制预览原文。
- CSV 和 TSV 可以切换表格与原文，保留前导零、多行字段、转义引号，公式只作文字展示。表格最多展示 300 行、40 列、6,000 个有效单元格，文本读取上限为前 64 KiB。

## v1.3 标签管理和档案清单

- 从侧栏「标签」旁的编辑按钮进入标签管理。支持新建、改名、调整颜色、合并和删除空标签。预览会列出受影响的文件关联、智能合集和常用搜索范围。确认后 60 秒内可撤销最近一次修改、合并或删除，相关记录另有变动时保留后续修改。
- 合并会去重，保留手工关联。改名和合并会同步更新智能合集中的标签规则，常用搜索的标签范围会跟随合并。内置自动打标规则会记住改名和合并结果。搜索词中的文字和历史提案不自动改写。
- 从排序控件旁的「导出清单」下载 Excel 可读的 UTF-8 CSV。可以导出全部匹配结果（最多 10 万条）或仅选中项（最多 5,000 条），单次不超过 64 MiB。默认包含文件名、挂载目录名、相对路径、类型、扩展名、大小、修改时间、星标和标签。完整路径、备注、智能摘要需额外勾选。导出不读取文件正文。

## v1.2 正文检索与跨页整理

忘了文件名，只记得合同里写过「延期交付」？打开 **搜索工具 → 正文索引**，为目标目录确认建立本机摘录，再搜 `正文:延期交付`。卡片、列表和详情会显示匹配片段。此功能默认关闭，不需要模型或 API 密钥。

- 支持 TXT、Markdown、CSV、TSV、DOCX、XLSX、PPTX、PDF。每份最多提取 2 万字，PDF 限前 5 页及 24 MiB 以内。图片和扫描件不做 OCR。源码模式下 PDF 需要安装 `pypdf`。
- 摘录以明文保存在本机 SQLite 库中，每个挂载目录最多 64 MiB 摘录文本。普通同步会让已变化文件的旧摘录失效，点击「更新索引」手动补齐。可以停止任务、重试跳过项或清除摘录。清除不会删除原文件，也不保证磁盘上的旧数据不可恢复。
- 使用 `正文:预算 报销` 同时匹配两个词，或用 `正文:"release notes"` 匹配完整短语。也可指定 `文件名:`、`标签:`、`备注:`、`摘要:`。综合搜索保持原来的范围。
- 点「保存搜索」记住关键词、目录或合集、筛选和排序。侧栏显示最近保存的 5 项，移除搜索不影响文件和索引。
- 多选后可以显式选择所有匹配项，最多 5,000 项。批量备注默认追加，覆盖或清空前先预览。预览后若原备注或文件身份变化，写入会被拦截。最近一批可在 60 秒内用 Ctrl + Z 撤销。

## v1.1 智能整理与 Windows 托盘

在文件详情点 **生成摘要与标签**，或多选后点 **智能整理**。第一次打开选择 DeepSeek、OpenAI 或自定义兼容 API，填写服务商密钥，为目标目录选择「允许发送摘录」或「允许发送元信息」。无需安装本地模型。

点 **预估用量**，展开文件名核对实际摘录。确认后才会调用生成接口，可能产生服务商费用。目录默认禁止分析，日常扫描和搜索无需 API。摘要可搜索，保留原备注。标签支持逐项确认、按置信度自动采纳和整批撤销。

Windows 版双击托盘图标可恢复窗口，右键可选关闭驻留或登录启动。默认关闭窗口即退出。再次打开同一数据目录的桌面版会唤起已有窗口。

[设置、隐私与撤销说明](./docs/V1_1.md) · [接口和性能设计](./docs/AI_ARCHITECTURE.md)

## 为什么做「拾序 · Findex」？

市面上大多数自动文件整理工具采用**物理移动 / 重命名**的方式——听起来很美，实际用两天往往会踩大坑：代码里的相对路径失效、剪辑 / 3D 工程素材丢失链接、绿色软件 `.exe` 与 `.dll` 被拆散无法启动、快捷方式变成死链……

**拾序 · Findex** 坚持彻底的 **Zero-Intrusion（零侵入）** 路线：

| 维度 | 传统物理移动整理器 | 拾序 · Findex（零侵入虚拟分类） |
| :--- | :--- | :--- |
| **原始文件路径** | 移动并重命名，极易破坏外部引用 | **只读索引，不移动、不重命名原文件** |
| **代码 / 创作工程** | 把内部源码、贴图、DLL 拆散刷屏 | **自动识别并折叠为独立「受保护工程单元」** |
| **多维分类能力** | 一个文件只能放进一个物理文件夹 | **多维标签 + 高级组合筛选 + 动态规则智能合集** |
| **实时同步** | 文件变动后需手动重跑 | **内置 Watchdog 监听，本机增删改自动同步** |
| **资源管理器浏览** | 强行改写原目录结构 | **先预览再导出 `.lnk` 快捷方式 / 硬链接镜像目录** |
| **运行形态** | 依赖复杂环境或常驻重型客户端 | **支持单文件便携 Windows EXE（WebView2 原生窗口）与本地 Web 双模式** |
| **AI Agent 协作** | 直接开终端扫盘烧 Token 且有误删风险 | **内置标准 MCP Server（`Findex.exe --mcp`），19 个分级安全工具 + 桌面实时联动 + 人类审批提案箱** |

---

## AI Agent 零侵入操作台（MCP）

`v1.0.0` 内置零依赖标准 **MCP（Model Context Protocol）JSON-RPC 2.0 over stdio** 服务端，单个便携 **`Findex.exe`** 同时兼任桌面工作台与 MCP Server（`Findex.exe --mcp` / `python -m app.mcp_server`），可无缝接入 **Claude Code / Cursor / T3 Code / Antigravity / Codex** 等任意支持 MCP 的客户端：

- **三级安全权限模型（绝不越权删改原文件）**：
  - **L1 只读感知（10 工具）**：毫秒 FTS5 检索、Office（`.docx/.xlsx/.pptx`）/ ZIP / 代码 / 折叠工程 `README` 只读摘录（自动截断省 90% Token、严格阻断符号链接越界与禁用目录）、SHA-256 精确查重与体检总览。
  - **L2 零侵入整理（7 工具）**：批量打标、批量写入一句话摘要备注（同步刷新中文拼音与 FTS5）、批量星标、创建/更新智能合集、无损镜像只读预览，每步写入自动记录审计日志并支持 **60 秒 `Ctrl + Z` / `findex_undo_last_batch` 一键撤销**。
  - **L3 人类审批提案箱（2 工具）**：Agent 可将成套归类、建合集与重复副本待复核方案通过 `findex_submit_organization_plan` 推送到桌面界面，用户点「一键采纳」或「驳回」；已采纳提案支持**文件身份校验 + 字段级冲突保护回滚**（绝不覆盖后续人工修改的无关字段或已修改字段）。
- **桌面端实时 SSE 联动**：桌面窗口运行中时，MCP 通过受本机权限保护的回环 Token 代理连接桌面服务（禁系统代理、禁 3xx 重定向、写操作 `request_id` 持久化幂等防重放），你在桌面窗口可**实时看到 Agent 打标、写摘要、建合集与弹出提案红点角标**；桌面关闭时无缝降级直连便携 `data/findex.db`。
- **开箱一键复制配置**：点击界面顶栏 **「Agent / MCP」** 即可直接复制 Cursor / Antigravity / Claude Code CLI / T3 Code 配置片段；附带 `scripts/create_mcp_benchmark_vault.py` 可生成 200 文件隔离测试靶场用于演示与多模型性价比横评。

```json
{
  "mcpServers": {
    "findex": {
      "command": "D:\\path\\to\\Findex.exe",
      "args": ["--mcp"]
    }
  }
}
```

---

## 核心特性

### 1. 零侵入索引、工程折叠与智能检索

- **一键收纳本机资料（不改动手动挂载）**：点击侧边栏「一键收纳本机资料」或欢迎页入口，自动探测桌面、文档、下载、图片、视频、音乐、OneDrive 及非系统数据盘；自动检测与已有挂载的重叠关系防止重复入库，内置 Windows 系统目录、缓存与 `.ssh` / `AppData` 等敏感凭据降噪规则，并在后台异步扫描（顶部实时进度条，随时可取消且保留已完成索引）。
- **FTS5 全文检索与大盘同步策略**：升级 SQLite FTS5 Trigram 全文索引与复合覆盖索引（自动同步、旧库免迁移自愈），应对十万级文件依旧毫秒级响应；每个挂载目录均支持独立切换 **实时监听 / 定时增量同步（15 分钟–6 小时） / 仅手动同步**，数据盘默认定时同步，避免整盘监听拖慢系统。
- **双视图与偏好记忆**：网格视图适合浏览缩略图，列表视图便于比较大小和修改时间；点击条目即可编辑标签、星标与备注。自动记住深浅色主题、视图与排序方式，按每次 200 项分页加载。
- **工程智能折叠**：扫描器自动识别包含 `.git`、`package.json`、`pyproject.toml`、`Cargo.toml`、`.obsidian` 等标记的目录并折叠为单一工程条目，避免成千上万个内部文件刷屏；挂载目录时可按需关闭折叠。
- **中文拼音与路径检索**：内置 4,020 字与多音词组表（零第三方依赖），支持按文件名、拼音全拼/首字母、路径、备注与标签检索。多选条目按 `Ctrl / Cmd + C` 可按显示顺序复制完整路径；将资源管理器复制出的带双引号路径清单直接粘回搜索框，即可在当前筛选范围内精准查找这批文件。

### 2. 高级组合筛选 & 动态智能合集

- **多维高级筛选**：点搜索框右侧「筛选」，可组合 **扩展名**（如 `xlsx, csv`，命中其一即可）、**文件大小上下限**、**修改日期范围**（近 7 天 / 近 30 天 / 本地日历自定义起止两天）、**标签状态**与**备注状态**。筛选可与关键词、粘贴路径和侧边栏范围叠加，切换目录时保留；移除单个条件或清空筛选会保留搜索词。
- **可视化智能合集编辑器**：在侧边栏随时**新建、编辑或复制为新合集**（修改副本不影响原合集）。规则全面覆盖分类、扩展名、文件名、路径包含、体积上下限、最近修改天数、仅文件/仅工程、仅星标、标签与备注状态，支持含逗号的完整标签名并与「无标签」自动互斥。
- **实时匹配预览与保存刷新**：编辑规则时按全部索引实时计算匹配总数，并展示最近修改的 8 项样例（明确不叠加当前搜索与临时筛选）。保存后当前列表自动刷新，同时保留已输入的搜索词与临时筛选；只保存规则，原文件位置不变。

### 3. 空格键全能 QuickLook 快览

选中任意条目按 **`Space`**（或双击）即可全屏预览，并用 **`←` / `→`** 在已加载结果中连续翻页：

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="空格键 QuickLook 实时预览" width="94%" />
</div>

- **多媒体、PDF、代码与 HTML 静态预览**：支持图片、音视频、PDF、代码与工程目录树预览。HTML 默认显示源码，也可切换到隔离的静态预览（最多 64 KiB，不运行脚本，不加载外部资源）。
- **Office 文档只读快览（`.docx` / `.xlsx` / `.pptx`）**：
  - 支持提取 Word 正文与表格、Excel 工作表、PPT 幻灯片文字，自由切换页签与复制当前页内容。只读本地文件，不运行宏或重新计算公式，不还原图片或最终排版。
  - **Excel 格式化切换**：自动识别常用日期、时间、百分比、小数、千分位与补零格式，提供「易读值 / 原始值」一键切换（公式显示缓存结果，复杂格式回退原值）；查找与复制跟随当前显示模式，定位时标出单元格地址。
  - **跨页查找**：按 `Ctrl / Cmd + F` 跨工作表或幻灯片查找文字，`Enter` / `Shift + Enter` 跳转上下匹配项，`Esc` 返回当前页。
  - **安全上限**：单文件最大 64 MiB，单个 XML 部件 ≤ 4 MiB、总计 ≤ 10 MiB，摘录约 65,536 字符（前 10 张可见工作表各 60 行 × 16 列，或前 30 张可见幻灯片）。
- **ZIP 压缩包目录快览（只读）**：
  - 无需解压即可逐层浏览包内文件夹，查看解压后大小、文件数量与加密标记；未标记编码的旧版中文文件名自动尝试按 GBK 识别。
  - 按 `Ctrl / Cmd + F` 跨目录搜索包内名称或路径（支持空格分隔多关键词），点击「所在目录」直接跳转并高亮文件；不解压、不执行也不验证包内文件内容。
  - **安全上限**：中央目录 ≤ 2 MiB，最多列出 2,000 条目、路径合计 ≤ 131,072 字符，自动跳过过深、过长或异常路径。

### 4. 批量操作撤销 & 无损体检中心

- **安全批量管理**：多选支持批量收藏、批量打标（追加 / 移除 / 覆盖）与批量镜像导出，每次最多 5,000 项、单次最多 200 个标签。覆盖或清空标签需要二次确认；所有批量收藏与打标操作均支持 **60 秒内 `Ctrl / Cmd + Z` 撤销**，恢复原值并保留手动/自动标签来源（失联、已替换或期间另有改动的条目自动跳过）。
- **只读无损查重与体检**：首尾块指纹初筛 + 完整 **SHA-256** 校验，默认优先核验体积最大的 100 组候选，也可一键全量核验（未核实文件不计入已确认重复项）；同步展示大文件 Top 20 与受保护工程。
- **筛选对照与报告导出**：支持按文件名或路径筛选重复组，按整组冗余、单份大小或份数排序；可点击「展开对照」查看同组其他副本。复制路径和导出 CSV 仅包含命中筛选的条目（含折叠组，不含额外展开的对照副本）；导出 CSV 含本机完整路径，分享前请留意。

### 5. 内置目录浏览器 & Windows 无损镜像导出

- **内置本机目录浏览器**：挂载目录无需手抄路径，直接在界面内浏览盘符、子目录与本机常用快捷目录，也保留原生系统选择窗口入口。
- **两步预览无损镜像**：点击「导出镜像」→「预览导出」，核对范围与输出目录后再点「确认导出」。工具栏导出覆盖当前筛选下的**全部匹配项**（不限于已加载页面），多选导出仅包含所选条目。支持 Windows `.lnk` 快捷方式或同盘硬链接，单次最多 5,000 项；输出目录禁止与挂载目录重叠。
- **硬链接提示**：硬链接不是独立备份，直接编辑硬链接会修改原文件。若旧版镜像缺少本地回执或清单已被修改，请改用新的输出目录。

---

## 快速开始

### 方式一：直接下载 Windows 独立便携版 EXE（推荐）

无需安装 Python 或 Node.js，前往 **[GitHub Releases](https://github.com/Daizhdd/findex/releases/latest)** 下载单个 **`Findex.exe`**（约 25 MB），双击即可运行：

- **原生桌面窗口**：基于 Windows 自带 Edge WebView2 渲染独立桌面窗口，无终端黑框；关闭窗口自动停止本地索引服务与文件监听并退出。首次打开可直接点「一键收纳本机资料」，自动探测常用个人目录与非系统数据盘（数据盘默认每 30 分钟定时增量同步，不拖慢电脑）。
- **便携数据目录**：索引数据库、缩略图与界面偏好自动保存在 `Findex.exe` 同级的 `data\` 目录中，整个文件夹拷走即可随身迁移。
- **端口自动避让**：默认绑定 `127.0.0.1:8765`，若已被占用会自动切换本地空闲回环端口。

### 方式二：Windows 源码一键启动

环境要求：**Python 3.11+**、**Node.js 20+**（首次构建和更新前端时需要）。

```powershell
git clone https://github.com/Daizhdd/findex.git
cd findex
.\start.ps1
```

在允许执行脚本的普通用户 PowerShell 中运行。首次启动会自动安装依赖并构建前端，之后按文件指纹增量检查；可用 `.\start.ps1 -PrepareOnly` 仅准备环境，或 `-Rebuild` 强制重建。

浏览器打开 **http://127.0.0.1:8765**，点「挂载目录」→「浏览文件夹」选择一个资料目录并确认扫描，完成后按 `Ctrl + K` 即可秒搜。访问边界与同源策略详见[本机启动说明](./docs/local-access.md)。

> 移除挂载不会删除原文件，但会清除该目录的索引、星标、标签关联和备注（含失联条目）。

### 方式三：在本机自行打包单文件 EXE

```powershell
.\packaging\build_exe.ps1
```

脚本会自动构建前端、生成应用图标并打包单文件无控制台产物到 `dist\Findex.exe`。

### 方式四：前后端热重载开发 & 运行测试

```bash
# 1. 启动后端 API（端口 8765）
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765 --no-proxy-headers

# 2. 新开终端启动前端（端口 5173，同源代理 /api 到 8765）
cd frontend
npm ci
npm run dev

# 3. 在独立终端设置 FINDEX_DATA_DIR 指向临时目录后运行后端测试
cd backend
pytest -v
```

v1.8.0 在 Windows 上实测 296 项通过，1 项目录符号链接用例跳过。前端生产构建主包 481.61 kB。安装 Playwright 和 Chrome 后，可在仓库根目录运行 `python scripts/check_folder_browser.py`，使用临时索引和样本文件验证 1360px 与 390px 布局下的目录导航、筛选、导出及撤销。

---

## 常用快捷键

| 快捷键 | 功能说明 |
| :--- | :--- |
| `/` 或 `Ctrl + K` | 聚焦搜索框，按文件名、拼音全拼/首字母、路径、备注或标签搜索 |
| `Ctrl + B` | 展开或收起侧边栏 |
| `Enter` | 搜索结果加载后从搜索框跳至首项；聚焦文件时打开详情面板 |
| 方向键、`Home` / `End` | 在网格或列表中移动焦点，或跳至首项 / 末项 |
| `Ctrl / Cmd + Click` | 切换单条多选状态，唤出底部悬浮批量操作栏 |
| `Shift + Click` | 连续范围框选多条已加载档案 |
| `Ctrl / Cmd + A` | 全选当前视图已加载档案 |
| `Ctrl / Cmd + C` | 按显示顺序复制选中项的完整路径（每行一条）；粘回搜索框可精准查找 |
| `Ctrl / Cmd + Z` | 60 秒内撤销最近一次批量收藏或打标（输入框内保留原生文字撤销） |
| `Space` 或双击 | 打开 QuickLook 快速预览；预览中用 `←` / `→` 切换相邻文件 |
| `Ctrl / Cmd + F` | 在 Office 或 ZIP 快览内跨页 / 跨目录搜索（`Enter` / `Shift + Enter` 跳转） |
| `Esc` | 清空搜索、退出多选，或关闭预览、详情与弹窗 |

<sub>所有标签页共用最近一次批量撤销机会，下一次批量编辑或服务重启后失效；镜像导出不支持撤销。</sub>

---

## 技术架构

```mermaid
flowchart LR
    FS["本地文件系统（只读 / 零改动）"] --> Scan["Scanner 扫描器 + 工程折叠"]
    FS --> Watch["Watchdog 实时变动监听"]
    Scan --> DB["SQLite FTS5 本地索引库"]
    Watch --> DB
    DB --> API["FastAPI 本地服务（同源隔离 + SSE）"]
    MCP["AI Agent / MCP 客户端（Findex.exe --mcp）"] -->|回环 Token 代理 / 离线直连| API
    API --> UI["React 19 + Tailwind CSS 控制台 & Agent 提案箱"]
    API --> Desktop["Windows 独立桌面端（WebView2 便携 EXE）"]
    API --> Preview["只读快览引擎（Office / ZIP / 媒体 / HTML）"]
    API --> Action["安全本地动作（打开 / 定位 / 无损镜像导出）"]
```

### 目录结构

```text
findex/
├── AGENTS.md                   # 项目架构记忆、避坑经验与阶段进度
├── start.ps1                   # Windows 一键初始化与启动脚本
├── packaging/
│   ├── build_exe.ps1           # Windows 单文件独立便携 EXE 构建脚本
│   ├── make_icon.py            # 多分辨率品牌应用图标生成器
│   └── requirements-desktop.txt
├── backend/
│   ├── desktop.py              # Windows 原生桌面窗口启动器（Edge WebView2）
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py             # FastAPI 路由、缩略图缓存、流式预览与静态托管
│   │   ├── config.py           # 冻结/便携路径、工程指纹与 27 项全盘降噪黑名单
│   │   ├── db.py               # SQLite Schema、FTS5 Trigram 全文索引与智能合集查询
│   │   ├── folder_browser.py   # 只读索引目录汇总、相对路径校验和子目录筛选
│   │   ├── discovery.py        # 本机常用个人目录与非系统数据盘探测及重叠分析
│   │   ├── scan_jobs.py        # 后台异步批量收纳队列、实时进度与安全取消
│   │   ├── models.py           # Pydantic 请求、同步策略与规则校验模型
│   │   ├── local_access.py     # 回环地址与同源访问边界中间件
│   │   ├── scanner.py          # 零侵入只读扫描器、进度/取消钩子与分段 SHA-256 查重
│   │   ├── classifier.py       # 扩展名归类与轻量自动标签规则
│   │   ├── pinyin.py           # 零依赖中文拼音全拼/首字母检索表
│   │   ├── office_preview.py   # Office（docx/xlsx/pptx）只读安全文本提取
│   │   ├── excel_formats.py    # Excel 日期/百分比/金额易读格式化转换
│   │   ├── zip_preview.py      # ZIP 中央目录只读解析与 GBK 兼容
│   │   ├── batch_undo.py       # 批量收藏/打标/备注 60 秒撤销与冲突保护
│   │   ├── agent_service.py    # 19 个 L1/L2/L3 MCP 工具与安全只读内容摘录
│   │   ├── mcp_server.py       # 零依赖标准 JSON-RPC 2.0 over stdio MCP 服务
│   │   ├── runtime_state.py    # 回环 Token 运行发现、ACL 保护与 SSE 事件总线
│   │   ├── watcher.py          # 实时监听 / 定时增量 / 仅手动三模式同步调度器
│   │   └── actions.py          # 默认打开、资源管理器定位、目录浏览与镜像导出
│   └── tests/                  # 23 个测试模块、297 项自动化测试
├── frontend/
│   └── src/
│       ├── App.tsx             # 工作台主控、SSE 实时联动、批量撤销与全局快捷键
│       ├── hooks/              # useAgentEvents（SSE 防抖/乱序过滤）与 useMultiSelect
│       └── components/         # AgentWorkbenchModal / AgentProposalCard / DiscoveryModal / ScanJobBanner / CollectionModal / OfficePreview / ZipPreview / HealthView 等
├── scripts/
│   ├── check_folder_browser.py # 隔离目录导航实测（Playwright + Chrome）
│   └── create_mcp_benchmark_vault.py  # 200 文件杂乱靶场生成器（演示与多模型横评）
└── docs/
    ├── MCP_ARCHITECTURE.md     # MCP Agent 操作台架构与接口契约
    ├── local-access.md         # 本机启动与同源访问说明
    ├── AI_ARCHITECTURE.md      # 可插拔 AI 扩展架构蓝图
    └── screenshots/            # 文档展示截图
```

---

## Roadmap

- [x] 零侵入 SQLite 索引 + Watchdog 实时后台同步
- [x] 工程目录智能折叠保护（Git / Node / Python / Rust / Obsidian / 绿色软件）
- [x] 虚拟自动分类 + 多维标签 + 中文拼音全拼/首字母检索
- [x] 多维高级组合筛选（扩展名 / 大小 / 修改日期 / 标签 / 备注）
- [x] 智能合集可视化编辑器（编辑 / 复制 / 实时 8 项样例预览 / 完整规则表单）
- [x] 空格键 QuickLook 预览（多媒体 / HTML 隔离静态预览 / Office 跨页查找 / ZIP 只读目录快览）
- [x] 无损体检中心（SHA-256 查重 / 筛选排序 / 同组对照 / CSV 导出 / 大文件排行）
- [x] 多选批量打标与收藏（含 60 秒 `Ctrl + Z` 撤销与覆盖二次确认）
- [x] Windows 无损分类镜像导出（两步预览 / `.lnk` 快捷方式 / 同盘硬链接）
- [x] Windows 单文件独立便携桌面版打包（Edge WebView2 原生窗口）
- [x] 一键收纳本机资料向导 + 系统目录降噪黑名单 + 后台异步扫描实时进度条与取消
- [x] SQLite FTS5 Trigram 全文检索加速 + 挂载目录实时/定时/手动三模式同步开关
- [x] **Findex MCP Agent 零侵入操作台（v1.0.0）**：19 个 L1/L2/L3 安全工具、`Findex.exe --mcp` 零依赖直连、桌面 SSE 实时联动、L3 提案审批箱与字段级冲突保护回滚
- [x] 系统托盘常驻、按数据目录单例与可选登录启动
- [x] API 智能摘要、建议标签、可选自动采纳和批次撤销
- [x] 双字中文索引、独立搜索快照、已索引文件修改事件增量同步
- [x] 按目录建立本机正文索引、常用搜索、跨页全选、批量备注预览与撤销

---

## 参与贡献 & 开源协议

欢迎提交 Issue 与 Pull Request！开发规范与测试要求请参阅 [CONTRIBUTING.md](./CONTRIBUTING.md)。

本项目基于 [MIT License](./LICENSE) 开源。
