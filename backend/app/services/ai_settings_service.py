"""AI 引擎本机配置服务。

页面「AI 设置」保存的配置写入本机 JSON（默认 data/ai_settings.json，已加入 .gitignore），
用于不熟悉环境变量的使用者手动接入真实模型。规则：

- 保存值优先于环境变量；留空/未保存的项回落到环境变量，再回落到内置默认值；
- API Key 写入文件时仅本机可读（0600 权限），接口只返回掩码，任何响应、日志、错误信息都不回显完整密钥；
- 配置文件损坏或不存在时退回环境变量配置，不影响服务启动。
"""
from __future__ import annotations

import json
import os
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..ai.probe import detect_local_proxies
from ..config import Settings
from ..errors import ValidationError
from ..schemas.ai import AISettingsUpdate

PROVIDERS: tuple[str, ...] = ("mock", "openai_compatible", "opencode")
MAX_FILE_BYTES = 64 * 1024
MASK_PLAIN = "已保存（不显示）"

_STRING_KEYS = (
    "ai_provider",
    "ai_base_url",
    "ai_model",
    "ai_api_key",
    "ai_proxy",
    "opencode_command",
    "opencode_model",
    "opencode_agent",
    "opencode_workdir",
)
_NUMBER_KEYS = {
    "ai_timeout_seconds": (5.0, 900.0),
    "opencode_timeout_seconds": (5.0, 900.0),
}
_ALLOWED_KEYS = set(_STRING_KEYS) | set(_NUMBER_KEYS)


def normalize_proxy(value: Any) -> str:
    """规范化代理地址：允许省略协议（自动补 http://），空串保持为空。"""
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    return text


def proxy_problem(value: Any) -> str:
    """校验代理地址（仅支持 http/https 代理，需要主机与端口）；合法返回空字符串。"""
    text = normalize_proxy(value)
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "仅支持 http:// 或 https:// 代理（不支持 socks），例如 http://127.0.0.1:7897"
    try:
        port = parsed.port
    except ValueError:
        return "代理端口格式不正确，例如 http://127.0.0.1:7897"
    if port is None:
        return "代理地址需要包含端口，例如 http://127.0.0.1:7897"
    return ""


def mask_secret(value: str | None) -> str:
    """只展示首 3 位与末 4 位，短密钥完全不展示。"""
    text = (value or "").strip()
    if not text:
        return ""
    if len(text) >= 12:
        return f"{text[:3]}…{text[-4:]}"
    return MASK_PLAIN


def detect_opencode_command() -> str:
    """探测本机可能已安装的 OpenCode CLI 路径（仅检查文件是否存在，不执行）。"""
    for name in ("opencode", "opencode-cli"):
        found = shutil.which(name)
        if found:
            return found
    candidates: list[Path] = []
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        programs = Path(local_app_data) / "Programs"
        candidates.extend(
            [
                programs / "ai.opencode.desktop" / "opencode-cli.exe",
                programs / "ai.opencode.desktop" / "opencode-desktop.exe",
                programs / "opencode" / "opencode.exe",
            ]
        )
    app_data = os.getenv("APPDATA")
    if app_data:
        candidates.append(Path(app_data) / "npm" / "opencode.cmd")
    home = Path.home()
    candidates.extend(
        [
            home / ".opencode" / "bin" / "opencode",
            home / ".local" / "bin" / "opencode",
            home / ".bun" / "bin" / "opencode",
        ]
    )
    for candidate in candidates:
        try:
            if candidate.exists():
                return str(candidate)
        except OSError:
            continue
    return ""


