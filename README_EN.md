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

**Advanced filters** — Select **筛选** in the search box. For example, enter `xlsx, csv` and choose the last seven days and untagged files to find spreadsheets that still need organizing. Size and note filters are also available. A file can match any listed extension and must meet all other conditions. Both dates are inclusive in local time. Manual and automatic tags both count.

Filters combine with keywords, pasted paths, and the current sidebar scope. They persist across folders until you clear them or reload the page. Removing filters keeps the search text. Toolbar mirror exports include matches on every page. Batch exports include only selected items.

**Smart collections** — Create, edit, or duplicate saved rule views from the sidebar. Rules can filter by category, extensions, filename, path, file size range, recent modification days, files or projects, star state, tags, and note state. Live preview evaluates against the entire index—showing total matches and up to 8 most recently modified samples—without applying your active search or temporary filters. Saving updates the active list while keeping current search terms and temporary filters intact. Only rules are stored; original files stay untouched.

### 2. Spacebar QuickLook Preview (with Static HTML Preview)
Press **`Space`** on any item to launch a full-size preview overlay and flip through images, audio, video, PDFs, code, or project trees using **`← / →`**. HTML opens as source code. The optional isolated static view displays up to 64 KiB without scripts or external resources.

**ZIP directory preview** — Select a ZIP for a summary or press Space to browse folders. Use `Ctrl / Cmd + F` to search paths and filenames across folders. Separate keywords with spaces. Choose **所在目录** on a match to reveal it in its folder, or press `Esc` in the search field to clear the query. Sizes and encryption flags come from directory metadata. Preview never extracts, executes, or verifies member contents. It uses a GBK fallback for some older Chinese filenames.

The central directory must fit within 2 MiB. The preview lists up to 2,000 entries and 131,072 path characters, skipping excessively deep, long, or unsafe paths. Search covers the displayed subset. Totals still describe the entire archive.

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="Spacebar QuickLook Preview" width="94%" />
</div>

**Office QuickLook** extracts Word text and tables (.docx), Excel sheets (.xlsx), and slide text (.pptx). Switch sheets or slides and copy the current excerpt. It does not run macros, calculate formulas, or reproduce images and page layout.

Excel previews offer a formatted/raw toggle for common dates, times, percentages, decimals, thousands separators and zero padding. Dates use year-month-day order. Complex formats fall back to raw values. Formulas show cached results only. Find and copy use the selected view, and search results show the cell address.

Previews are limited to 64 MiB files, 4 MiB per XML part, 10 MiB total XML, and about 65,536 characters. The viewer displays up to 10 visible sheets with up to 60 nonempty visible rows and the first 16 columns per sheet, or up to 30 visible slides.

Press `Ctrl / Cmd + F` in Office QuickLook to search the extracted text across sheets and slides. Use `Enter` and `Shift + Enter` to move between matches. Press `Esc` in the search bar to stay on the current page.

### 3. Read-Only Health Checkup Center
Head/tail fingerprinting narrows duplicate candidates before full **SHA-256** verification. The initial pass checks up to 100 groups, largest first; choose a full check to verify the rest. Unverified files are not counted as confirmed duplicates.

Filter duplicate groups by name or path and sort by estimated redundant bytes, individual file size, or copy count. Expand a group to compare other copies alongside the matches. Copy and CSV export include every match, even in collapsed groups, and exclude the extra comparison rows. Check the full local paths before sharing. Estimated redundancy assumes one copy is kept per group. Hardlinks may reduce the actual space savings.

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

### Standalone Windows Desktop EXE (Portable Single File)

Download the portable `Findex.exe` from [GitHub Releases](https://github.com/Daizhdd/findex/releases), or build it locally on Windows:

```powershell
.\packaging\build_exe.ps1
```

The standalone executable is written to `dist\Findex.exe`. Double-clicking launches a native desktop window powered by the system Edge WebView2 runtime with no console window, and closing the window cleanly stops the local index server and file watcher. Portable data (SQLite index, thumbnails, and UI preferences) is stored in a sibling `data\` folder next to `Findex.exe`. If port `8765` is busy, it automatically binds an ephemeral loopback port.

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
| `Ctrl / Cmd + C` | Copy selected paths in display order, one per line. Paste quoted paths into search to find those exact files within the current filters |
| `Ctrl / Cmd + Z` | Undo the last batch star or tag edit within 60 seconds while the undo bar is visible. Text fields keep their own undo behavior |
| `Space` or double-click a file | Open QuickLook. Use `←` / `→` to move between loaded files |
| `Esc` | Clear search/multi-selection, or close the active preview, details pane, or dialog |

Batch edits accept up to 5,000 items and 200 selected tags. Replacing or clearing tags requires confirmation. Undo restores only the affected field, including each tag's original source. It skips missing entries, indexed replacements and entries whose affected field has since changed. All tabs share one undo record, which expires on the next batch edit or service restart. Mirror exports cannot be undone.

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
