<div align="center">

# Findex · 拾序

**Zero-Intrusion Local File Indexing & Virtual Classification Workbench**

*Keep every original file untouched with 0% risk of broken references. Organize scattered local folders through virtual categories, smart project folding, multi-dimensional tags, and instant QuickLook previews.*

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

</div>

---

## Why Findex?

Most automatic file organizers physically move or rename files on disk—which quickly breaks relative imports in codebases, unlinks media assets in video/3D projects, separates `.exe` binaries from their `.dll` files, and leaves dead shortcuts behind.

**Findex** takes a strictly **Zero-Intrusion** approach:

| Dimension | Traditional File Movers | Findex (Zero-Intrusion Virtual Index) |
| :--- | :--- | :--- |
| **Original File Paths** | Moved & renamed; breaks references | **100% untouched on disk, zero broken links** |
| **Code & Creative Projects** | Flattens thousands of internal files | **Auto-detects & folds projects into atomic protected cards** |
| **Categorization** | One file belongs to only one folder | **Multi-dimensional tags + dynamic rule-based Smart Collections** |
| **Real-Time Sync** | Requires manual re-runs | **Built-in Watchdog listener auto-syncs local changes** |
| **OS File Explorer View** | Mutates original folder layout | **Optional lossless mirror export via `.lnk` shortcuts or hardlinks** |

---

## Key Features

### 1. Editorial Light & Charcoal Dark Themes + Smart Project Folding
Automatically recognizes `.git`, `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `.obsidian`, video project directories, and portable apps (`.exe` + `.dll`), folding each into a single protected project card instead of flooding your view with thousands of internal files.

<table>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/hero-light.png" alt="Warm Archival Paper Light Theme" />
      <p align="center"><sub>Warm Archival Paper Theme · Auto Categories & Folded Projects</sub></p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/hero-dark.png" alt="Charcoal Dark Theme with Detail Drawer" />
      <p align="center"><sub>Charcoal Dark Theme · Slide-out Preview, Tags & Local Notes</sub></p>
    </td>
  </tr>
</table>

### 2. Spacebar QuickLook Preview (with Static HTML Preview)
Press **`Space`** on any item to launch a full-size preview overlay and flip through images, audio, video, PDFs, code, or project trees using **`← / →`**. HTML opens as source code. The optional isolated static view displays up to 64 KiB without scripts or external resources.

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="Spacebar QuickLook Preview" width="94%" />
</div>

### 3. Read-Only Health Checkup Center
Head/tail fingerprinting narrows duplicate candidates before full **SHA-256** verification. The initial pass checks up to 100 groups, largest first; choose a full check to verify the rest. Unverified files are not counted as confirmed duplicates.

<div align="center">
  <img src="./docs/screenshots/health-checkup.png" alt="Read-Only Health Checkup Center" width="94%" />
</div>

### 4. In-App Local Folder Browser & Lossless Mirror Export
Preview the current selection before exporting Windows shortcuts or same-drive hardlinks. The target cannot overlap a mounted directory. Narrow the filters if more than 5,000 items match. Use a new output folder if a previous mirror lacks a local record or its manifest changed.

**Hardlinks are not backups.** Editing a hardlink changes the original file.

<table>
  <tr>
    <td width="50%">
      <img src="./docs/screenshots/folder-browser.png" alt="In-App Visual Folder Browser" />
      <p align="center"><sub>Built-in Local Folder Browser with Breadcrumbs & Quick Places</sub></p>
    </td>
    <td width="50%">
      <img src="./docs/screenshots/mirror-export.png" alt="Windows Lossless Mirror Export" />
      <p align="center"><sub>Lossless Classification Mirror Export (.lnk / Hardlink)</sub></p>
    </td>
  </tr>
</table>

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
| `/` or `Ctrl + K` | Focus global search (filename, path, notes, tags) |
| `Space` | Toggle QuickLook full preview for the selected item |
| `←` / `→` | Step to previous / next item (`↑` / `↓` also supported in QuickLook) |
| `Esc` | Close QuickLook modal or Detail Drawer |
| `Double-click` | Open QuickLook preview directly |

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
