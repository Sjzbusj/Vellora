"""应用内更新服务：检查 GitHub Release、比较版本、下载安装包、在打包版上执行覆盖并重启。

- 更新源：默认读取 `https://api.github.com/repos/<repo>/releases/latest`（可用 VELLORA_UPDATE_URL 覆盖，
  指向同结构的 JSON；找不到 Release 或网络异常时返回 status=error，不影响软件使用）。
- 下载：只允许下载「最近一次检查结果」里的资源；https，或本机回环地址（测试用）。
- 安装：仅 Windows 打包版（PyInstaller 单文件 exe）支持一键更新：写 PowerShell 脚本等待旧进程退出后
  覆盖 exe 并重新启动；源码运行返回手动下载地址。
"""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from ..config import Settings
from ..errors import ConflictError, ValidationError
from ..utils import now_iso
from ..version import APP_NAME, GITHUB_REPO, GITHUB_URL, VERSION

CHECK_TTL_SECONDS = 600
MAX_ASSET_BYTES = 320 * 1024 * 1024
DOWNLOAD_CHUNK = 64 * 1024
MAX_RELEASE_BYTES = 1024 * 1024
UPDATE_USER_AGENT = f"{APP_NAME}-Updater/{VERSION}"

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

Fetcher = Callable[[str], dict[str, Any]]


class UpdateCheckError(Exception):
    """检查更新失败（带用户可读中文原因）。"""


def parse_version(text: Any) -> tuple[int, int, int, str] | None:
    if not isinstance(text, str):
        return None
    match = _SEMVER_RE.match(text.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4) or ""


def is_newer(latest: Any, current: Any) -> bool:
    """latest 是否比 current 新（语义化版本；同一主版本号下正式版 > 预发布版）。"""
    a, b = parse_version(latest), parse_version(current)
    if a is None or b is None:
        return False
    if a[:3] != b[:3]:
        return a[:3] > b[:3]
    pre_a, pre_b = a[3], b[3]
    if pre_a == pre_b:
        return False
    if pre_a == "":
        return True
    if pre_b == "":
        return False
    return pre_a > pre_b


def _friendly_fetch_error(exc: Exception, repo: str = "") -> str:
    if isinstance(exc, UpdateCheckError):
        return str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 404:
            target = f"仓库 {repo} " if repo else "仓库"
            return (
                f"未找到发布信息（HTTP 404）：{target}不存在、为私有仓库，或还没有发布 Release。"
                "仓库公开并发布 Release 后，这里会自动显示新版本。"
            )
        if exc.code == 429:
            return "请求过于频繁触发限流（HTTP 429）。请稍后重试；设置环境变量 VELLORA_GITHUB_TOKEN 可提高限额。"
        if exc.code in (401, 403):
            return (
                "更新服务访问受限或触发限流（HTTP 403）：可能是 GitHub API 限流（未登录每小时 60 次），"
                "或仓库为私有。请稍后重试；私有仓库请设置环境变量 VELLORA_GITHUB_TOKEN / GITHUB_TOKEN。"
            )
        return f"更新服务返回 HTTP {exc.code}，请稍后重试。"
    if isinstance(exc, urllib.error.URLError):
        reason = _reason_text(getattr(exc, "reason", exc))
        return (
            f"无法连接更新服务器（{reason}）。请检查网络连接；若本机访问 GitHub 受限，"
            "可设置环境变量 VELLORA_UPDATE_PROXY（如 http://127.0.0.1:7890）或 VELLORA_UPDATE_URL 镜像地址后重启重试。"
        )
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "检查更新超时，请稍后重试；若长期超时可设置 VELLORA_UPDATE_PROXY 代理后重启。"
    if isinstance(exc, ValueError):
        return "更新服务器返回了无法识别的数据"
    return "检查更新失败，请稍后重试"


def _reason_text(reason: Any) -> str:
    if isinstance(reason, socket.gaierror):
        return "域名解析失败"
    if isinstance(reason, ConnectionRefusedError):
        return "连接被拒绝"
    if isinstance(reason, ConnectionResetError):
        return "连接被重置"
    if isinstance(reason, ssl.SSLError):
        return "TLS/SSL 握手失败"
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "连接超时"
    text = str(reason or "").strip()
    return text[:100] if text else "网络不可用"


def _download_url_allowed(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme == "https" and parsed.netloc:
        return True
    # 仅允许本机回环地址走 http（自动化测试 / 本地模拟更新源）
    return parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}


