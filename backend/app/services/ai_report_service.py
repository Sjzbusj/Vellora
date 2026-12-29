"""AI 报告生成服务：Provider 编排、失败留痕、确定性字段覆盖。"""
from __future__ import annotations

from typing import Any

from ..ai.base import AIProvider, AIProviderError
from ..ai.mock_provider import MockProvider
from ..ai.openai_provider import OpenAICompatibleProvider
from ..ai.opencode_provider import OpenCodeProvider
from ..ai.prompting import PROMPT_VERSION, build_context, compose_structured
from ..ai.renderer import render_markdown
from ..config import Settings
from ..errors import NotFoundError, ProviderError, ValidationError
from ..repositories.product_repository import ProductRepository
from ..repositories.report_repository import ReportRepository
from ..repositories.score_repository import ScoreRepository
from ..utils import now_iso
from .ai_settings_service import AISettingsService
from .rules_service import RulesService
from .scoring_service import ScoringService

MAX_RAW_RESPONSE = 60_000


class AIReportService:
    def __init__(
        self,
        settings: Settings,
        db,
        product_repo: ProductRepository,
        score_repo: ScoreRepository,
        report_repo: ReportRepository,
        scoring_service: ScoringService,
        rules_service: RulesService,
        ai_settings: AISettingsService | None = None,
    ):
        self.settings = settings
        self.ai_settings = ai_settings
        self.db = db
        self.products = product_repo
        self.scores = score_repo
        self.reports = report_repo
        self.scoring = scoring_service
        self.rules = rules_service
        self.providers: dict[str, AIProvider] = {}
        self._register_default_providers()

    def _register_default_providers(self) -> None:
        """构建/重建三个标准 Provider；保留外部注入的自定义 Provider（扩展或测试用）。"""
        built: list[AIProvider] = [
            MockProvider(),
            OpenAICompatibleProvider(self.settings),
            OpenCodeProvider(self.settings),
        ]
        for provider in built:
            self.providers[provider.name] = provider

    def reload_providers(self) -> list[dict[str, Any]]:
        """重新读取本机 AI 设置（data/ai_settings.json）并刷新引擎实例，保存后立即生效。"""
        if self.ai_settings is not None:
            self.settings = self.ai_settings.effective()
        self._register_default_providers()
        return self.list_providers()

    def list_providers(self) -> list[dict[str, Any]]:
        default_name = (self.settings.ai_provider or "mock").lower()
        return [p.health_dict(is_default=p.name == default_name) for p in self.providers.values()]

    def _resolve_provider(self, provider_name: str | None) -> AIProvider:
        name = (provider_name or self.settings.ai_provider or "mock").strip().lower()
        if name not in self.providers:
            allowed = "、".join(self.providers.keys())
            raise ValidationError(f"不支持的 AI Provider：{name}；可选值：{allowed}")
        return self.providers[name]

    def list_reports(self, product_id: int) -> list[dict[str, Any]]:
        self._require_product(product_id)
        return self.reports.list_for_product(product_id)

    def get_report(self, report_id: int) -> dict[str, Any]:
        report = self.reports.get(report_id)
        if report is None:
            raise NotFoundError(f"AI 报告不存在：{report_id}")
        return report

    def _require_product(self, product_id: int) -> dict[str, Any]:
        product = self.products.get(product_id)
        if product is None:
            raise NotFoundError(f"产品不存在：{product_id}")
        return product

    def _ensure_score(self, product: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
        score = self.scores.latest_for_product(product["id"])
        if score is not None:
            return score
        result = self.scoring.score(product, rules)
        with self.db.session() as conn:
            snapshot = self.scoring.build_snapshot(product["id"], result)
            score_id = self.scores.insert(conn, snapshot)
            conn.commit()
        return self.scores.get(score_id)

    def generate(self, product_id: int, provider_name: str | None = None) -> dict[str, Any]:
        product = self._require_product(product_id)
        rules = self.rules.load()
        score = self._ensure_score(product, rules)
        provider = self._resolve_provider(provider_name)
        context = build_context(product, score, rules)

        raw_response = ""
        error: AIProviderError | None = None
        structured: dict[str, Any] | None = None
        markdown = ""
        model_used = provider.model_name
        try:
            result = provider.analyze_product(context)
            raw_response = result.raw_response or ""
            model_used = result.model or provider.model_name
            structured = compose_structured(result.structured, context)
            meta = {
                "provider": provider.name,
                "provider_label": provider.label,
                "model": model_used,
                "prompt_version": PROMPT_VERSION,
                "generated_at": now_iso(),
            }
            markdown = render_markdown(structured, context, meta)
        except AIProviderError as exc:
            error = exc
            raw_response = exc.raw_response or raw_response

        if error is None and structured is not None:
            record = {
                "product_id": product_id,
                "score_id": score["id"],
                "provider": provider.name,
                "model_name": model_used,
                "prompt_version": PROMPT_VERSION,
                "status": "success",
                "report_markdown": markdown,
                "structured_result_json": _json_dump(structured),
                "raw_response": raw_response[:MAX_RAW_RESPONSE],
                "error_message": "",
                "created_at": now_iso(),
            }
            with self.db.session() as conn:
                report_id = self.reports.insert(conn, record)
                conn.commit()
            return self.get_report(report_id)

        # 失败：保留产品和评分，写入失败报告以便审计与重试
        record = {
            "product_id": product_id,
            "score_id": score["id"],
            "provider": provider.name,
            "model_name": model_used,
            "prompt_version": PROMPT_VERSION,
            "status": "failed",
            "report_markdown": "",
            "structured_result_json": "{}",
            "raw_response": raw_response[:MAX_RAW_RESPONSE],
            "error_message": (error.message if error else "未知错误")[:1000],
            "created_at": now_iso(),
        }
        with self.db.session() as conn:
            report_id = self.reports.insert(conn, record)
            conn.commit()
        raise ProviderError(
            f"AI 报告生成失败：{error.message if error else '未知错误'}",
            status_code=502,
            details={"report_id": report_id, "provider": provider.name},
        ) from error


def _json_dump(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)
