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

### 2. Spacebar QuickLook Preview (with Live HTML Render Toggle)
Press **`Space`** on any item to launch a full-size preview overlay and flip through images, audio, video, PDFs, code, or project trees using **`← / →`**. For `.html` / `.htm` files, toggle effortlessly between **Live Rendered View** and **Source Code**.

<div align="center">
  <img src="./docs/screenshots/quicklook-preview.png" alt="Spacebar QuickLook Preview" width="94%" />
</div>

### 3. Read-Only Health Checkup Center
Uses fast head/tail block fingerprinting followed by exact **SHA-256** verification to surface true duplicate files and Top 20 largest files—strictly read-only, never deleting anything without your action.

<div align="center">
  <img src="./docs/screenshots/health-checkup.png" alt="Read-Only Health Checkup Center" width="94%" />
</div>

### 4. In-App Local Folder Browser & Lossless Mirror Export
Browse drives and subdirectories right inside the UI when mounting folders, and optionally export any virtual category or Smart Collection into a standalone Windows mirror directory powered by `.lnk` shortcuts or same-drive hardlinks.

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
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Open **http://127.0.0.1:8765** in your browser once the server starts.

### Development Mode

```bash
# Backend (port 8765)
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8765

# Frontend (port 5173, proxies /api to 8765)
cd frontend
npm install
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
