<div align="center">

# Findex · 拾序

**Zero-Intrusion Local File Indexing Workbench & Safe MCP Control Plane for AI Agents**

*Keep files in their original folders and organize them via fast search, tags, smart collections, or any MCP-enabled AI Agent. Neither indexing nor Agents ever move, rename, or delete original files.*

<p>
  <a href="./README.md">简体中文</a> · <strong>English</strong>
</p>

<p>
  <a href="https://github.com/Daizhdd/findex/releases/latest"><strong>Download Windows Portable EXE</strong></a>
  · <a href="#ai-agent-mcp-workbench">MCP Workbench</a>
  · <a href="#key-features">Key Features</a>
  · <a href="#quick-start">Quick Start</a>
  · <a href="#keyboard-shortcuts">Shortcuts</a>
  · <a href="#architecture">Architecture</a>
  · <a href="#roadmap">Roadmap</a>
</p>

<p>
  <a href="https://github.com/Daizhdd/findex/releases/latest">
    <img src="https://img.shields.io/github/v/release/Daizhdd/findex?style=flat-square&label=Release&color=B74B28" alt="Latest Release" />
  </a>
  <a href="https://github.com/Daizhdd/findex/actions/workflows/checks.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/Daizhdd/findex/checks.yml?branch=main&style=flat-square&label=CI" alt="CI Status" />
  </a>
  <img src="https://img.shields.io/badge/MCP-21%20Tools%20%28stdio%29-7C3AED?style=flat-square" alt="MCP 21 Tools" />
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
  <img alt="Findex Main Dashboard Preview" src="./docs/screenshots/hero-light.png" width="100%" />
</picture>

<sub>Screenshots use sample data: <a href="./docs/screenshots/hero-light.png">Light workbench</a> · <a href="./docs/screenshots/hero-dark.png">Dark workbench</a></sub>

</div>

---

## v2.0.0 · Version families, read-only comparisons and command palette

Open **版本家族** in the sidebar to see files such as `Contract_draft.docx`, `Contract_v2.3.docx` and `Contract_final.docx` together, even across mounted folders.

1. Filter by mount or category and search by family name, filename or path. Findex groups active single files from enabled mounts by normalized stem and extension using one local index snapshot. It recommends the most recently modified file, breaking ties by size and then ID. Historical bytes include all other members.
2. Select two versions and choose **只读对比**. Swap sides or show changes only. Each side uses up to 400 lines from the first 64 KiB of text or CSV/TSV, or from the visible Office preview. Clipped comparisons are flagged. Other formats fall back to paths, sizes, timestamps and annotations. Names and quick fingerprints are hints. For files over 64 KiB, the middle can differ even when the fingerprint matches.
3. **一键标记** stars the recommendation, adds the current-version tag and labels the remaining files as historical. The adjacent arrow lets you pick a different version, customize tags or skip a tag by leaving it blank. Existing marks stay intact. Undo the last batch with `Ctrl + Z` within 60 seconds. Original files stay untouched.

Press **`Ctrl / Cmd + K`** in the workbench to find tools, folders, collections, tags, saved searches or files. Use the arrow keys and Enter to run a command or open Quick Look on one of up to six matching entries. Press Esc to dismiss.

**MCP Server 2.0** keeps all 19 existing tools and adds two read-only L1 queries, `findex_get_version_families` and `findex_list_auto_tag_rules`. Reconnect your client after upgrading. See the [MCP contracts](./docs/MCP_ARCHITECTURE.md).

## Why Findex?

Most automatic file organizers physically move or rename files on disk—which quickly breaks relative imports in codebases, unlinks media assets in video/3D projects, separates `.exe` binaries from their `.dll` files, and leaves dead shortcuts behind.

**Findex** takes a strictly **Zero-Intrusion** approach:

