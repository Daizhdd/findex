<div align="center">

# 拾序 · Findex

**零侵入本地文件智能索引与虚拟分类中心**

*原文件纹丝不动，引用 100% 零破坏。用虚拟分类、工程折叠、多维标签与空格秒预览，让散落的本地文件夹瞬间井井有条。*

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

</div>

---

## 为什么做「拾序 · Findex」？

市面上大多数自动文件整理工具采用**物理移动 / 重命名**的方式——听起来很美，实际用两天往往会踩大坑：
代码里的相对路径失效、剪辑/3D 工程素材丢失链接、绿色软件 `.exe` 与 `.dll` 被拆散无法启动、快捷方式变死链……

**拾序 · Findex** 选择了一条截然不同的 **Zero-Intrusion（零侵入）** 路线：

| 维度 | 传统物理移动整理器 | 拾序 · Findex（零侵入虚拟分类） |
| :--- | :--- | :--- |
| **原始文件路径** | 移动并重命名，极易破坏外部引用 | **原文件纹丝不动，0% 路径破坏风险** |
| **代码 / 创作工程** | 容易把内部源码、贴图、DLL 拆散刷屏 | **自动识别并折叠为独立「受保护工程单元」** |
| **多维分类能力** | 一个文件只能放进一个物理文件夹 | **支持同时挂多个标签 + 动态规则智能合集** |
| **实时同步** | 移动后需手动重跑 | **内置 Watchdog 监听，本机增删改自动同步** |
| **资源管理器浏览** | 强行改写原目录结构 | **可先预览再导出快捷方式 / 硬链接镜像目录** |

---

## 核心特性与界面预览

### 1. 暖岩纸白 & 炭墨书房双主题 + 工程自动折叠
扫描任意挂载目录时，自动识别 `.git`、`package.json`、`pyproject.toml`、`Cargo.toml`、`go.mod`、`.obsidian`、剪辑工程以及绿色软件（`.exe + .dll`），将其折叠为清爽的**受保护工程卡片**，绝不把成千上万零碎内部文件平铺污染视线；点击任意文件滑出右侧详情与轻预览抽屉。

<table>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/hero-light.png" alt="暖岩纸白亮色主题" />
      <p align="center"><sub>暖岩纸白主题 · 自动虚拟分类与受保护工程卡片</sub></p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/hero-dark.png" alt="炭墨暗色主题与详情抽屉" />
      <p align="center"><sub>炭墨暗色主题 · 右侧实时预览、多维标签与本地备注</sub></p>
    </td>
  </tr>
</table>

### 2. 空格键 QuickLook 大屏秒预览（支持 HTML 静态预览）
选中任意条目按下 **`Space`** 秒开大屏预览，使用 **`← / →`** 手不离键盘连续翻看图片、试听音频、播放视频、阅读 PDF 与代码文本；HTML 文件默认显示源码，也可切换到隔离的静态预览（最多 64 KiB，不运行脚本，不加载外部资源）。

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="空格键 QuickLook 实时预览" width="94%" />
</div>

### 3. 无损体检中心（只读诊断 · 绝不擅自删除）
使用首尾块初筛和完整 SHA-256 校验查重。默认优先核验体积最大的 100 组候选，可按需全量核验；未核实的文件不计入已确认重复项。体检同时展示大文件 Top 20 和受保护工程。点击「定位」直接在资源管理器高亮原文件，由你自主决定是否清理。

<div align="center">
  <img src="./docs/screenshots/health-checkup.png" alt="无损档案体检中心" width="94%" />
</div>

### 4. 内置本机目录浏览器 & Windows 无损分类镜像
- **内置目录选择器**：挂载目录无需手动复制路径，点「浏览文件夹」直接在界面里浏览盘符与子目录，并附带本机常用目录快捷入口与原生系统窗口备用入口。
- **Windows 无损分类镜像**：先预览当前筛选范围，再确认导出 **`.lnk` 快捷方式** 或 **同盘硬链接**。单次最多 5,000 项，超出需缩小范围。输出目录与挂载目录不能相同或互相包含。
- **硬链接不是备份**：直接编辑硬链接会改动原文件。旧版镜像缺少本地回执或清单被修改时，请改用新的输出目录，不要手动覆盖清单。

<table>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/folder-browser.png" alt="内置本机目录浏览器" />
      <p align="center"><sub>内置可视化本机目录浏览器（支持面包屑与快捷入口）</sub></p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/mirror-export.png" alt="Windows 无损分类镜像导出" />
      <p align="center"><sub>Windows 无损镜像导出（快捷方式 / 同盘硬链接）</sub></p>
    </td>
  </tr>
</table>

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

在允许执行脚本的 PowerShell 中以普通用户运行。首次需要联网安装依赖，之后按文件内容检查更新。可用 `.\start.ps1 -PrepareOnly` 只安装和构建。访问限制、同源 API 和重建方法见[本机启动说明](./docs/local-access.md)。启动后打开：

👉 **http://127.0.0.1:8765**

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
| `/` 或 `Ctrl + K` | 聚焦全局搜索框（搜文件名、路径、备注、标签） |
| `Space`（空格） | 开启 / 关闭当前选中文件的 QuickLook 大屏秒预览 |
| `←` / `→` | 快速切换上一项 / 下一项（预览状态下同时支持 `↑` / `↓`） |
| `Esc` | 关闭 QuickLook 预览弹窗或右侧详情抽屉 |
| `双击卡片 / 行` | 直接开启 QuickLook 大屏预览 |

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
- [ ] 多选批量打标 / 批量收藏 / 批量镜像导出
- [ ] 中文拼音首字母与全拼模糊检索
- [ ] 可插拔 AI 智能摘要与自动打标（支持本地 Ollama / OpenAI 兼容接口）
- [ ] 独立桌面端打包（系统托盘常驻）

---

## 参与贡献 & 开源协议

欢迎提交 Issue 与 Pull Request！开发约定请参阅 [CONTRIBUTING.md](./CONTRIBUTING.md)。

本项目基于 [MIT License](./LICENSE) 开源。
