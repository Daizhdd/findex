<div align="center">

# 拾序 · Findex

**零侵入本地文件智能索引与虚拟分类中心**

*把资料留在原来的文件夹里，用搜索、标签和智能合集找到它们。索引不会移动或重命名原文件。*

<p>
  <strong>简体中文</strong> · <a href="./README_EN.md">English</a>
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11+-2B6294?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-2D7554?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19%20%2B%20Tailwind%20v4-C5522D?style=flat-square&logo=react&logoColor=white" alt="React 19" />
  <img src="https://img.shields.io/badge/SQLite-Local%20Index-5A564D?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/License-MIT-B27816?style=flat-square" alt="MIT License" />
</p>

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/screenshots/hero-dark.png" />
  <source media="(prefers-color-scheme: light)" srcset="./docs/screenshots/hero-light.png" />
  <img alt="拾序 Findex 主界面预览" src="./docs/screenshots/hero-light.png" width="100%" />
</picture>

截图使用演示数据：[浅色工作台](./docs/screenshots/hero-light.png) · [深色工作台](./docs/screenshots/hero-dark.png)

</div>

---

## 为什么做「拾序 · Findex」？

市面上大多数自动文件整理工具采用**物理移动 / 重命名**的方式——听起来很美，实际用两天往往会踩大坑：
代码里的相对路径失效、剪辑/3D 工程素材丢失链接、绿色软件 `.exe` 与 `.dll` 被拆散无法启动、快捷方式变死链……

**拾序 · Findex** 选择了一条截然不同的 **Zero-Intrusion（零侵入）** 路线：

| 维度 | 传统物理移动整理器 | 拾序 · Findex（零侵入虚拟分类） |
| :--- | :--- | :--- |
| **原始文件路径** | 移动并重命名，极易破坏外部引用 | **索引时不移动、不重命名原文件** |
| **代码 / 创作工程** | 容易把内部源码、贴图、DLL 拆散刷屏 | **自动识别并折叠为独立「受保护工程单元」** |
| **多维分类能力** | 一个文件只能放进一个物理文件夹 | **支持同时挂多个标签 + 动态规则智能合集** |
| **实时同步** | 移动后需手动重跑 | **内置 Watchdog 监听，本机增删改自动同步** |
| **资源管理器浏览** | 强行改写原目录结构 | **可先预览再导出快捷方式 / 硬链接镜像目录** |

---

## 核心特性与界面预览

### 1. 网格、列表与工程折叠

网格适合看缩略图，列表方便比较文件大小和修改时间。单击文件查看详情、编辑标签和备注。浏览器会记住主题、视图和排序方式。每次加载 200 项，更多结果可在底部点「加载更多」。

开启工程折叠后，扫描器会识别含 `.git`、`package.json`、`pyproject.toml` 等标记的子目录，把整个工程显示为一项。想查看工程内部的文件，可在挂载目录时关闭折叠。

**高级筛选**　点搜索框右侧的「筛选」，输入 `xlsx, csv`，选最近 7 天、未打标签，就能找出这一周改过、还没归类的表格。还可限定大小和备注状态。多种扩展名匹配任意一种，其余条件需同时满足。日期按本地日历计算，包含起止两天。手动标签和自动标签都算已打标。

筛选可与关键词、粘贴的完整路径和侧边栏范围叠加，切换目录时保留，刷新页面后清空。移除单个条件或清空筛选会保留搜索词。工具栏导出镜像时包含所有匹配页，多选导出只包含所选条目。

**智能合集**　在侧边栏新建、编辑或复制为新合集。规则支持限定分类、扩展名、文件名、路径、大小范围、最近修改天数、仅文件或工程、星标、标签与备注状态。编辑时实时按全部档案预览匹配总数和最近修改的 8 项样例，不叠加当前搜索和临时筛选。保存后当前列表自动刷新，同时保留已输入的搜索词和临时筛选；只保存规则，原文件位置不变。

### 2. 快速预览与 HTML 静态预览
选中文件后按 **`Space`** 可预览图片、音视频、PDF 或代码。HTML 文件默认显示源码，也可切换到隔离的静态预览（最多 64 KiB，不运行脚本，不加载外部资源）。

**ZIP 目录快览**　选中压缩包查看摘要，按空格打开快览，逐层浏览目录。按 `Ctrl / Cmd + F` 搜索包内名称或路径，支持用空格分开多个关键词。在结果中点击「所在目录」可跳转并高亮文件，搜索框内按 `Esc` 清空关键词。大小和加密标记来自 ZIP 目录，快览不解压、不运行包内文件，也不验证文件内容。未标记编码的旧版中文文件名会尝试按 GBK 识别。

