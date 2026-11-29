from __future__ import annotations

from .config import CATEGORY_EXTENSIONS

EXT_TO_CATEGORY: dict[str, str] = {}
for _cat, _exts in CATEGORY_EXTENSIONS.items():
    for _ext in _exts:
        EXT_TO_CATEGORY[_ext] = _cat


def classify_extension(ext: str, is_project: bool = False) -> str:
    if is_project:
        return "project"
    return EXT_TO_CATEGORY.get(ext.lower(), "other")


# Lightweight deterministic keyword rules for optional auto-tagging
AUTO_TAG_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (("发票", "invoice", "receipt", "账单"), "发票账单", "#B87D18"),
    (("简历", "resume", "cv"), "简历资料", "#2B6496"),
    (("截图", "screenshot", "wx_camera", "微信图片", "snipaste"), "截图记录", "#7D4E8D"),
    (("合同", "协议", "contract"), "合同协议", "#A63A3A"),
    (("壁纸", "wallpaper"), "壁纸素材", "#2F7A57"),
]


def suggest_auto_tags(name: str, ext: str, is_project: bool, project_type: str) -> list[tuple[str, str]]:
    tags: list[tuple[str, str]] = []
    lower_name = name.lower()
    for keywords, tag_name, color in AUTO_TAG_RULES:
        if any(k in lower_name for k in keywords):
            tags.append((tag_name, color))
    if ext.lower() == ".ipynb":
        tags.append(("Notebook", "#2B6496"))
    elif ext.lower() == ".blend":
        tags.append(("Blender 3D", "#C85A32"))
    if is_project and project_type:
        label_map = {
            "git": ("Git 仓库", "#2F7A57"),
            "node": ("Node 工程", "#2F7A57"),
            "python": ("Python 工程", "#2B6496"),
            "rust": ("Rust 工程", "#B87D18"),
            "obsidian": ("Obsidian 知识库", "#7D4E8D"),
            "video-project": ("剪辑工程", "#C85A32"),
            "portable-app": ("独立软件", "#5B6470"),
        }
        if project_type in label_map:
            tags.append(label_map[project_type])
    return tags