| Dimension | Traditional File Movers | Findex (Zero-Intrusion Virtual Index) |
| :--- | :--- | :--- |
| **Original File Paths** | Moved & renamed; breaks references | **Read-only indexing; never moves or renames files** |
| **Code & Creative Projects** | Flattens thousands of internal files | **Auto-detects & folds projects into atomic protected cards** |
| **Categorization** | One file belongs to only one folder | **Multi-dimensional tags + advanced filters + dynamic Smart Collections** |
| **Real-Time Sync** | Requires manual re-runs | **Built-in Watchdog listener auto-syncs local changes** |
| **OS File Explorer View** | Mutates original folder layout | **Previewable lossless mirror export via `.lnk` shortcuts or hardlinks** |
| **Distribution** | Heavy runtime or manual setup | **Portable single-file Windows EXE (native WebView2) & local web console** |
| **AI Agent Control** | Raw shell scans burn tokens and risk `rm` accidents | **Built-in standard MCP Server (`Findex.exe --mcp`), 21 tiered safe tools + live desktop SSE + Human Approval Inbox** |

---

## AI Agent MCP Workbench

`v1.0.0` ships a zero-dependency standard **MCP (Model Context Protocol) JSON-RPC 2.0 over stdio** server right inside the single portable **`Findex.exe`** (`Findex.exe --mcp` or `python -m app.mcp_server`). Connect **Claude Code, Cursor, T3 Code, Antigravity, Codex**, or any MCP client without buying extra API keys:

- **3-Tier Safety Model (Zero Original File Mutation)**:
  - **L1 Read-Only Perception (12 tools)**: Instant FTS5 search, token-budgeted read-only excerpts for text/code, Office (`.docx/.xlsx/.pptx`), `.zip` trees, folded project `README`s, and image dimensions (enforcing symlink/reparse checks and enabled-mount boundaries), plus duplicate and space reports, version timelines and local auto-tag rules.
  - **L2 Zero-Intrusion Organization (7 tools)**: Batch tagging, batch summary notes (updating Pinyin + FTS5 indexes), batch starring, dynamic Smart Collections, and preview-only lossless mirrors—fully audited with **60-second `Ctrl + Z` / `findex_undo_last_batch` undo**.
  - **L3 Human Approval Inbox (2 tools)**: Agents submit structured multi-step organization and duplicate-review plans via `findex_submit_organization_plan` straight into the desktop inbox for one-click **Apply**, **Reject**, or **field-level conflict-safe Revert** (verifying file identity and preserving subsequent manual edits).
- **Live Desktop SSE Sync**: When Findex desktop is open, MCP proxies through a scoped loopback token (`runtime.json`, owner-only ACL, no system proxies, no 3xx redirects, `request_id` write idempotency) so tags, notes, collections, and proposal badges appear live in the UI. When closed, it seamlessly operates directly on portable `data/findex.db`.
- **One-Click Client Config & Benchmark Vault**: Open **Agent / MCP** in the top bar to copy ready-to-paste configs for Cursor / Antigravity / Claude Code CLI / T3 Code, and use `scripts/create_mcp_benchmark_vault.py` to generate a reproducible 200-file messy vault for demos and multi-model cost benchmarks.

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

## Key Features

### 1. Zero-Intrusion Indexing, Project Folding & Fast Search

- **One-Click Local Machine Intake (Alongside Manual Mounts)**: Open **一键收纳本机资料** from the sidebar or welcome screen to auto-discover Desktop, Documents, Downloads, Pictures, Videos, Music, OneDrive, and non-system data drives. Automatically detects overlaps with existing mounts, filters out Windows system/cache/sensitive credential folders (`Windows`, `AppData`, `.ssh`, etc.), and runs indexing asynchronously in the background with a live progress banner and safe cancellation.
- **FTS5 Full-Text Acceleration & Per-Mount Sync Modes**: Built-in SQLite FTS5 trigram index with automatic trigger sync and composite indexes keeps 100k-scale search responsive. Each mount supports hot-switching between **Realtime watch**, **Scheduled interval (15m–6h)**, and **Manual only**—with data drives defaulting to scheduled sync to avoid whole-drive watcher overhead.
- **Grid & List Views**: Use the grid for thumbnails or the list to compare sizes and modification dates. Click any entry to edit tags, star status, or notes. Preferences (theme, view, sort) persist automatically, and results load in pages of 200.
- **Project Folding**: Automatically detects folders containing markers such as `.git`, `package.json`, `pyproject.toml`, `Cargo.toml`, or `.obsidian` and folds them into single protected items. Turn folding off per mount whenever you want to index internal files.
- **Pinyin & Multi-Path Search**: Built-in zero-dependency Chinese Pinyin table (4,020 characters + polyphone phrases) supports filename, Pinyin full/initials, path, note, and tag search. Copy selected paths with `Ctrl / Cmd + C`, or paste quoted paths from File Explorer back into search to locate those exact files within the active scope.

