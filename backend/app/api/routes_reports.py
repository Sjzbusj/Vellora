"""AI 报告生成、历史与导出接口。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Body, Depends, status

from ..container import Container
from ..errors import ValidationError
from ..schemas.ai import (
    AIReportOut,
    AIReportSummary,
    AISettingsPublic,
    AISettingsUpdate,
    AnalyzeRequest,
    ProviderHealth,
)
from .deps import binary_response, get_container

router = APIRouter(prefix="/api", tags=["ai"])


def _settings_payload(container: Container) -> dict:
    view = container.ai_settings.public_view()
    view["engines"] = container.ai_service.list_providers()
    return view


@router.get("/ai/providers", response_model=list[ProviderHealth])
def list_providers(container: Container = Depends(get_container)):
    return container.ai_service.list_providers()


@router.get("/ai/settings", response_model=AISettingsPublic)
def get_ai_settings(container: Container = Depends(get_container)):
    """读取本机 AI 设置（密钥仅返回掩码）。"""
    return _settings_payload(container)


@router.put("/ai/settings", response_model=AISettingsPublic)
def update_ai_settings(payload: AISettingsUpdate, container: Container = Depends(get_container)):
    """保存本机 AI 设置并立即重建引擎；api_key 留空表示保持原密钥，clear_api_key=true 表示清除。"""
    container.ai_settings.save(payload)
    container.ai_service.reload_providers()
    return _settings_payload(container)


@router.delete("/ai/settings", response_model=AISettingsPublic)
def reset_ai_settings(container: Container = Depends(get_container)):
    """删除本机 AI 设置文件，回到环境变量/默认配置。"""
    container.ai_settings.reset()
    container.ai_service.reload_providers()
    return _settings_payload(container)


@router.post(
    "/products/{product_id}/reports",
    response_model=AIReportOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_report(
    product_id: int,
    payload: AnalyzeRequest | None = Body(default=None),
    container: Container = Depends(get_container),
):
    return container.ai_service.generate(product_id, payload.provider if payload else None)


@router.get("/products/{product_id}/reports", response_model=list[AIReportSummary])
def list_reports(product_id: int, container: Container = Depends(get_container)):
    return container.ai_service.list_reports(product_id)


@router.get("/reports/{report_id}", response_model=AIReportOut)
def get_report(report_id: int, container: Container = Depends(get_container)):
    return container.ai_service.get_report(report_id)


@router.get("/reports/{report_id}/export/markdown")
def export_report_markdown(report_id: int, container: Container = Depends(get_container)):
    report = container.ai_service.get_report(report_id)
    if report["status"] != "success" or not report.get("report_markdown"):
        raise ValidationError("该报告生成失败，没有可导出的 Markdown 内容")
    product = container.product_service.get_product_or_404(report["product_id"])
    stamp = datetime.now().strftime("%Y%m%d")
    filename = f"选品报告_{product['sku']}_报告{report['id']}_{stamp}.md"
    return binary_response(
        report["report_markdown"].encode("utf-8"),
        "text/markdown; charset=utf-8",
        filename,
        f"selection_report_{product['sku']}_{report['id']}_{stamp}.md",
    )
