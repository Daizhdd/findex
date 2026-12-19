from __future__ import annotations

import os
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR.parent)) if IS_FROZEN else BASE_DIR.parent
FRONTEND_DIST_DIR = BUNDLE_DIR / "frontend" / "dist"
DATA_DIR = Path(os.environ.get("FINDEX_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = DATA_DIR / "findex.db"
THUMB_DIR = DATA_DIR / "thumbs"

# Directories ignored globally during scanning to avoid noise and performance degradation
DEFAULT_IGNORE_DIRS: set[str] = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    "dist",
    "build",
    "target",
    "$RECYCLE.BIN",
    "System Volume Information",
    ".idea",
    ".vscode",
    "Thumbs.db",
}

# Extra noise & sensitive directories ignored automatically during whole-drive / machine-wide intake
WHOLE_DRIVE_IGNORE_DIRS: tuple[str, ...] = (
    "Windows",
    "Program Files",
    "Program Files (x86)",
    "ProgramData",
    "AppData",
    "Recovery",
    "PerfLogs",
    "MSOCache",
    "WindowsApps",
    "WpSystem",
    "Config.Msi",
    "OneDriveTemp",
    "$WinREAgent",
    "System Volume Information",
    "$RECYCLE.BIN",
    "SteamLibrary",
    "Epic Games",
    "Cache",
    "Code Cache",
    "GPUCache",
    "CrashDumps",
    ".ssh",
    ".gnupg",
    ".aws",
    ".kube",
    ".docker",
    ".azure",
)

SENSITIVE_USER_IGNORE_DIRS: tuple[str, ...] = (
    "AppData",
    ".ssh",
    ".gnupg",
    ".aws",
    ".kube",
    ".docker",
    ".azure",
)

# File extensions or prefixes skipped because they are temporary / lock files
TEMP_FILE_EXTENSIONS: set[str] = {
    ".tmp",
    ".temp",
    ".crdownload",
    ".part",
    ".download",
    ".lock",
}

TEMP_FILE_PREFIXES: tuple[str, ...] = ("~$", ".~")

# Project folder markers: if a subdirectory contains any of these, it is folded as a single unit
PROJECT_MARKER_FILES: dict[str, str] = {
    ".git": "git",
    "package.json": "node",
    "pyproject.toml": "python",
    "setup.py": "python",
    "Cargo.toml": "rust",
    "go.mod": "go",
    ".obsidian": "obsidian",
    "pom.xml": "java",
    "build.gradle": "java",
    "draft_content.json": "video-project",
    "CMakeLists.txt": "cpp",
}

PROJECT_MARKER_EXTS: dict[str, str] = {
    ".sln": "dotnet",
    ".csproj": "dotnet",
    ".prproj": "video-project",
    ".aep": "video-project",
    ".xcodeproj": "apple",
}

# Category extension map
CATEGORY_EXTENSIONS: dict[str, set[str]] = {
    "image": {
        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico",
        ".tiff", ".tif", ".avif", ".heic", ".raw", ".cr2", ".nef", ".dng",
    },
    "document": {
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
        ".md", ".markdown", ".txt", ".rtf", ".csv", ".tsv", ".epub",
        ".odt", ".ods", ".odp", ".pages", ".numbers", ".key",
    },
    "video": {
        ".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".ts",
    },
    "audio": {
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma", ".opus", ".mid", ".midi",
    },
    "code": {
        ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".htm", ".css", ".scss",
        ".less", ".json", ".yaml", ".yml", ".toml", ".xml", ".sql", ".sh",
        ".ps1", ".bat", ".cmd", ".c", ".cpp", ".h", ".hpp", ".rs", ".go",
        ".java", ".kt", ".swift", ".rb", ".php", ".ipynb", ".vue", ".svelte",
        ".ini", ".cfg", ".env",
    },
    "design": {
        ".blend", ".blend1", ".psd", ".ai", ".fig", ".sketch", ".xd",
        ".c4d", ".fbx", ".obj", ".glb", ".gltf", ".stl", ".dwg", ".dxf",
        ".prproj", ".aep", ".indd",
    },
    "archive": {
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".tgz", ".iso",
    },
    "installer": {
        ".exe", ".msi", ".msix", ".appx", ".dmg", ".pkg", ".deb", ".rpm", ".apk",
    },
}

CATEGORY_META: dict[str, dict[str, str]] = {
    "project": {"label": "工程项目", "description": "已自动折叠保护的完整工程与独立目录"},
    "image": {"label": "图片素材", "description": "照片、截图、插画与矢量图"},
    "document": {"label": "文档资料", "description": "PDF、Office 文档、笔记与表格"},
    "design": {"label": "设计 & 3D", "description": "Blender、PS、CAD、模型与创作源文件"},
    "code": {"label": "代码 & 页面", "description": "脚本、Notebook、HTML 原型与配置文件"},
    "video": {"label": "视频影像", "description": "录屏、剪辑成片与影视素材"},
    "audio": {"label": "音频声音", "description": "音乐、配音、WAV 与音效素材"},
    "archive": {"label": "压缩归档", "description": "ZIP、RAR、7Z 与镜像包"},
    "installer": {"label": "程序安装", "description": "安装包与可执行文件"},
    "other": {"label": "其他文件", "description": "未归入预设类型的其他文件"},
}

TEXT_PREVIEW_EXTS: set[str] = {
    ".txt", ".md", ".markdown", ".json", ".yaml", ".yml", ".toml", ".xml",
    ".csv", ".tsv", ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".htm",
    ".css", ".scss", ".sql", ".sh", ".ps1", ".bat", ".ini", ".cfg", ".log",
    ".rs", ".go", ".java", ".c", ".cpp", ".h", ".ipynb", ".svg",
}

DEFAULT_SMART_COLLECTIONS = [
    {
        "name": "3D 与创意原型",
        "icon": "sparkles",
        "description": "集中展示 Blender 工程、HTML 交互原型与设计源文件",
        "rules": {"exts": [".blend", ".html", ".htm", ".svg", ".psd", ".fig", ".glb", ".gltf"]},
    },
    {
        "name": "最近 7 天新增",
        "icon": "clock",
        "description": "近一周内修改或新增的所有文件与项目",
        "rules": {"modified_within_days": 7},
    },
    {
        "name": "大体积文件 (> 10MB)",
        "icon": "hard-drive",
        "description": "快速定位占用空间较大的媒体、音频或安装包",
        "rules": {"min_size": 10 * 1024 * 1024, "only_projects": False},
    },
    {
        "name": "受保护工程项目",
        "icon": "folder-git",
        "description": "所有自动折叠保护的代码仓库与创作工程目录",
        "rules": {"only_projects": True},
    },
]
