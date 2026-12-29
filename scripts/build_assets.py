"""生成数据文件：导入模板与示例工作簿。

用法：
    .venv\\Scripts\\python.exe scripts\\build_assets.py
"""
from __future__ import annotations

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
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.container import build_container  # noqa: E402


def main() -> None:
    settings = get_settings()
    container = build_container(settings)
    settings.template_dir.mkdir(parents=True, exist_ok=True)
    template_bytes = container.export_service.build_import_template()
    target = settings.template_dir / "product_import_template.xlsx"
    target.write_bytes(template_bytes)
    print(f"已生成导入模板：{target}（{len(template_bytes)} bytes，含 6 条示例数据）")


if __name__ == "__main__":
    main()
