"""校验发布 tag 与版本号一致，并从 CHANGELOG.md 提取该版本的更新说明。

用法：
    .venv\\Scripts\\python.exe scripts\\release_notes.py v1.0.0 --output release_notes.md

发版时使用：GitHub Actions 的 Release 工作流会把生成的 release_notes.md 作为 Release 正文，
软件内「检查更新」弹窗展示的「更新说明」就是这段内容。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def _force_utf8_console() -> None:
    """Windows 控制台 / GitHub Actions 默认 cp1252 时 print 中文会抛 UnicodeEncodeError；统一改用 UTF-8。"""
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


_force_utf8_console()

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.version import VERSION  # noqa: E402


def extract_section(changelog: str, version: str) -> str:
    """取出 `## [version]`（或 `## version`）到下一个二级标题之间的小节内容。"""
    pattern = re.compile(
        r"^## \[?" + re.escape(version) + r"(?:\]|\s|$).*?$(.*?)(?=^## |\Z)",
        re.M | re.S,
    )
    match = pattern.search(changelog)
    return match.group(1).strip() if match else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成 Vellora 发布说明")
    parser.add_argument("tag", help="发布 tag，例如 v1.0.0")
    parser.add_argument("--output", "-o", default="release_notes.md")
    args = parser.parse_args(argv)

    tag = args.tag.strip()
    version = tag.lstrip("vV")
    if version != VERSION:
        print(
            f"错误：tag {tag} 与 backend/app/version.py 的 VERSION={VERSION} 不一致，请先修改版本号并提交。",
            file=sys.stderr,
        )
        return 1
    changelog_path = ROOT / "CHANGELOG.md"
    if not changelog_path.exists():
        print("错误：缺少 CHANGELOG.md", file=sys.stderr)
        return 1
    notes = extract_section(changelog_path.read_text(encoding="utf-8"), VERSION)
    if not notes:
        print(f"错误：CHANGELOG.md 中找不到版本 {VERSION} 的更新说明。", file=sys.stderr)
        return 1
    out = Path(args.output)
    if not out.is_absolute():
        out = ROOT / out
    out.write_text(f"## Vellora {tag}\n\n{notes}\n", encoding="utf-8")
    print(f"已生成更新说明（{len(notes)} 字符）：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
