"""AI 报告生成、历史与导出接口。"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, status

from ..ai.probe import fetch_remote_models, probe_chat, probe_opencode
from ..container import Container
from ..errors import DomainError, ValidationError
from ..services.ai_settings_service import normalize_proxy, proxy_problem
from ..schemas.ai import (
    AIReportOut,
    AIReportSummary,
    AISettingsPublic,
    AISettingsUpdate,
    AIModelsRequest,
    AIModelsResult,
    AITestRequest,
    AITestResult,
    AnalyzeRequest,
    ProviderHealth,
)
from .deps import binary_response, get_container

router = APIRouter(prefix="/api", tags=["ai"])


def _settings_payload(container: Container) -> dict:
    # 始终按「当前生效配置」（已保存文件 + 环境变量）重建引擎，保证 GET 到的 provider 与
    # engines[].is_default 一致——即使 ai_settings.json 被外部修改或删除也不会出现错位。
    engines = container.ai_service.reload_providers()
    # 更新检查复用同一份网络代理配置（VELLORA_UPDATE_PROXY 仍优先）
    update_service = getattr(container, "update_service", None)
    if update_service is not None:
        update_service.settings = container.ai_service.settings
    view = container.ai_settings.public_view()
    view["engines"] = engines
    return view


def _resolve_proxy(container: Container, override: str | None) -> str:
    """请求里显式给出的代理优先（空串表示强制直连/系统代理）；未给出时用已生效配置。"""
    if override is not None:
        return normalize_proxy(override)
    return container.ai_settings.effective().ai_proxy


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


@router.post("/ai/models", response_model=AIModelsResult)
def list_remote_models(
    payload: AIModelsRequest | None = Body(default=None),
    container: Container = Depends(get_container),
):
    """拉取 OpenAI 兼容接口的可用模型列表（GET {base_url}/models）。不修改任何配置。"""
    effective = container.ai_settings.effective()
    base_url = ((payload.base_url if payload else "") or "").strip() or effective.ai_base_url
    # 页面刚输入的临时 Key 优先；留空则用已保存/环境变量里的密钥（不返回给前端）
    api_key = ((payload.api_key if payload else "") or "").strip() or effective.ai_api_key
    proxy = _resolve_proxy(container, payload.ai_proxy if payload else None)
    problem = proxy_problem(proxy)
    if problem:
        raise ValidationError(f"网络代理设置无效：{problem}")
    models = fetch_remote_models(base_url, api_key, proxy=proxy)
    return {"base_url": base_url, "count": len(models), "models": models}


@router.post("/ai/test", response_model=AITestResult)
def test_ai_connection(
    payload: AITestRequest,
    container: Container = Depends(get_container),
):
    """测试指定引擎是否真的可用：OpenAI 兼容接口会请求 /models；OpenCode 会执行 --version。不保存配置。"""
    effective = container.ai_settings.effective()
    provider = payload.provider
    proxy = _resolve_proxy(container, payload.ai_proxy)
    proxy_issue = proxy_problem(proxy)
    if proxy_issue and provider in ("openai_compatible", "opencode"):
        return {"ok": False, "provider": provider, "message": f"网络代理设置无效：{proxy_issue}", "detail": {"invalid_proxy": True}}

    if provider == "mock":
        return {"ok": True, "provider": "mock", "message": "Mock 离线报告无需联网与密钥，始终可用。", "latency_ms": 0, "model": "mock-selection-v1"}

    if provider == "openai_compatible":
        section = payload.openai
        base_url = ((section.base_url if section else "") or "").strip() or effective.ai_base_url
        model = ((section.model if section else "") or "").strip() or effective.ai_model
        api_key = ((section.api_key if section else "") or "").strip() or effective.ai_api_key
        if not api_key:
            return {"ok": False, "provider": provider, "message": "缺少 API Key：请先填写 API Key（或保存后再测试）。", "model": model}
        if not base_url:
            return {"ok": False, "provider": provider, "message": "缺少接口地址（AI_BASE_URL）：请先填写接口地址，例如 https://openrouter.ai/api/v1。", "model": model}
        started = time.monotonic()
        try:
            models = fetch_remote_models(base_url, api_key, timeout=15.0, proxy=proxy)
        except DomainError as exc:
            return {"ok": False, "provider": provider, "message": exc.message, "model": model, "detail": {"error": exc.code}}
        elapsed = int((time.monotonic() - started) * 1000)
        ids = {m["id"] for m in models}
        detail: dict[str, object] = {"base_url": base_url, "models_count": len(models)}
        if model:
            if model in ids:
                # 再做一次极小对话测试：确认该模型在当前 Key / 地区下真的可调用（能发现地区限制、无权限、模型下线）
                try:
                    chat = probe_chat(base_url, api_key, model, proxy=proxy)
                except DomainError as exc:
                    return {
                        "ok": False,
                        "provider": provider,
                        "message": (
                            f"模型连通性测试失败：{exc.message} "
                            f"（接口地址与 Key 有效，返回 {len(models)} 个模型，但当前模型无法调用；请更换其他模型后重试）"
                        ),
                        "latency_ms": int((time.monotonic() - started) * 1000),
                        "model": model,
                        "models_count": len(models),
                        "detail": {**detail, "chat_ok": False},
                    }
                elapsed = int((time.monotonic() - started) * 1000)
                upstream = f"（提供方 {chat['provider']}）" if chat.get("provider") else ""
                return {
                    "ok": True,
                    "provider": provider,
                    "message": (
                        f"连接成功：{base_url} 可用，返回 {len(models)} 个模型；"
                        f"当前模型「{model}」在可用列表中，并已完成一次最小对话测试{upstream}（{chat['latency_ms']} ms）。"
                    ),
                    "latency_ms": elapsed,
                    "model": model,
                    "models_count": len(models),
                    "detail": {
                        **detail,
                        "chat_ok": True,
                        "chat_latency_ms": chat["latency_ms"],
                        "upstream_provider": chat.get("provider", ""),
                    },
                }
            tail = model.split("/")[-1].lower()
            similar = [mid for mid in sorted(ids) if tail and tail in mid.lower()][:6]
            advice = f" 相近模型：{'、'.join(similar)}。" if similar else " 可点击「获取模型列表」查看可用模型 ID。"
            return {
                "ok": False,
                "provider": provider,
                "message": f"接口连接成功（返回 {len(models)} 个模型），但模型「{model}」不在列表中。OpenRouter 等服务的模型 ID 需带厂商前缀（如 openai/gpt-4o-mini）。{advice}",
                "latency_ms": elapsed,
                "model": model,
                "models_count": len(models),
                "detail": {**detail, "similar": similar},
            }
        return {
            "ok": True,
            "provider": provider,
            "message": f"连接成功：{base_url} 可用，返回 {len(models)} 个模型。请填写或从列表选择模型名称。",
            "latency_ms": elapsed,
            "model": model,
            "models_count": len(models),
            "detail": detail,
        }

    # OpenCode CLI
    section = payload.opencode
    command = ((section.command if section else "") or "").strip() or effective.opencode_command
    workdir_text = ((section.workdir if section else "") or "").strip() or str(effective.opencode_workdir)
    workdir_path = Path(workdir_text).expanduser()
    if not workdir_path.is_absolute():
        workdir_path = (container.settings.base_dir / workdir_path).resolve()
    result = probe_opencode(command, workdir_path)
    return {
        "ok": bool(result["ok"]),
        "provider": "opencode",
        "message": result["message"],
        "latency_ms": int(result.get("latency_ms") or 0),
        "model": (section.model if section else "") or effective.opencode_model,
        "detail": {"resolved": result["resolved"], "version": result["version"]},
    }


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