目录信息上限为 2 MiB。最多列出 2,000 个条目，路径合计最多 131,072 个字符。过深、过长或异常的路径会跳过。列表不完整时只搜索已列出的路径，顶部统计仍涵盖整个包。

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="空格键 QuickLook 实时预览" width="94%" />
</div>

**Office 快览** 支持 `.docx` 正文和表格、`.xlsx` 工作表、`.pptx` 幻灯片文字。可切换页签、复制当前页预览文本。只读本地文件，不运行宏或计算公式。快览不还原图片、合并单元格或原版式，不能用于核对最终排版。

Excel 在识别到常用日期、时间、百分比、小数、千分位或补零格式时提供「易读值」和「原始值」切换。日期按年、月、日排列，复杂格式保留原值。公式仅显示已缓存结果。查找和复制跟随当前显示方式，查找时会标出单元格地址。

快览最多处理 64 MiB 的文件，单个 XML 部件不超过 4 MiB、合计不超过 10 MiB。摘录最多约 65,536 字符，含前 10 张可见工作表（各取最多 60 个非空可见行、前 16 列）或前 30 张可见幻灯片，超出限制时请用原程序打开。

在 Office 快览里按 `Ctrl / Cmd + F` 查找预览文字，可跨工作表和幻灯片定位。按 `Enter` 或 `Shift + Enter` 查看下一处或上一处，焦点在查找栏时按 `Esc` 返回当前页。查找范围仅限已提取的文字。

### 3. 无损体检（只读）
使用首尾块初筛和完整 SHA-256 校验查重。默认优先核验体积最大的 100 组候选，可按需全量核验；未核实的文件不计入已确认重复项。体检同时展示大文件 Top 20 和受保护工程。点击「定位」直接在资源管理器高亮原文件，由你自主决定是否清理。

可按文件名或路径筛选重复组，按整组冗余、单份大小或份数排序。点击「展开对照」可以查看同组其他副本。复制路径和导出 CSV 只包含所有匹配项，包括折叠项，不包含额外展开的对照副本。CSV 含本机完整路径，分享前请检查。冗余体积按每组保留一份估算，硬链接等情况会影响实际可释放空间。

### 4. 内置本机目录浏览器 & Windows 无损分类镜像
- **内置目录选择器**：挂载目录无需手动复制路径，点「浏览文件夹」直接在界面里浏览盘符与子目录，并附带本机常用目录快捷入口与原生系统窗口备用入口。
- **Windows 镜像导出**：点「导出镜像」→「预览导出」，核对数量和输出位置，再点「确认导出」。范围包括当前筛选下的**全部匹配项**，不限于已加载的页面。可选 `.lnk` 快捷方式或同盘硬链接，最多 5,000 项。输出目录与挂载目录不能相同或互相包含。
- **硬链接不是备份**：直接编辑硬链接会改动原文件。旧版镜像缺少本地回执或清单被修改时，请改用新的输出目录，不要手动覆盖清单。

---

## 快速开始

### 环境要求
- **Python 3.11+**
- **Node.js 20+**（首次构建和前端更新时需要）

### Windows 一键启动（推荐）

```powershell
git clone https://github.com/Daizhdd/findex.git
cd findex
.\start.ps1
```

在允许执行脚本的 PowerShell 中以普通用户运行。首次需要联网安装依赖，之后按文件内容检查更新。可用 `.\start.ps1 -PrepareOnly` 只安装和构建。访问限制、同源 API 和重建方法见[本机启动说明](./docs/local-access.md)。

在浏览器中打开 **http://127.0.0.1:8765**。点「挂载目录」→「浏览文件夹」，选一个资料目录，再点「确认挂载并扫描」。索引完成后，用 `Ctrl + K` 搜索文件。

移除挂载不会删除原文件，但会清除该目录的索引、星标、标签关联和备注，包括暂时失联的条目。

### Windows 独立桌面版 EXE（便携单文件）