class UpdateService:
    def __init__(
        self,
        settings: Settings,
        *,
        version: str = VERSION,
        fetcher: Fetcher | None = None,
        check_url: str | None = None,
    ):
        self.settings = settings
        self.version = version
        self.repo = GITHUB_REPO
        self.check_url = check_url or settings.update_check_url
        self.enabled = bool(settings.update_check_enabled)
        self.update_dir = Path(settings.update_dir)
        self._fetcher: Fetcher = fetcher or self._fetch_release
        self._lock = threading.RLock()
        self._last_result: dict[str, Any] | None = None
        self._last_checked_ts = 0.0
        self._download: dict[str, Any] = self._idle_download()
        self._download_thread: threading.Thread | None = None

    # ---------- 网络请求（支持代理 / GitHub Token / 失败重试一次） ----------
    def _proxy_text(self) -> str:
        """更新专用代理：只读取 VELLORA_UPDATE_PROXY；不复用 AI 代理（共享出口可能触发 GitHub 限流）。"""
        return (self.settings.update_proxy or "").strip()

    def _build_openers(self) -> list[urllib.request.OpenerDirector]:
        proxy = self._proxy_text()
        if proxy:
            # 先代理，失败后自动回退直连（避免本机代理软件未启动时完全无法检查更新）
            return [
                urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})),
                urllib.request.build_opener(urllib.request.ProxyHandler({})),
            ]
        return [urllib.request.build_opener()]

    def _build_opener(self) -> urllib.request.OpenerDirector:
        return self._build_openers()[0]

    def _open_with_fallback(self, request: urllib.request.Request, timeout: float):
        last_exc: Exception | None = None
        for opener in self._build_openers():
            try:
                return opener.open(request, timeout=timeout)
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_exc = exc
        raise last_exc or UpdateCheckError("无法连接更新服务器")

    def _auth_headers(self) -> dict[str, str]:
        token = (self.settings.github_token or "").strip()
        headers = {
            "User-Agent": UPDATE_USER_AGENT,
            "Accept": "application/vnd.github+json, application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _fetch_release(self, url: str) -> dict[str, Any]:
        request = urllib.request.Request(url, headers=self._auth_headers(), method="GET")
        raw = b""
        last_exc: Exception | None = None
        succeeded = False
        openers = self._build_openers()
        for index, opener in enumerate(openers):
            for attempt in range(2):
                try:
                    with opener.open(request, timeout=10) as response:
                        raw = response.read(MAX_RELEASE_BYTES)
                    succeeded = True
                    break
                except urllib.error.HTTPError as exc:
                    if 500 <= exc.code < 600 and attempt == 0:
                        last_exc = exc
                        time.sleep(0.6)
                        continue
                    raise
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    last_exc = exc
                    if attempt == 0:
                        time.sleep(0.6)
                        continue
                    break
            if succeeded:
                break
            if index == len(openers) - 1:
                raise last_exc or UpdateCheckError("检查更新失败，请稍后重试")
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError as exc:
            raise UpdateCheckError("更新服务器返回了无法识别的数据") from exc
        if not isinstance(data, dict):
            raise UpdateCheckError("更新服务器返回了无法识别的数据")
        return data

    # ---------- 运行环境 ----------
    @property
    def frozen(self) -> bool:
        return bool(self.settings.frozen)

    def can_self_update(self) -> bool:
        """一键下载+覆盖安装仅支持 Windows 打包版（单文件 exe）。"""
        return self.frozen and os.name == "nt"

    def mode_label(self) -> str:
        if self.can_self_update():
            return "windows-exe"
        if self.frozen:
            return "packaged-other"
        return "source"

    # ---------- 基础信息 ----------
    @staticmethod
    def _idle_download() -> dict[str, Any]:
        return {
            "state": "idle",
            "version": "",
            "file_name": "",
            "saved_path": "",
            "downloaded": 0,
            "total": 0,
            "percent": 0.0,
            "error": "",
        }

    def download_state(self) -> dict[str, Any]:
        with self._lock:
            state = dict(self._download)
        state["can_apply"] = state["state"] == "ready" and self.can_self_update()
        return state

    def info(self) -> dict[str, Any]:
        with self._lock:
            last = json.loads(json.dumps(self._last_result, ensure_ascii=False)) if self._last_result else None
        return {
            "app": APP_NAME,
            "current_version": self.version,
            "repo": self.repo,
            "repo_url": GITHUB_URL,
            "check_url": self.check_url,
            "enabled": self.enabled,
            "frozen": self.frozen,
            "can_self_update": self.can_self_update(),
            "mode": self.mode_label(),
            "platform": sys.platform,
            "updates_dir": str(self.update_dir),
            "proxy_configured": bool(self._proxy_text()),
            "token_configured": bool((self.settings.github_token or "").strip()),
            "last_check": last,
            "download": self.download_state(),
        }

    # ---------- 检查更新 ----------
    def _result(self, status: str, *, latest: dict[str, Any] | None = None, error: str = "", cached: bool = False) -> dict[str, Any]:
        return {
            "status": status,
            "current_version": self.version,
            "checked_at": now_iso(),
            "latest": latest,
            "error": error,
            "cached": cached,
        }

    def _error(self, message: str) -> dict[str, Any]:
        return self._result("error", error=message)

    def check(self, force: bool = False) -> dict[str, Any]:
        if not self.enabled:
            return self._result("disabled", error="已通过 VELLORA_UPDATE_CHECK 关闭更新检查")
        now = time.monotonic()
        with self._lock:
            if (
                not force
                and self._last_result is not None
                and now - self._last_checked_ts < CHECK_TTL_SECONDS
            ):
                cached = dict(self._last_result)
                cached["cached"] = True
                return cached
        try:
            data = self._fetcher(self.check_url)
            result = self._parse_release(data)
        except Exception as exc:  # noqa: BLE001 - 统一转成用户可读错误
            result = self._error(_friendly_fetch_error(exc, self.repo))
        result["cached"] = False
        with self._lock:
            self._last_result = result
            self._last_checked_ts = now
            self._reset_download_if_stale(result)
        return result

    def _parse_release(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            return self._error("更新服务器返回了无法识别的数据")
        if data.get("draft"):
            return self._error("最新发布尚为草稿状态，请稍后再试")
        tag = str(data.get("tag_name") or "").strip()
        parsed = parse_version(tag)
        if parsed is None:
            return self._error(f"无法识别最新版本号（{tag or '空'}），请检查 Release 的 tag 是否为 vX.Y.Z 格式")
        latest_version = tag.lstrip("vV")
        assets = self._normalize_assets(data.get("assets"))
        latest = {
            "version": latest_version,
            "tag": tag,
            "name": str(data.get("name") or tag),
            "published_at": str(data.get("published_at") or ""),
            "html_url": str(data.get("html_url") or f"{GITHUB_URL}/releases"),
            "notes": str(data.get("body") or "").strip()[:20000],
            "prerelease": bool(data.get("prerelease")),
            "asset": self._pick_asset(assets),
        }
        if not is_newer(latest_version, self.version):
            latest_for_up_to_date = {**latest, "notes": "", "asset": None}
            return self._result("up_to_date", latest=latest_for_up_to_date)
        return self._result("update_available", latest=latest)

    @staticmethod
    def _normalize_assets(raw_assets: Any) -> list[dict[str, Any]]:
        assets: list[dict[str, Any]] = []
        if not isinstance(raw_assets, list):
            return assets
        for item in raw_assets:
            if not isinstance(item, dict):
                continue
            url = str(item.get("browser_download_url") or "").strip()
            name = str(item.get("name") or "").strip()
            if not url or not name:
                continue
            try:
                size = int(item.get("size") or 0)
            except (TypeError, ValueError):
                size = 0
            assets.append({"name": name, "size": max(0, size), "download_url": url})
        return assets

    @staticmethod
    def _pick_asset(assets: list[dict[str, Any]]) -> dict[str, Any] | None:
        exes = [a for a in assets if a["name"].lower().endswith(".exe")]
        if not exes:
            return None
        for key in ("win-x64", "win64", "windows", "setup", "installer"):
            for asset in exes:
                if key in asset["name"].lower():
                    return asset
        return exes[0]

    def _reset_download_if_stale(self, result: dict[str, Any]) -> None:
        target_version = ((result.get("latest") or {}).get("version") or "") if result.get("status") == "update_available" else ""
        with self._lock:
            if self._download["state"] == "downloading":
                return
            if self._download["state"] in {"ready", "idle", "error"}:
                if target_version and self._download["version"] == target_version and self._download["state"] in {"ready", "downloading"}:
                    return
                if self._download["state"] != "idle" or self._download["version"]:
                    self._download = self._idle_download()

    # ---------- 下载 ----------
    def start_download(self) -> dict[str, Any]:
        if not self.enabled:
            raise ValidationError("更新检查已关闭，无法下载更新")
        with self._lock:
            last = self._last_result
            if not last or last.get("status") != "update_available":
                raise ValidationError("当前没有可用的更新，请先检查更新")
            latest = last.get("latest") or {}
            asset = latest.get("asset")
            if not asset:
                raise ValidationError("该版本没有提供 Windows 安装包，请前往发布页面手动下载", details={"html_url": latest.get("html_url", "")})
            version = str(latest.get("version") or "")
            existing = dict(self._download)
            if existing["state"] == "downloading":
                raise ConflictError("更新包正在下载中，请稍候")
            if existing["state"] == "ready" and existing["version"] == version and Path(existing["saved_path"]).exists():
                return self.download_state()
            url = str(asset.get("download_url") or "")
            if not _download_url_allowed(url):
                raise ValidationError("更新包下载地址不合法（仅允许 https，或本机回环地址）")
            size = int(asset.get("size") or 0)
            if size > MAX_ASSET_BYTES:
                raise ValidationError("更新包体积超出限制，请前往发布页面手动下载")
            file_name = _SAFE_NAME_RE.sub("_", Path(str(asset.get("name") or "Vellora-update.exe")).name).strip("._") or "Vellora-update.exe"
            if not file_name.lower().endswith(".exe"):
                file_name += ".exe"
            self.update_dir.mkdir(parents=True, exist_ok=True)
            final_path = self.update_dir / file_name
            tmp_path = self.update_dir / (file_name + ".part")
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            self._download = {
                "state": "downloading",
                "version": version,
                "file_name": file_name,
                "saved_path": str(final_path),
                "downloaded": 0,
                "total": size,
                "percent": 0.0,
                "error": "",
            }
            self._download_thread = threading.Thread(
                target=self._download_worker, args=(url, tmp_path, final_path, size, version), daemon=True
            )
            self._download_thread.start()
        return self.download_state()

    def _update_progress(self, **fields: Any) -> None:
        with self._lock:
            self._download.update(fields)
            if self._download["state"] == "downloading" and self._download["total"] > 0:
                self._download["percent"] = round(min(100.0, self._download["downloaded"] * 100.0 / self._download["total"]), 1)

    def _download_worker(self, url: str, tmp_path: Path, final_path: Path, expected_total: int, version: str) -> None:
        request = urllib.request.Request(url, headers={**self._auth_headers(), "Accept": "*/*"}, method="GET")
        downloaded = 0
        last_report = 0.0
        authoritative_total = expected_total
        try:
            with self._open_with_fallback(request, 30) as response, open(tmp_path, "wb") as handle:
                try:
                    content_length = int(response.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    content_length = 0
                # 响应头里的 Content-Length 优先；没有时用 Release 元数据里的体积
                authoritative_total = content_length if content_length > 0 else expected_total
                if authoritative_total > MAX_ASSET_BYTES:
                    raise UpdateCheckError("更新包体积超出限制")
                self._update_progress(total=authoritative_total)
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_ASSET_BYTES:
                        raise UpdateCheckError("更新包体积超出限制")
                    handle.write(chunk)
                    now = time.monotonic()
                    if now - last_report >= 0.15:
                        last_report = now
                        self._update_progress(downloaded=downloaded)
            if downloaded <= 0:
                raise UpdateCheckError("下载到的更新包为空")
            if authoritative_total and downloaded != authoritative_total:
                raise UpdateCheckError(f"下载不完整：期望 {authoritative_total} 字节，实际 {downloaded} 字节")
            os.replace(tmp_path, final_path)
            self._update_progress(state="ready", downloaded=downloaded, total=downloaded, percent=100.0, version=version)
        except Exception as exc:  # noqa: BLE001
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            message = str(exc) if isinstance(exc, UpdateCheckError) else _friendly_fetch_error(exc, self.repo)
            if isinstance(exc, urllib.error.HTTPError):
                message = f"下载更新包失败：HTTP {exc.code}"
            elif isinstance(exc, urllib.error.URLError):
                message = f"下载更新包失败：无法连接下载地址（{_reason_text(getattr(exc, 'reason', exc))}）"
            self._update_progress(state="error", error=message or "下载失败")

    # ---------- 安装 ----------
    def apply(self, shutdown_callback: Callable[[], None] | None = None) -> dict[str, Any]:
        with self._lock:
            state = dict(self._download)
            latest = (self._last_result or {}).get("latest") or {}
            manual_url = ((latest.get("asset") or {}).get("download_url") or "") or str(latest.get("html_url") or GITHUB_URL + "/releases")
        if state["state"] != "ready":
            raise ConflictError("更新包尚未下载完成，请先下载更新")
        if not self.can_self_update():
            reason = "源码运行模式" if not self.frozen else f"当前系统（{sys.platform}）"
            raise ValidationError(
                f"{reason}不支持一键更新：请下载新版本后手动替换或重新安装",
                details={"download_url": manual_url, "reason": "not_frozen" if not self.frozen else "unsupported_platform"},
            )
        saved_path = Path(state["saved_path"])
        if not saved_path.exists():
            with self._lock:
                self._download = self._idle_download()
            raise ConflictError("更新包已不存在，请重新下载")
        target = Path(sys.executable).resolve()
        if saved_path.resolve() == target:
            raise ValidationError("更新包路径与当前程序相同，无法覆盖")
        try:
            with open(saved_path, "rb") as handle:
                magic = handle.read(2)
        except OSError as exc:
            raise ValidationError(f"无法读取更新包：{exc}") from exc
        if magic != b"MZ":
            raise ValidationError("更新包不是有效的 Windows 可执行文件，已拒绝安装")

        script_path = self._write_apply_script(saved_path, target)
        # 注意：不能加 DETACHED_PROCESS —— 实测它会令系统脚本引擎静默退出、脚本不执行；
        # CREATE_NO_WINDOW 已能隐藏窗口，CREATE_NEW_PROCESS_GROUP 让子进程独立于当前控制台存活。
        creationflags = int(getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0) | int(
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) or 0
        )
        try:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
                cwd=str(self.update_dir),
                creationflags=creationflags,
                close_fds=True,
            )
        except OSError as exc:
            raise ValidationError(f"无法启动更新程序：{exc}") from exc
        with self._lock:
            self._download["state"] = "installing"
        if shutdown_callback is not None:
            threading.Timer(0.9, shutdown_callback).start()
        return {"ok": True, "message": "正在安装更新并重启，请稍候…", "version": state["version"]}

    def _write_apply_script(self, new_path: Path, target: Path) -> Path:
        self.update_dir.mkdir(parents=True, exist_ok=True)
        script_path = self.update_dir / "apply_update.ps1"
        log_path = self.update_dir / "apply_update.log"

        def ps_quote(value: Path | str) -> str:
            return "'" + str(value).replace("'", "''") + "'"

        content = (
            "$ErrorActionPreference = 'SilentlyContinue'\n"
            f"$log = {ps_quote(log_path)}\n"
            "function Write-Log($msg) { Add-Content -LiteralPath $log -Value ((Get-Date -Format 'HH:mm:ss') + ' ' + $msg) -Encoding UTF8 }\n"
            "Start-Sleep -Milliseconds 1500\n"
            f"$new = {ps_quote(new_path)}\n"
            f"$target = {ps_quote(target)}\n"
            "$moved = $false\n"
            "Write-Log ('updater start; new=' + $new + '; target=' + $target)\n"
            "for ($i = 0; $i -lt 90; $i++) {\n"
            "    try {\n"
            "        Move-Item -LiteralPath $new -Destination $target -Force -ErrorAction Stop\n"
            "        $moved = $true\n"
            "        Write-Log ('moved at attempt ' + $i)\n"
            "        break\n"
            "    } catch {\n"
            "        if ($i -eq 0 -or ($i % 15) -eq 0) { Write-Log ('attempt ' + $i + ' failed: ' + $_.Exception.Message) }\n"
            "        Start-Sleep -Milliseconds 700\n"
            "    }\n"
            "}\n"
            "if ($moved) {\n"
            "    Start-Sleep -Milliseconds 300\n"
            "    $env:VELLORA_NO_BROWSER = '1'\n"
            "    # 清除旧打包进程遗留的 PyInstaller 运行期变量，避免新版本继承旧解包目录而启动失败\n"
            "    Remove-Item Env:_PYI_ARCHIVE_FILE, Env:_PYI_APPLICATION_HOME_DIR, Env:_PYI_PARENT_PROCESS_LEVEL, Env:_MEIPASS2 -ErrorAction SilentlyContinue\n"
            "    try {\n"
            "        Start-Process -FilePath $target -WorkingDirectory (Split-Path -Parent $target) -ErrorAction Stop\n"
            "        Write-Log 'new process started'\n"
            "    } catch {\n"
            "        Write-Log ('start failed: ' + $_.Exception.Message)\n"
            "    }\n"
            "} else {\n"
            "    Write-Log 'move gave up'\n"
            "}\n"
            "Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue\n"
        )
        script_path.write_text(content, encoding="utf-8-sig")
        return script_path
