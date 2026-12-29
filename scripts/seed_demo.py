"""初始化示例数据：仅当产品库为空时，导入模板中的 6 条示例产品。

用法：
    .venv\\Scripts\\python.exe scripts\\seed_demo.py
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
    existing, total = container.product_repo.list(limit=1, offset=0)
    if total > 0:
        print(f"产品库已有 {total} 个产品，跳过示例数据导入（不会覆盖已有数据）。")
        return

    settings.template_dir.mkdir(parents=True, exist_ok=True)
    template_bytes = container.export_service.build_import_template()
    (settings.template_dir / "product_import_template.xlsx").write_bytes(template_bytes)
    result = container.import_service.process("product_import_template.xlsx", template_bytes, dry_run=False)
    print(
        f"示例数据导入完成：批次 #{result.batch_id}，有效 {result.valid_rows} 行，"
        f"导入 {result.imported_rows} 行，错误 {result.error_rows} 行。"
    )
    if result.errors:
        for err in result.errors:
            print(f"  第 {err['row']} 行 [{err['field']}] {err['message']}")


if __name__ == "__main__":
    main()
