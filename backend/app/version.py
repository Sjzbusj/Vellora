"""应用版本与发布来源常量。

发版时只需要改这里的 __version__ 与仓库根目录的 CHANGELOG.md，然后打 tag（例如 v1.0.1），
GitHub Actions 会构建 exe 并创建 Release（更新说明来自 Release 正文里粘贴的 CHANGELOG 段落）。
软件内的「检查更新」读取的就是本仓库最新 Release。
"""
from __future__ import annotations

APP_NAME = "Vellora"
APP_TAGLINE = "跨境选品工作台"
VERSION = "1.0.0"

GITHUB_REPO = "Sjzbusj/Vellora"
GITHUB_URL = f"https://github.com/{GITHUB_REPO}"
DEFAULT_UPDATE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"

__all__ = [
    "APP_NAME",
    "APP_TAGLINE",
    "VERSION",
    "GITHUB_REPO",
    "GITHUB_URL",
    "DEFAULT_UPDATE_URL",
]
