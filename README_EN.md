<div align="center">

# Findex · 拾序

**Zero-Intrusion Local File Indexing & Virtual Classification Workbench**

*Find files with search, tags, and smart collections. Indexing leaves files in their original folders without moving or renaming them.*

<p>
  <a href="./README.md">简体中文</a> · <strong>English</strong>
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
  <img alt="Findex Main Dashboard Preview" src="./docs/screenshots/hero-light.png" width="100%" />
</picture>

Screenshots use sample data: [Light workbench](./docs/screenshots/hero-light.png) · [Dark workbench](./docs/screenshots/hero-dark.png)

</div>

---

## Why Findex?

Most automatic file organizers physically move or rename files on disk—which quickly breaks relative imports in codebases, unlinks media assets in video/3D projects, separates `.exe` binaries from their `.dll` files, and leaves dead shortcuts behind.

**Findex** takes a strictly **Zero-Intrusion** approach:

| Dimension | Traditional File Movers | Findex (Zero-Intrusion Virtual Index) |
| :--- | :--- | :--- |
| **Original File Paths** | Moved & renamed; breaks references | **Indexing does not move or rename files** |
| **Code & Creative Projects** | Flattens thousands of internal files | **Auto-detects & folds projects into atomic protected cards** |
| **Categorization** | One file belongs to only one folder | **Multi-dimensional tags + dynamic rule-based Smart Collections** |
| **Real-Time Sync** | Requires manual re-runs | **Built-in Watchdog listener auto-syncs local changes** |
| **OS File Explorer View** | Mutates original folder layout | **Optional lossless mirror export via `.lnk` shortcuts or hardlinks** |

---

## Key Features

### 1. Grid, list, and project folding

Use the grid for thumbnails or the list to compare sizes and modification dates. Click a file to see its details, edit tags, or add a note. The browser remembers your theme, view, and sort order. Results load in batches of 200. Choose **加载更多** (Load more) at the bottom for the next batch.

Project folding shows subfolders containing markers such as `.git`, `package.json`, or `pyproject.toml` as single items. Turn folding off when mounting the folder to index individual files inside projects.

### 2. Spacebar QuickLook Preview (with Static HTML Preview)
Press **`Space`** on any item to launch a full-size preview overlay and flip through images, audio, video, PDFs, code, or project trees using **`← / →`**. HTML opens as source code. The optional isolated static view displays up to 64 KiB without scripts or external resources.

**ZIP directory preview** — Select a ZIP for a summary or press Space to browse folders. Use `Ctrl / Cmd + F` to search paths and filenames across folders. Separate keywords with spaces. Choose **所在目录** on a match to reveal it in its folder, or press `Esc` in the search field to clear the query. Sizes and encryption flags come from directory metadata. Preview never extracts, executes, or verifies member contents. It uses a GBK fallback for some older Chinese filenames.

The central directory must fit within 2 MiB. The preview lists up to 2,000 entries and 131,072 path characters, skipping excessively deep, long, or unsafe paths. Search covers the displayed subset. Totals still describe the entire archive.

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="Spacebar QuickLook Preview" width="94%" />
</div>

### 3. Read-Only Health Checkup Center
Head/tail fingerprinting narrows duplicate candidates before full **SHA-256** verification. The initial pass checks up to 100 groups, largest first; choose a full check to verify the rest. Unverified files are not counted as confirmed duplicates.

### 4. In-App Local Folder Browser & Lossless Mirror Export
Choose **导出镜像** (Export mirror), then **预览导出** (Preview). Check the counts and output location before selecting **确认导出** (Confirm). Export covers **all matches** for the current filters, not just the loaded results. Choose Windows shortcuts or same-drive hardlinks. The target cannot overlap a mounted directory. Narrow the filters if more than 5,000 items match. Use a new output folder if a previous mirror lacks a local record or its manifest changed.

**Hardlinks are not backups.** Editing a hardlink changes the original file.

---

## Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** (for building the frontend console)

### One-Command Launch on Windows

```powershell
git clone https://github.com/Daizhdd/findex.git
cd findex
.\start.ps1
```

Use a non-admin PowerShell session that permits local scripts. First launch downloads dependencies. Later runs compare inputs and build outputs. Use `.\start.ps1 -PrepareOnly` to build without serving, or `-Rebuild` to refresh dependencies and rebuild.

Open **http://127.0.0.1:8765**. Keep the server on loopback. Use the Vite proxy during development: browser API calls must be same-origin. CLI writes require a matching `Origin: http://127.0.0.1:8765` header. This protects against other web pages, not local programs.

To index your first folder, choose **挂载目录** (Mount folder) → **浏览文件夹** (Browse), select a directory, and click **确认挂载并扫描** (Mount and scan). Once scanning finishes, press `Ctrl + K` to search.

Unmounting keeps the original files but clears the folder’s index, stars, tag assignments, and notes, including those for temporarily unavailable files.

### Development Mode

```bash
# Backend (port 8765)
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765 --no-proxy-headers

# Frontend (port 5173, proxies /api to 8765)
cd frontend
npm ci
npm run dev
```

### Run Backend Tests

```bash
cd backend
pytest -v
```

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `/` or `Ctrl + K` | Focus search for filenames, Chinese Pinyin (full/initials), paths, notes, or tags |
| `Ctrl + B` | Toggle the sidebar |
| `Enter` | From search, focus the first result once loaded. On a file, open details |
| Arrow keys, `Home` / `End` | Move between files or jump to the first / last loaded item |
| `Ctrl / Cmd + Click` | Toggle multi-select on an item to reveal the floating batch action bar |
| `Shift + Click` | Select a contiguous range of loaded items |
| `Ctrl / Cmd + A` | Select all currently loaded items |
| `Space` or double-click a file | Open QuickLook. Use `←` / `→` to move between loaded files |
| `Esc` | Clear search/multi-selection, or close the active preview, details pane, or dialog |

---

## Architecture

```mermaid
flowchart LR
    FS["Local Filesystem (Read-Only)"] --> Scan["Scanner + Project Folding"]
    FS --> Watch["Watchdog Live Sync"]
    Scan --> DB["Local SQLite Index"]
    Watch --> DB
    DB --> API["FastAPI Local Server"]
    API --> UI["React 19 + Tailwind CSS Console"]
    API --> Action["Safe OS Actions: Open / Reveal / Lossless Mirror"]
```

---

## License

Released under the [MIT License](./LICENSE). See [CONTRIBUTING.md](./CONTRIBUTING.md) to get involved.
