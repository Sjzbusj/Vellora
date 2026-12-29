"""元数据、健康检查、规则、总览与系统信息接口。"""
from __future__ import annotations

import platform
import socket

from fastapi import APIRouter, Depends, Request

from ..constants import DECISION_LABELS, DIMENSION_LABELS, MARKETPLACES
from ..container import Container
from ..schemas.update import SystemInfo
from ..version import APP_NAME, APP_TAGLINE, GITHUB_URL, VERSION
from .deps import get_container

router = APIRouter(prefix="/api", tags=["meta"])

COUNTRIES = [
    {"code": "US", "label": "美国"},
    {"code": "CA", "label": "加拿大"},
    {"code": "UK", "label": "英国"},
    {"code": "DE", "label": "德国"},
    {"code": "AU", "label": "澳大利亚"},
    {"code": "MX", "label": "墨西哥"},
    {"code": "JP", "label": "日本"},
]

RATING_HINTS = {
    1: "很弱 / 风险很高",
    2: "偏弱 / 风险较高",
    3: "及格 / 可接受",
    4: "较好 / 风险较低",
    5: "很强 / 明显优势",
}


@router.get("/health")
def health(container: Container = Depends(get_container)) -> dict:
    with container.db.session() as conn:
        conn.execute("SELECT 1").fetchone()
    rules = container.rules.load()
    providers = container.ai_service.list_providers()
    return {
        "status": "ok",
        "app": f"{APP_NAME} {APP_TAGLINE}",
        "version": VERSION,
        "database": "ok",
        "frozen": container.settings.frozen,
        "rules_version": rules.get("version", ""),
        "default_provider": container.ai_service.settings.ai_provider,
        "providers": providers,
    }


@router.get("/meta")
def meta(container: Container = Depends(get_container)) -> dict:
    rules = container.rules.load()
    return {
        "marketplaces": [{"code": k, "label": v} for k, v in MARKETPLACES.items()],
        "decisions": [{"code": k, "label": v} for k, v in DECISION_LABELS.items()],
        "dimensions": [{"key": k, "label": v} for k, v in DIMENSION_LABELS.items()],
        "countries": COUNTRIES,
        "rating_hints": {str(k): v for k, v in RATING_HINTS.items()},
        "rules_version": rules.get("version", ""),
        "currency": rules.get("currency", "USD"),
        "default_country": rules.get("default_country", "US"),
    }


@router.get("/rules")
def rules(container: Container = Depends(get_container)) -> dict:
    return container.rules.load()


@router.get("/dashboard")
def dashboard(container: Container = Depends(get_container)) -> dict:
    return container.product_service.dashboard()


def _lan_urls(port: int, scheme: str) -> list[str]:
    """本机局域网地址（供手机同一 Wi-Fi 下访问；需以 --lan / 0.0.0.0 启动才会真正监听）。"""
    addresses: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                addresses.add(ip)
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("10.255.255.255", 1))
            ip = probe.getsockname()[0]
            if ip and not ip.startswith("127."):
                addresses.add(ip)
        finally:
            probe.close()
    except OSError:
        pass
    return [f"{scheme}://{ip}:{port}" for ip in sorted(addresses)]


@router.get("/system/info", response_model=SystemInfo)
def system_info(request: Request, container: Container = Depends(get_container)):
    """版本、运行模式、数据目录、仓库地址与局域网访问地址。"""
    port = request.url.port or (443 if request.url.scheme == "https" else 80)
    return {
        "app": APP_NAME,
        "version": VERSION,
        "tagline": APP_TAGLINE,
        "frozen": container.settings.frozen,
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "data_dir": str(container.settings.data_dir),
        "db_path": str(container.settings.db_path),
        "updates_dir": str(container.settings.update_dir),
        "repo_url": GITHUB_URL,
        "lan_urls": _lan_urls(port, request.url.scheme),
    }