也可以直接从 [GitHub Releases](https://github.com/Daizhdd/findex/releases) 下载独立单文件 `Findex.exe`，或在本机自行打包：

```powershell
.\packaging\build_exe.ps1
```

产物输出到 `dist\Findex.exe`。双击直接弹出基于系统 Edge WebView2 的原生桌面窗口（无终端黑框），关闭窗口自动停止后台索引服务并退出。便携模式下索引数据库、缩略图和界面偏好保存在 `Findex.exe` 同级的 `data\` 目录中；若默认 `8765` 端口已被占用会自动切换本地空闲端口。

### 手动开发模式（前后端热重载）

```bash
# 1. 启动后端 API（端口 8765）
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765 --no-proxy-headers

# 2. 新开终端启动前端（端口 5173，自动代理 /api 到 8765）
cd frontend
npm ci
npm run dev
```

### 运行自动化测试

```bash
cd backend
pytest -v
```

---

## 常用快捷键

| 快捷键 | 功能说明 |
| :--- | :--- |
| `/` 或 `Ctrl + K` | 聚焦搜索框，按文件名、中文拼音全拼/首字母、路径、备注或标签搜索 |
| `Ctrl + B` | 展开或收起侧边栏 |
| `Enter` | 搜索结果加载后，从搜索框移到首项；聚焦文件时打开详情 |
| 方向键、`Home` / `End` | 在网格或列表移动焦点，或跳到已加载的第一项 / 最后一项 |
| `Ctrl / Cmd + Click` | 多选切换单条档案（唤出底部悬浮批量操作栏） |
| `Shift + Click` | 连续范围框选多条档案 |
| `Ctrl / Cmd + A` | 全选当前视图已加载档案 |
| `Ctrl / Cmd + C` | 多选时按显示顺序复制完整路径，每行一条。把带双引号的路径粘回搜索框，可在当前筛选范围内精确查找这批文件 |
| `Ctrl / Cmd + Z` | 撤销提示出现后，60 秒内恢复最近一次批量收藏或打标。编辑文字时保留输入框的撤销功能 |
| `Space` 或双击文件 | 打开快速预览；预览中用 `←` / `→` 切换已加载的文件 |
| `Esc` | 清空当前搜索、清空多选，或关闭当前预览、详情或对话框 |

批量收藏和打标每次最多 5,000 项，单次打标最多选择 200 个标签。覆盖和清空标签需要确认。撤销时只恢复本次更改的星标或标签，并保留标签的手动或自动来源。失联、索引检测到文件已替换或对应字段又有变动的条目会跳过。所有标签页共用一次撤销机会，下一次批量编辑或服务重启后失效。镜像导出不支持撤销。

---

## 技术架构

```mermaid
flowchart LR
    FS["本地文件系统（只读 / 零改动）"] --> Scan["Scanner 扫描器 + 工程折叠识别"]
    FS --> Watch["Watchdog 实时变动监听"]
    Scan --> DB["SQLite 本地索引库"]
    Watch --> DB
    DB --> API["FastAPI 本地服务"]
    API --> UI["React 19 + Tailwind CSS 控制台"]
    API --> Action["安全本地动作：打开 / 定位 / 无损镜像导出"]
```

### 目录结构

```text
findex/
├── start.ps1               # Windows 一键初始化与启动脚本
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py         # FastAPI 路由、缩略图缓存、流式预览与静态托管
│   │   ├── config.py       # 默认忽略规则、工程指纹库与分类映射
│   │   ├── db.py           # SQLite Schema、CRUD、智能合集查询构建器
│   │   ├── scanner.py      # 零侵入只读扫描器与分段 SHA-256 查重
│   │   ├── classifier.py   # 扩展名归类与轻量自动标签规则
│   │   ├── watcher.py      # Watchdog 防抖实时文件系统监听
│   │   └── actions.py      # 默认打开、Explorer 定位、目录浏览与无损镜像导出
│   └── tests/
│       └── test_core.py    # 覆盖全链路零侵入生命周期的自动化测试
├── frontend/
│   └── src/
│       ├── App.tsx         # 工作台主控与全局快捷键
│       └── components/     # Sidebar / TopBar / FileGrid / FileList / QuickLook / HealthView / Modals
└── docs/
    └── screenshots/        # 开源文档展示截图
```

---

## Roadmap

- [x] 零侵入 SQLite 索引 + Watchdog 实时后台同步
- [x] 工程目录智能折叠保护（Git / Node / Python / Rust / Obsidian / 绿色软件）
- [x] 虚拟自动分类 + 多维标签 + 自定义动态智能合集
- [x] 空格键 QuickLook 大屏预览（含 HTML 静态预览/源码切换）
- [x] 无损体检中心（SHA-256 查重 + 大文件排行）
- [x] Windows 无损分类镜像导出（`.lnk` 快捷方式 / 硬链接）
- [x] 多选批量打标（追加/移除/覆盖）/ 批量收藏 / 批量镜像导出
- [x] 中文拼音首字母与全拼模糊检索（零第三方依赖内置 4,020 字与多音词组表）
- [ ] 可插拔 AI 智能摘要与自动打标（支持本地 Ollama / OpenAI 兼容接口，[架构设计蓝图](./docs/AI_ARCHITECTURE.md)）
- [ ] 独立桌面端打包（系统托盘常驻）

---

## 参与贡献 & 开源协议

欢迎提交 Issue 与 Pull Request！开发约定请参阅 [CONTRIBUTING.md](./CONTRIBUTING.md)。

本项目基于 [MIT License](./LICENSE) 开源。
