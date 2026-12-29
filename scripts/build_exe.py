"""构建 Windows 单文件 exe（PyInstaller onefile）。

用法：
    .venv\\Scripts\\python.exe scripts\\build_exe.py            # 构建当前版本并生成发布资产副本
    .venv\\Scripts\\python.exe scripts\\build_exe.py --no-copy  # 只产出 dist/Vellora.exe

依赖：PyInstaller（仅打包时需要，见 requirements-build.txt）

产物：
    dist/Vellora.exe                          单文件程序（双击运行，自动打开浏览器）
    dist/Vellora-v{版本}-win-x64.exe          同名副本，作为 GitHub Release 的下载资产
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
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


def main() -> int:
    parser = argparse.ArgumentParser(description="构建 Vellora 单文件可执行程序")
    parser.add_argument("--name", default="Vellora")
    parser.add_argument("--no-copy", action="store_true", help="不生成带版本号的发布资产副本")
    args = parser.parse_args()

    if os.name != "nt":
        print("提示：当前不是 Windows，PyInstaller 只能构建当前平台的二进制（GitHub Actions 的 windows runner 会构建 .exe）。")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("缺少 PyInstaller，请先执行：.venv\\Scripts\\python.exe -m pip install -r requirements-build.txt")
        return 2

    sep = ";" if os.name == "nt" else ":"
    add_data = [
        (ROOT / "backend" / "app" / "static", os.path.join("backend", "app", "static")),
        (ROOT / "rules", "rules"),
        (ROOT / "backend" / "migrations", os.path.join("backend", "migrations")),
    ]
    cmd: list[str] = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--console",
        "--name", args.name,
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        "--collect-submodules", "uvicorn",
        "--collect-submodules", "anyio",
        "--collect-submodules", "multipart",
        "--collect-submodules", "python_multipart",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.protocols.websockets.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "--exclude-module", "tkinter",
        "--exclude-module", "PIL",
        "--exclude-module", "numpy",
        "--exclude-module", "pytest",
        "--exclude-module", "_pytest",
        "--exclude-module", "httpx",
        "--exclude-module", "httpcore",
    ]
    for src, dest in add_data:
        cmd += ["--add-data", f"{src}{sep}{dest}"]
    cmd.append(str(ROOT / "run.py"))

    print(f"开始构建 {args.name} v{VERSION}（PyInstaller onefile）…")
    started = time.time()
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    exe = ROOT / "dist" / (f"{args.name}.exe" if os.name == "nt" else args.name)
    if not exe.exists():
        raise SystemExit(f"未找到构建产物：{exe}")
    size_mb = exe.stat().st_size / 1024 / 1024
    print(f"构建完成：{exe}（{size_mb:.1f} MB，用时 {time.time() - started:.0f}s）")
    if os.name == "nt" and not args.no_copy:
        target = exe.with_name(f"{args.name}-v{VERSION}-win-x64.exe")
        shutil.copy2(exe, target)
        print(f"已生成发布资产副本：{target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