### 2. Advanced Filters & Dynamic Smart Collections

- **Composable Filters**: Select **筛选** (Filter) beside the search box to combine **extensions** (e.g. `xlsx, csv` — matches any listed extension), **file size bounds**, **modification date range** (last 7/30 days or inclusive local calendar dates), **tag state**, and **note state**. Filters stack with search terms, pasted paths, and sidebar scopes, persisting across folders until cleared or reloaded.
- **Smart Collection Editor**: Create, edit, or duplicate saved rule views directly from the sidebar (editing a duplicate never alters the original). Rules support categories, extensions, filename/path substrings, file size range, rolling modification days, files-only/projects-only, starred state, note state, and tags (including tag names with commas, with automatic mutual exclusion against "untagged").
- **Live Preview & Non-Destructive Refresh**: Editing rules evaluates live against the entire index—showing total matches and up to 8 most recently modified samples—without applying active search or temporary filters. Saving refreshes the active list while keeping your current search and filters intact. Only rules are saved; original files remain untouched.

### 3. Spacebar QuickLook Preview

Press **`Space`** (or double-click) on any item to open a full-size preview overlay and step through loaded items with **`←` / `→`**:

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="Spacebar QuickLook Preview" width="94%" />
</div>

- **Media, PDF, Code & Isolated HTML Preview**: Preview images, audio, video, PDFs, code, and project trees. HTML opens as source code with an optional isolated static preview (up to 64 KiB, no scripts, no external resources).
- **Read-Only Office QuickLook (`.docx` / `.xlsx` / `.pptx`)**:
  - Extracts Word paragraphs and tables, Excel sheets, and PowerPoint slide text with sheet/slide switching and one-click excerpt copy. Never executes macros, recalculates formulas, or reproduces images/final print layout.
  - **Formatted / Raw Excel Toggle**: Offers formatted vs. raw display for common dates (YYYY-MM-DD), times, percentages, decimals, thousands separators, and zero padding (formulas show cached values; complex formats fall back to raw). Search and copy follow the selected mode and display the cell address.
  - **Cross-Page Find**: Press `Ctrl / Cmd + F` to search across sheets and slides (`Enter` / `Shift + Enter` to step through matches, `Esc` to stay on the current page).
  - **Safety Limits**: Up to 64 MiB per file, 4 MiB per XML part, 10 MiB total XML, ~65,536 extracted characters (first 10 visible sheets × 60 non-empty rows × 16 columns, or first 30 visible slides).
- **Read-Only ZIP Directory QuickLook**:
  - Browse nested folders, uncompressed sizes, entry counts, and encryption flags without extracting or executing archive contents. Uses a GBK fallback for legacy Chinese filenames without UTF-8 flags.
  - Press `Ctrl / Cmd + F` to search paths and filenames across folders (space-separated keywords) and jump directly to a match's parent folder with highlighting.
  - **Safety Limits**: Central directory ≤ 2 MiB, up to 2,000 listed entries and 131,072 total path characters; excessively deep, long, or unsafe paths are skipped.

### 4. Undoable Batch Operations & Read-Only Health Checkup

- **Safe Batch Edits**: Multi-select supports batch star, batch tags (add / remove / replace), and batch mirror export (up to 5,000 items and 200 tags per operation). Replacing or clearing tags requires confirmation. Batch star and tag changes can be undone within **60 seconds via `Ctrl / Cmd + Z`**, preserving manual/automatic tag sources while skipping missing, replaced, or concurrently modified entries.
- **Read-Only Duplicate & Space Checkup**: Head/tail fingerprinting narrows candidates before full **SHA-256** verification. The initial pass checks up to the 100 largest groups with an on-demand full check (unverified files are excluded from confirmed duplicates), alongside Top 20 largest files and protected projects.
- **Filter, Compare & Export CSV**: Filter duplicate groups by name or path, sort by estimated redundancy, single-file size, or copy count, and expand a group to compare sibling copies. Copy-paths and CSV export cover all matching rows (including collapsed groups) while excluding extra comparison rows. Review full local paths in exported CSV files before sharing.

