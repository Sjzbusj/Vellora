"""OpenCode CLI Provider：通过本地 `opencode run` 调用 Agent 生成报告。

说明：该 Provider 依赖本机已安装并完成模型配置的 OpenCode。默认不启用；
未安装或未配置时会明确返回不可用原因，不影响 Mock 与其他 Provider 使用。
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..config import Settings
from .base import AIProvider, AIProviderError, AIResult
from .parsing import extract_json_object
from .prompting import SYSTEM_PROMPT, build_user_prompt

MAX_RAW_RESPONSE = 60_000


def split_command(command: str) -> list[str]:
    """把 OPENCODE_COMMAND 拆成 argv；Windows 下兼容带空格的带引号路径。"""
    if os.name == "nt":
        parts = shlex.split(command, posix=False)
        cleaned = []
        for part in parts:
            if len(part) >= 2 and part[0] == part[-1] and part[0] in {'"', "'"}:
                part = part[1:-1]
            cleaned.append(part)
        return cleaned
    return shlex.split(command)


class OpenCodeProvider(AIProvider):
    name = "opencode"
    label = "OpenCode CLI"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model_name = settings.opencode_model or "OpenCode 默认模型"
        self._parts = split_command(settings.opencode_command) or ["opencode"]

    def _resolve_executable(self) -> str | None:
        executable = self._parts[0]
        candidate = Path(executable).expanduser()
        if candidate.exists() and candidate.is_file():
            return str(candidate)
        return shutil.which(executable)

    def health(self) -> tuple[bool, str]:
        resolved = self._resolve_executable()
        if not resolved:
            return False, (
                f"未找到 OpenCode 可执行文件（OPENCODE_COMMAND={self.settings.opencode_command!r}）。"
                "请先安装 OpenCode 并完成模型登录/配置，或修改 OPENCODE_COMMAND 指向可执行文件。"
            )
        if not self.settings.opencode_workdir.exists():
            return False, f"OPENCODE_WORKDIR 不存在：{self.settings.opencode_workdir}"
        return True, (
            f"已找到 {resolved}；工作目录 {self.settings.opencode_workdir}；模型 {self.model_name}；"
            f"超时 {self.settings.opencode_timeout_seconds:g}s。调用方式：opencode run [--model] <prompt>。"
        )

    def analyze_product(self, context: dict[str, Any]) -> AIResult:
        available, message = self.health()
        if not available:
            raise AIProviderError(message, code="not_configured")

        prompt = SYSTEM_PROMPT + "\n\n" + build_user_prompt(context)
        cmd = [*self._parts, "run"]
        if self.settings.opencode_model:
            cmd.extend(["--model", self.settings.opencode_model])
        if self.settings.opencode_agent:
            cmd.extend(["--agent", self.settings.opencode_agent])
        cmd.append(prompt)

        try:
            completed = subprocess.run(
                cmd,
                cwd=str(self.settings.opencode_workdir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.settings.opencode_timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise AIProviderError(f"未找到 OpenCode 可执行文件：{self._parts[0]}", code="not_configured") from exc
        except subprocess.TimeoutExpired as exc:
            raw = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            raise AIProviderError(
                f"OpenCode 调用超时（{self.settings.opencode_timeout_seconds:g}s）",
                raw_response=raw[:MAX_RAW_RESPONSE],
                code="timeout",
            ) from exc
        except OSError as exc:
            raise AIProviderError(f"启动 OpenCode 失败：{exc}", code="launch_error") from exc

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        if completed.returncode != 0:
            snippet = (stderr.strip() or stdout.strip())[-500:]
            raise AIProviderError(
                f"OpenCode 返回非零退出码 {completed.returncode}：{snippet}",
                raw_response=stdout[:MAX_RAW_RESPONSE],
                code="process_error",
            )
        try:
            parsed = extract_json_object(stdout)
        except ValueError as exc:
            raise AIProviderError(
                f"OpenCode 输出无法解析为标准 JSON：{exc}",
                raw_response=stdout[:MAX_RAW_RESPONSE],
                code="invalid_json",
            ) from exc
        return AIResult(structured=parsed, raw_response=stdout[:MAX_RAW_RESPONSE], model=self.model_name)
