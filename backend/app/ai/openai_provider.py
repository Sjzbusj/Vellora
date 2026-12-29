"""OpenAI 兼容接口 Provider（DeepSeek、Kimi、通义、OpenAI 等）。仅使用标准库。

配置来自环境变量（AI_BASE_URL / AI_MODEL / AI_API_KEY）或页面「AI 设置」保存到本机
data/ai_settings.json 的值；密钥不回显、不写日志。
"""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any

from ..config import Settings
from .base import AIProvider, AIProviderError, AIResult
from .parsing import extract_json_object
from .prompting import SYSTEM_PROMPT, build_user_prompt


class OpenAICompatibleProvider(AIProvider):
    name = "openai_compatible"
    label = "OpenAI 兼容接口"

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model_name = settings.ai_model or "未配置模型"

    def health(self) -> tuple[bool, str]:
        missing = []
        if not self.settings.ai_base_url:
            missing.append("AI_BASE_URL")
        if not self.settings.ai_api_key:
            missing.append("AI_API_KEY")
        if not self.settings.ai_model:
            missing.append("AI_MODEL")
        if missing:
            return False, (
                "缺少配置：" + "、".join(missing)
                + "。请在页面「AI 设置」中填写接口地址、模型与 API Key，或设置对应环境变量（参考 README「接入真实 AI 模型」）。"
            )
        return True, f"已配置 {self.settings.ai_base_url.rstrip('/')}/chat/completions，模型 {self.model_name}，超时 {self.settings.ai_timeout_seconds:g}s。"

    def analyze_product(self, context: dict[str, Any]) -> AIResult:
        available, message = self.health()
        if not available:
            raise AIProviderError(message, code="not_configured")

        url = self.settings.ai_base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": self.settings.ai_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(context)},
            ],
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.ai_api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.settings.ai_timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:400]
            except Exception:  # pragma: no cover - 仅用于错误信息
                pass
            raise AIProviderError(f"模型接口返回 HTTP {exc.code}：{detail or exc.reason}", code="http_error") from exc
        except urllib.error.URLError as exc:
            raise AIProviderError(f"无法连接模型接口：{exc.reason}", code="network_error") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise AIProviderError(f"模型接口调用超时（{self.settings.ai_timeout_seconds:g}s）", code="timeout") from exc
        except json.JSONDecodeError as exc:
            raise AIProviderError("模型接口返回的不是合法 JSON", code="invalid_response") from exc

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("模型接口响应缺少 choices[0].message.content", code="invalid_response") from exc
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError("模型返回内容为空", code="empty_response")
        raw = content
        try:
            parsed = extract_json_object(content)
        except ValueError as exc:
            raise AIProviderError(f"模型返回内容无法解析为标准 JSON：{exc}", raw_response=raw, code="invalid_json") from exc
        return AIResult(structured=parsed, raw_response=raw, model=self.settings.ai_model)
