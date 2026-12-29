"""OpenAI 兼容接口 Provider（DeepSeek、Kimi、通义、OpenRouter、OpenAI 等）。仅使用标准库。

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
from .probe import http_error_detail, http_error_message, network_error_text, open_url
from .prompting import SYSTEM_PROMPT, build_user_prompt

OPENROUTER_REFERER = "https://github.com/Sjzbusj/Vellora"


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
        target = f"{self.settings.ai_base_url.rstrip('/')}/chat/completions"
        if "openrouter.ai" in self.settings.ai_base_url.lower():
            target = "OpenRouter · " + target
        return True, f"已配置 {target}，模型 {self.model_name}，超时 {self.settings.ai_timeout_seconds:g}s。"

    def analyze_product(self, context: dict[str, Any]) -> AIResult:
        available, message = self.health()
        if not available:
            raise AIProviderError(message, code="not_configured")

        base_url = self.settings.ai_base_url.rstrip("/")
        url = base_url + "/chat/completions"
        body = {
            "model": self.settings.ai_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(context)},
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {self.settings.ai_api_key}",
            "User-Agent": "Vellora/1.0",
        }
        # OpenRouter 建议带 Referer 与 X-Title（仅用于应用标识与用量统计，不含密钥）
        if "openrouter.ai" in base_url.lower():
            headers["HTTP-Referer"] = OPENROUTER_REFERER
            headers["X-Title"] = "Vellora"
        request = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        proxy = getattr(self.settings, "ai_proxy", "") or ""
        try:
            raw_payload = open_url(
                request,
                timeout=self.settings.ai_timeout_seconds,
                proxy=proxy,
                max_bytes=4 * 1024 * 1024,
            ).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = http_error_detail(exc)
            message = http_error_message(exc.code, detail)
            if exc.code == 429 and self.settings.ai_model.strip().lower().endswith(":free"):
                message += (
                    " 当前模型是 OpenRouter 免费模型（ID 以 :free 结尾），免费额度经常被限流；"
                    "建议改用低价付费模型（如 deepseek/deepseek-chat）或稍后重试。"
                )
            raise AIProviderError(message, code=f"http_{exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise AIProviderError(network_error_text(base_url, exc, proxy), code="network_error") from exc

        try:
            payload = json.loads(raw_payload)
        except ValueError as exc:
            raise AIProviderError("模型接口返回的不是合法 JSON（请检查接口地址是否正确）", code="invalid_response") from exc
        if not isinstance(payload, dict):
            raise AIProviderError("模型接口返回了无法识别的数据格式", code="invalid_response")

        # 少数网关在 200 响应里返回 error 对象
        if payload.get("error") and not payload.get("choices"):
            err = payload.get("error")
            if isinstance(err, dict):
                err_msg = str(err.get("message") or err.get("code") or "未知错误")
            else:
                err_msg = str(err)
            raise AIProviderError(f"模型接口返回错误：{err_msg[:300]}", code="upstream_error", raw_response=raw_payload[:8000])

        try:
            choice = payload["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("模型接口响应缺少 choices[0].message.content", code="invalid_response", raw_response=raw_payload[:8000]) from exc
        if isinstance(content, list):
            # 兼容分段内容（[{"type": "text", "text": "..."}]）
            content = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
        if not isinstance(content, str) or not content.strip():
            finish = choice.get("finish_reason") if isinstance(choice, dict) else ""
            hint = "（输出被截断或模型返回了空内容，可尝试更换模型或调大模型输出上限）" if finish else ""
            raise AIProviderError(f"模型返回内容为空{hint}", code="empty_response", raw_response=raw_payload[:8000])
        raw = content
        try:
            parsed = extract_json_object(content)
        except ValueError as exc:
            raise AIProviderError(f"模型返回内容无法解析为标准 JSON：{exc}", raw_response=raw, code="invalid_json") from exc
        return AIResult(structured=parsed, raw_response=raw, model=self.settings.ai_model)