class AISettingsService:
    def __init__(self, base_settings: Settings):
        self.base = base_settings
        self.path = base_settings.ai_settings_path

    # ---------- 读取与合并 ----------
    def _read_raw(self) -> dict[str, Any]:
        try:
            if not self.path.exists() or self.path.stat().st_size > MAX_FILE_BYTES:
                return {}
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        cleaned: dict[str, Any] = {}
        for key in _STRING_KEYS:
            value = data.get(key)
            if isinstance(value, str):
                cleaned[key] = value.strip()
        for key, (low, high) in _NUMBER_KEYS.items():
            value = data.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= float(value) <= high:
                cleaned[key] = float(value)
        return cleaned

    def effective(self) -> Settings:
        """页面配置优先，其次环境变量/基础配置。"""
        raw = self._read_raw()
        base = self.base

        def pick(key: str, fallback: Any) -> Any:
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            return fallback

        provider = raw.get("ai_provider")
        if provider not in PROVIDERS:
            provider = base.ai_provider if base.ai_provider in PROVIDERS else "mock"

        fallback_workdir = base.opencode_workdir
        if not fallback_workdir.is_dir():
            fallback_workdir = base.data_dir

        workdir_text = raw.get("opencode_workdir") or ""
        workdir = fallback_workdir
        if workdir_text:
            candidate = Path(workdir_text).expanduser()
            if not candidate.is_absolute():
                candidate = (base.base_dir / candidate).resolve()
            # 旧版本打包版可能把默认工作目录写成了 _MEIxxxx 临时解包目录（退出后即被删除）；
            # 失效的已保存路径自动回落到当前有效的默认目录，避免保存校验永远失败。
            if candidate.is_dir():
                workdir = candidate

        base_proxy = normalize_proxy(base.ai_proxy)
        if proxy_problem(base_proxy):
            base_proxy = ""
        proxy_value = normalize_proxy(raw.get("ai_proxy") or base_proxy)
        if proxy_problem(proxy_value):
            proxy_value = base_proxy

        return replace(
            base,
            ai_provider=provider,
            ai_base_url=pick("ai_base_url", base.ai_base_url),
            ai_model=pick("ai_model", base.ai_model),
            ai_api_key=pick("ai_api_key", base.ai_api_key),
            ai_timeout_seconds=float(raw.get("ai_timeout_seconds", base.ai_timeout_seconds)),
            ai_proxy=proxy_value,
            opencode_command=pick("opencode_command", base.opencode_command),
            opencode_model=pick("opencode_model", base.opencode_model),
            opencode_agent=pick("opencode_agent", base.opencode_agent),
            opencode_workdir=workdir,
            opencode_timeout_seconds=float(raw.get("opencode_timeout_seconds", base.opencode_timeout_seconds)),
        )

    def public_view(self) -> dict[str, Any]:
        """返回给前端/接口的安全视图：只含掩码，不含完整密钥。"""
        raw = self._read_raw()
        effective = self.effective()
        saved_key = raw.get("ai_api_key") or ""
        if saved_key:
            key_source = "settings"
        elif self.base.ai_api_key:
            key_source = "env"
        else:
            key_source = ""
        return {
            "provider": effective.ai_provider,
            "provider_source": "settings" if raw.get("ai_provider") in PROVIDERS else "env",
            "ai_proxy": effective.ai_proxy,
            "openai": {
                "base_url": effective.ai_base_url,
                "model": effective.ai_model,
                "api_key_set": bool(effective.ai_api_key),
                "api_key_masked": mask_secret(effective.ai_api_key),
                "api_key_source": key_source,
                "timeout_seconds": effective.ai_timeout_seconds,
            },
            "opencode": {
                "command": effective.opencode_command,
                "model": effective.opencode_model,
                "agent": effective.opencode_agent,
                "workdir": str(effective.opencode_workdir),
                "timeout_seconds": effective.opencode_timeout_seconds,
            },
            "settings_file": str(self.path),
            "settings_file_exists": self.path.exists(),
            "detected": {"opencode_command": detect_opencode_command(), "proxies": detect_local_proxies()},
            "env_defaults": {"provider": self.base.ai_provider},
            "note": "配置只保存在本机（已加入 .gitignore）；API Key 写入后只显示掩码，不会回显到页面或写入日志。",
        }

    # ---------- 校验与保存 ----------
    def _validate(self, payload: AISettingsUpdate) -> list[dict[str, str]]:
        errors: list[dict[str, str]] = []
        base_url = payload.openai.base_url.strip()
        if base_url:
            parsed = urlparse(base_url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                errors.append({"field": "openai.base_url", "message": "接口地址需以 http:// 或 https:// 开头，并包含主机名（例如 https://api.example.com/v1）"})
        api_key = (payload.openai.api_key or "").strip()
        if api_key and any(ch.isspace() for ch in api_key):
            errors.append({"field": "openai.api_key", "message": "API Key 不能包含空白字符，请检查是否复制了多余内容"})
        proxy_problem_text = proxy_problem(getattr(payload, "ai_proxy", ""))
        if proxy_problem_text:
            errors.append({"field": "ai_proxy", "message": proxy_problem_text})

        command = payload.opencode.command.strip()
        if any(ch in command for ch in ("\n", "\r")):
            errors.append({"field": "opencode.command", "message": "命令不能包含换行符"})
        workdir = payload.opencode.workdir.strip()
        if workdir:
            try:
                resolved = Path(workdir).expanduser()
                if not resolved.is_absolute():
                    resolved = (self.base.base_dir / resolved).resolve()
                if not resolved.is_dir():
                    errors.append({"field": "opencode.workdir", "message": f"工作目录不存在或不是文件夹：{resolved}"})
            except OSError:
                errors.append({"field": "opencode.workdir", "message": "工作目录路径无法识别"})
        return errors

    def save(self, payload: AISettingsUpdate) -> dict[str, Any]:
        errors = self._validate(payload)
        if errors:
            raise ValidationError("AI 设置校验失败", details=errors)

        data = self._read_raw()
        data["ai_provider"] = payload.provider
        data["ai_base_url"] = payload.openai.base_url.strip()
        data["ai_model"] = payload.openai.model.strip()
        data["ai_proxy"] = normalize_proxy(getattr(payload, "ai_proxy", ""))
        data["ai_timeout_seconds"] = float(payload.openai.timeout_seconds)
        data["opencode_command"] = payload.opencode.command.strip()
        data["opencode_model"] = payload.opencode.model.strip()
        data["opencode_agent"] = payload.opencode.agent.strip()
        data["opencode_workdir"] = payload.opencode.workdir.strip()
        data["opencode_timeout_seconds"] = float(payload.opencode.timeout_seconds)

        if payload.openai.clear_api_key:
            data.pop("ai_api_key", None)
        else:
            new_key = (payload.openai.api_key or "").strip()
            if new_key:
                data["ai_api_key"] = new_key
            # 留空：保持原有已保存的密钥不变

        self._write(data)
        return self.public_view()

    def reset(self) -> dict[str, Any]:
        """删除本机设置文件，回到环境变量/默认配置。"""
        for target in (self.path, self._tmp_path()):
            try:
                target.unlink()
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise ValidationError(f"无法删除本机设置文件：{exc}") from exc
        return self.public_view()

    def _tmp_path(self) -> Path:
        return self.path.with_name(self.path.name + ".tmp")

    def _write(self, data: dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._tmp_path()
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2)
                    handle.write("\n")
            except Exception:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError as exc:
            raise ValidationError(f"无法写入本机设置文件：{exc}") from exc