### 5. Built-In Folder Browser & Lossless Windows Mirror Export

- **In-App Local Folder Browser**: Browse drives, subdirectories, and quick local folders right inside the app, with an optional native system folder dialog fallback.
- **Two-Step Previewable Mirror Export**: Choose **导出镜像** (Export mirror) → **预览导出** (Preview) to review match counts and output destination before confirming. Toolbar export covers **all matches** for the current filters (not just loaded rows); batch export covers selected items. Supports Windows `.lnk` shortcuts or same-drive hardlinks (up to 5,000 items), rejecting destinations that overlap mounted folders.
- **Hardlink Caution**: Hardlinks are not backups—editing a hardlink modifies the original file. Use a fresh output directory if an older mirror lacks a local receipt or its manifest changed.

---

## Quick Start

### Option 1: Download Portable Windows EXE (Recommended)

No Python or Node.js required. Download the standalone **`Findex.exe`** (~25 MB) from **[GitHub Releases](https://github.com/Daizhdd/findex/releases/latest)** and double-click to launch:

- **Native Desktop Window**: Runs inside a native Windows window powered by the built-in Edge WebView2 runtime with no console window; closing the window cleanly stops the local server and file watcher. On first launch, choose **一键收纳本机资料** (One-Click Local Intake) to auto-discover personal folders and non-system data drives (drives default to 30-minute scheduled sync to stay lightweight).
- **Portable Data Folder**: Stores the SQLite index, thumbnails, and UI preferences in a sibling `data\` folder next to `Findex.exe`.
- **Automatic Port Fallback**: Prefers `127.0.0.1:8765` and automatically binds an ephemeral loopback port if `8765` is busy.

### Option 2: One-Command Launch from Source (Windows)

Prerequisites: **Python 3.11+** and **Node.js 20+**.

```powershell
git clone https://github.com/Daizhdd/findex.git
cd findex
.\start.ps1
```

Run in a non-admin PowerShell session permitting local scripts. Use `.\start.ps1 -PrepareOnly` to build without serving, or `-Rebuild` to refresh dependencies and rebuild. Open **http://127.0.0.1:8765**, mount a folder, and press `Ctrl + K` to search. See [Local Access Guide](./docs/local-access.md) for loopback and same-origin details.

> Unmounting keeps original files untouched, but removes the folder's index entries, stars, tag links, and notes.

### Option 3: Build the Portable EXE Locally

```powershell
.\packaging\build_exe.ps1
```

Builds the frontend, generates the multi-resolution app icon, and outputs a standalone single-file `dist\Findex.exe`.

### Option 4: Development Mode & Tests

```bash
# 1. Backend API (port 8765)
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8765 --no-proxy-headers

# 2. Frontend dev server (port 5173, proxies /api to 8765)
cd frontend
npm ci
npm run dev

# 3. In a separate terminal, set FINDEX_DATA_DIR to a temporary directory before testing
cd backend
pytest -v
```

The v2.0.0 Windows run passed 360 tests and skipped one directory symlink test due to permissions. The production main bundle was 485.63 kB. After building the frontend, use Playwright and Chrome to run `python scripts/check_v2_release.py` from the repository root. It checks grouping, text and Word comparisons, marking, undo, command navigation, Quick Look, themes and file and folder timestamps at 1360px and 390px with a temporary index. For local rules and folder navigation, use `scripts/check_auto_tag_rules.py` and `scripts/check_folder_browser.py`.

This run covered the source and production frontend build. It did not rebuild or overwrite `dist/Findex.exe`. Windows packaging is planned after merging into `main`.

---

## Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Ctrl / Cmd + K` | Toggle the command palette. Use arrows, Enter and Esc to navigate. |
| `/` | Focus search (filenames, Chinese Pinyin full/initials, paths, notes, tags) |
| `Ctrl + B` | Toggle sidebar |
| `Enter` | From search, jump to the first result; on a file, open details |
| Arrow keys, `Home` / `End` | Move focus or jump to the first / last loaded item |
| `Ctrl / Cmd + Click` | Toggle multi-select to show the floating batch bar |
| `Shift + Click` | Select a contiguous range of loaded items |
| `Ctrl / Cmd + A` | Select all loaded items in the current view |
| `Ctrl / Cmd + C` | Copy selected full paths in display order (paste back into search for exact lookup) |
| `Ctrl / Cmd + Z` | Undo the last batch star/tag edit within 60 seconds (text fields keep native undo) |
| `Space` or double-click | Open QuickLook preview (`←` / `→` to browse adjacent files) |
| `Ctrl / Cmd + F` | Find inside Office or ZIP QuickLook (`Enter` / `Shift + Enter` to step through matches) |
| `Esc` | Clear search or selection, or close active preview, drawer, or dialog |

<sub>All tabs share a single undo record, which expires on the next batch edit or server restart. Mirror exports cannot be undone.</sub>

---

## Architecture

```mermaid
flowchart LR
    FS["Local Filesystem (Read-Only)"] --> Scan["Scanner + Project Folding"]
    FS --> Watch["Watchdog Live Sync"]
    Scan --> DB["Local SQLite FTS5 Index"]
    Watch --> DB
    DB --> API["FastAPI Local Server (Same-Origin Guard + SSE)"]
    MCP["AI Agent / MCP Client (Findex.exe --mcp)"] -->|Loopback Token Proxy / Offline DB| API
    API --> UI["React 19 + Tailwind CSS Console & Proposal Inbox"]
    API --> Desktop["Windows Desktop EXE (WebView2 Portable)"]
    API --> Preview["Read-Only Previews (Office / ZIP / Media / HTML)"]
    API --> Action["Safe OS Actions (Open / Reveal / Lossless Mirror)"]
```

### Project Layout

```text
findex/
├── AGENTS.md                   # Project memory, architecture notes, and verified gotchas
├── start.ps1                   # Windows one-command setup & launch script
├── packaging/
│   ├── build_exe.ps1           # Windows portable single-file EXE build script
│   ├── make_icon.py            # Multi-resolution app icon generator
│   └── requirements-desktop.txt
├── backend/
│   ├── desktop.py              # Native Windows WebView2 desktop launcher
│   ├── requirements.txt
│   ├── app/                    # FastAPI app, SQLite FTS5 DB, MCP server & 21 tools, SSE hub, discovery, previews, undo
│   └── tests/                  # 24 test modules, 322 automated tests
├── frontend/
│   └── src/                    # React 19 + Tailwind v4 workbench UI + Agent MCP Workbench & Proposal Inbox
├── scripts/
│   ├── check_auto_tag_rules.py # Isolated rule, scan and undo checks with Playwright and Chrome
│   ├── check_folder_browser.py # Isolated folder navigation checks with Playwright and Chrome
│   └── create_mcp_benchmark_vault.py  # Reproducible 200-file messy vault generator for demos & benchmarks
└── docs/
    ├── MCP_ARCHITECTURE.md     # MCP Agent workbench architecture & API contract
    ├── local-access.md         # Localhost & same-origin access guide
    ├── AI_ARCHITECTURE.md      # Pluggable AI extension blueprint
    └── screenshots/            # Documentation screenshots
```

---

## v1.9.0 · Custom local auto-tag rules

Open **标签 → 自动规则 → 新建规则** in the sidebar and choose or create a target tag. For example, tag quarterly reports by choosing a mounted folder, entering `Finance/Reports`, listing `xlsx, pdf` as extensions and entering “quarterly” in the filename field.

- Conditions combine with AND. Within a category or extension list, any selection matches. You can also filter by relative path, inclusive byte limits, files or folded projects. A subfolder requires a mount. Clear **含下级子目录** to match only its direct children.
- **预览命中** uses a read-only index snapshot to show matches, new assignments, skipped assignments and up to 12 samples. Rules use local metadata only, with no file content reads or cloud API calls. Disabled mounts and missing entries are excluded.
- **保存规则** enables matching during scans when the switch is on. To tag existing entries now, choose **保存并补标**, **立即运行** or **运行全部启用规则**. Overlapping rules add each entry/tag pair once and preserve manual assignments.
- Use **Ctrl + Z** within 60 seconds to undo the latest manual run. An enabled rule can add the tag again on a later scan. Disabling or deleting a rule leaves existing tags intact. Merging tags and undoing a merge also redirect the rules. Referenced tags cannot be deleted directly.

## v1.8.0 · Browse indexed folders

Select a mount in the sidebar, then open a subfolder or use the breadcrumb trail to return to any parent. The drive icon jumps to the mount root. Folders are ordered by size. Each shows the number and total size of matching entries throughout its branch.

- **含子目录** includes descendants by default. **仅当前层** lists only files and folded projects directly in the current folder. Matching subfolders stay available for navigation. Browsing uses a read-only index snapshot and never triggers a scan. Empty folders, missing entries and branches without matches are omitted.
- **Saved searches** remember the path and depth setting. Cross-page selection, batch edits, CSV inventories and mirror previews use the same scope. For example, selecting entries in `docs` leaves `docs-2026` untouched.
- In **Space analysis → Top 10 top-level folders**, choose a folder to see its entire branch. Choose **（根目录）** to see only entries directly under the mount root.

## v1.7 · Missing records and annotation recovery

Open **空间分析 → 查看失联档案** or the menu for a mounted folder. Search old paths, tags and notes for entries no longer included after a complete scan. Matches are suggested by file size and quick fingerprint. Files above 64 KiB must also share a modification time, and middle bytes are not compared. Empty files and folded projects are excluded.

Review the target before applying. Only the selected file is checked on disk. Existing notes and the old record are preserved. The latest batch can be undone within 60 seconds. This recovers index annotations, not deleted file contents. Back up annotations before removing a mount.

## v1.6 · Portable annotations

Choose **备份与迁移** to download a plain-text `.findexpack` containing selected stars, notes and tag assignments. On the other machine, mount and scan the corresponding folder, choose **从备份恢复**, and review the proposed changes. Use **目录间迁移** for two folders already mounted on the same computer.

Each package holds up to 10,000 records or 16 MiB. It includes relative paths and index fingerprints. Store it privately and import only trusted packages. Original files, AI summaries, automatically generated scanner tags, document excerpts and API credentials are excluded.

Matching uses relative paths, indexed sizes and quick fingerprints, plus modification times for empty files and files over 64 KiB. Folded projects use type, size, file count and timestamp. No byte-for-byte verification is performed. Restore adds missing values and preserves existing notes. Previews expire after five minutes. Undo the last batch within 60 seconds. Subsequent edits are protected.

## v1.5 · Space Insights (Read-Only Index Analytics)

Open **空间分析** from the sidebar to inspect storage usage from a single consistent SQLite read snapshot—zero disk scanning and zero file mutation:

- **Dual Metric Toggle**: Switch instantly between **storage bytes** and **item count** across summary KPIs (active files & folded projects, ≥100 MB large items, untagged items, starred items, plus missing-entry protection notice).
- **Interactive Drill-Down Charts**: Explore stacked **category breakdown**, **per-mount usage**, **6-tier size buckets**, **Top 12 file extensions**, **Top 10 top-level folders**, **12-month modification trend**, and **age/cold-data tiers**. Clicking any card, bar, or month opens the exact filtered file list with matching counts.

## v1.4 · QuickLook matches

Open a document search result with Space. Text, CSV/TSV and Office previews locate the first matching term in the preview. PDFs show the indexed excerpt above the viewer. Use Ctrl+F to find text and Enter / Shift+Enter to step between matches.

Text previews support UTF-8, GB18030 and BOM-marked UTF-16/32. CSV/TSV previews switch between raw text and a read-only table. Leading zeros, quoted values and multiline fields stay intact. The preview reads up to 64 KiB, and tables are limited to 300 rows, 40 columns and 6,000 populated field slots.

## v1.3 · Tag management and CSV inventories

Use the pencil next to Tags to create, rename, recolor or merge tags and remove unused ones. Preview affected links, collections and saved scopes. The last edit, merge or removal can be undone for 60 seconds if related records are unchanged. Automatic scanner rules follow renamed and merged tags.

Use **导出清单** next to the sort controls to download a UTF-8 CSV for all matches (up to 100,000) or selected items (up to 5,000). Exports are capped at 64 MiB. Absolute paths, notes and summaries are opt-in. Document excerpts are excluded.

## v1.2 · Local document search and cross-page selection

Open **搜索工具 → 正文索引** to opt in per folder. Search with `正文:"release notes"` for a phrase or `正文:release notes` for both words. Matches appear in context. Other prefixes cover filenames (`文件名:`), notes (`备注:`), tags (`标签:`) and summaries (`摘要:`). Save a search to reopen its scope, filters and sort order from the sidebar.

Excerpts stay in the local SQLite database as plain text. They are limited to 20,000 characters per file and 64 MiB of text per mounted folder. Supported formats include text, Markdown, CSV/TSV, modern Office documents and the first five pages of PDFs up to 24 MiB. PDF extraction requires pypdf in source mode. Changed files need a manual index update. Clearing the index does not securely erase disk history.

Explicitly select up to 5,000 matching items across pages. Preview batch note changes before applying them. Conflicting changes invalidate the preview. Undo the last batch within 60 seconds.

## v1.1 · Optional AI enrichment and Windows tray

Open **智能整理** from the toolbar, multi-selection or file details. Choose DeepSeek, OpenAI or a compatible HTTPS endpoint, enter your provider key and grant access per folder. No local model is required. Analysis is off by default. Expand a file after estimation to check the exact excerpt before confirming. Provider charges may apply. Search summaries separately from manual notes, review tags, or enable confidence-based acceptance. A batch can be rolled back from its history.

Right-click the tray icon to enable close-to-tray or sign-in startup. Both are off by default. A second launch with the same data directory restores the existing desktop window. See the [usage and privacy guide in Chinese](./docs/V1_1.md).

## Roadmap

- [x] Zero-intrusion SQLite index + Watchdog real-time background sync
- [x] Automatic project folding protection (Git / Node / Python / Rust / Obsidian / portable apps)
- [x] Virtual auto-categorization + multi-dimensional tags + Chinese Pinyin search
- [x] Composable advanced filters (extensions, size, modification dates, tags, notes)
- [x] Visual Smart Collection editor (edit, duplicate, live 8-item preview, full rule form)
- [x] Spacebar QuickLook (media, isolated HTML, Office cross-page search, read-only ZIP browser)
- [x] Read-only Health Checkup (SHA-256 deduplication, filtering, comparison, CSV export, top files)
- [x] Batch tagging & starring with 60-second `Ctrl + Z` undo and replace confirmation
- [x] Previewable lossless Windows mirror export (`.lnk` shortcuts / same-drive hardlinks)
- [x] Standalone portable Windows desktop EXE (Edge WebView2 native window)
- [x] One-click local machine intake wizard with system-noise filtering and async scan progress bar
- [x] SQLite FTS5 trigram full-text acceleration and per-mount realtime / interval / manual sync modes
- [x] **Findex MCP Agent Workbench (v1.0.0)**: 19 L1/L2/L3 safe tools, zero-dependency `Findex.exe --mcp`, live desktop SSE sync, and Human Approval Proposal Inbox with conflict-safe field-level revert
- [x] System tray residency, single-instance guard and optional launch at login
- [x] API-based summaries, tag review, optional automatic tagging and per-batch rollback
- [x] Two-character Chinese search index, independent search snapshots and incremental sync for file edits
- [x] Opt-in local document search, saved queries, cross-page selection and reversible batch notes
- [x] Version families, read-only comparisons, command palette and MCP Server 2.0 with 21 tools

---

## Contributing & License

Issues and Pull Requests are welcome! Please check [CONTRIBUTING.md](./CONTRIBUTING.md) before submitting changes.

Released under the [MIT License](./LICENSE).
