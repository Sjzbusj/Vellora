"""AI 分析层公共接口。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class AIProviderError(Exception):
    """AI 调用或输出解析失败。raw_response 用于保留模型原始文本。"""

    def __init__(self, message: str, *, raw_response: str = "", code: str = "provider_error"):
        super().__init__(message)
        self.message = message
        self.raw_response = raw_response
        self.code = code


@dataclass
class AIResult:
    structured: dict[str, Any]
    raw_response: str = ""
    model: str = ""


class AIProvider(ABC):
    name: str = "base"
    label: str = "Base"
    model_name: str = ""

    @abstractmethod
    def analyze_product(self, context: dict[str, Any]) -> AIResult:
        raise NotImplementedError

    @abstractmethod
    def health(self) -> tuple[bool, str]:
        """返回 (是否可用, 说明)。不得在说明中暴露密钥。"""
        raise NotImplementedError

    def health_dict(self, *, is_default: bool = False) -> dict[str, Any]:
        available, message = self.health()
        return {
            "name": self.name,
            "label": self.label,
            "available": bool(available),
            "is_default": is_default,
            "message": message,
            "model": self.model_name,
        }
