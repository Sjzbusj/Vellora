"""Vellora 启动入口（源码运行与 PyInstaller 打包共用）。

用法：
    python run.py                      # 默认 http://127.0.0.1:8000 并自动打开浏览器
    python run.py --port 8001 --no-browser
    python run.py --lan                # 监听 0.0.0.0，同一 Wi-Fi 下的手机/其他电脑可访问
    Vellora.exe [--port N] [--lan] [--no-browser]

环境变量：VELLORA_HOST / VELLORA_PORT / VELLORA_NO_BROWSER / VELLORA_DATA_DIR / VELLORA_UPDATE_URL …
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def _ensure_sys_path() -> None:
    if getattr(sys, "frozen", False):
        return
    root = Path(__file__).resolve().parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))


def _port_free(host: str, port: int) -> bool:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.bind((host, port))
        return True
    except OSError:
        return False


def _pick_port(host: str, preferred: int) -> int:
    if preferred <= 0:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((host, 0))
            return int(sock.getsockname()[1])
    for candidate in range(preferred, preferred + 40):
        if _port_free(host, candidate):
            return candidate
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def _is_vellora_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.2) as resp:
            raw = resp.read(4096).decode("utf-8", errors="replace")
            return '"status":"ok"' in raw.replace(" ", "") and "Vellora" in raw
    except Exception:
        return False


def _open_browser_when_ready(url: str) -> None:
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=1.0) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.25)


def main(argv: list[str] | None = None) -> int:
    _ensure_sys_path()
    from backend.app.version import APP_NAME, APP_TAGLINE, VERSION

    parser = argparse.ArgumentParser(prog=APP_NAME, description=f"{APP_NAME} {APP_TAGLINE}")
    parser.add_argument("--host", default=os.getenv("VELLORA_HOST", "127.0.0.1").strip() or "127.0.0.1")
    parser.add_argument("--lan", action="store_true", help="监听 0.0.0.0，允许局域网内手机 / 其他电脑访问")
    try:
        default_port = int(os.getenv("VELLORA_PORT", "8000") or "8000")
    except ValueError:
        default_port = 8000
    parser.add_argument("--port", type=int, default=default_port)
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--version", action="store_true", help="显示版本号后退出")
    args = parser.parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {VERSION}")
        return 0

    host = "0.0.0.0" if args.lan else args.host
    no_browser = args.no_browser or os.getenv("VELLORA_NO_BROWSER", "").strip().lower() in {"1", "true", "yes", "on"}

    # 单实例：默认端口上已有 Vellora 在运行（例如最小化在后台的打包版）→ 直接打开已有实例
    if not args.lan and args.port > 0:
        if not _port_free("127.0.0.1", args.port) and _is_vellora_running(args.port):
            url = f"http://127.0.0.1:{args.port}"
            print(f"{APP_NAME} 已在运行：{url}")
            if not no_browser:
                webbrowser.open(url)
            return 0

    bind_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    port = _pick_port(bind_host, args.port)

    import uvicorn

    from backend.app.config import get_settings
    from backend.app.main import create_app

    settings = get_settings()
    app = create_app(settings)
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{display_host}:{port}"

    holder: dict = {}

    def _request_shutdown() -> None:
        server = holder.get("server")
        if server is not None:
            server.should_exit = True

    app.state.shutdown_callback = _request_shutdown

    # 让打包版被 --version / 其他代码识别为冻结环境
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    holder["server"] = server

    print("=" * 64)
    print(f" {APP_NAME} {VERSION} · {APP_TAGLINE}")
    print(f" 访问地址：{url}")
    print(f" 数据目录：{settings.data_dir}")
    if args.lan:
        print(f" 局域网模式：已监听 0.0.0.0 —— 同一 Wi-Fi 的手机可访问 http://<本机IP>:{port}")
    print(" 停止服务：按 Ctrl+C（或直接关闭本窗口）")
    print("=" * 64, flush=True)

    if not no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
