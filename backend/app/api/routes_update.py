"""应用内更新接口：检查新版本、查看更新说明、下载安装包并重启安装。"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request

from ..container import Container
from ..schemas.update import (
    UpdateApplyResult,
    UpdateCheckRequest,
    UpdateCheckResult,
    UpdateDownloadState,
    UpdateInfo,
)
from .deps import get_container

router = APIRouter(prefix="/api/update", tags=["update"])


@router.get("/info", response_model=UpdateInfo)
def update_info(container: Container = Depends(get_container)):
    """当前版本、运行模式（打包版 / 源码）、最近一次检查结果与下载状态（不联网）。"""
    return container.update_service.info()


@router.post("/check", response_model=UpdateCheckResult)
def check_update(
    payload: UpdateCheckRequest | None = Body(default=None),
    container: Container = Depends(get_container),
):
    """检查是否有新版本；返回最新版本号、更新说明（Release 正文）与可下载资源。默认缓存 10 分钟，force=true 强制刷新。"""
    return container.update_service.check(force=bool(payload and payload.force))


@router.post("/download", response_model=UpdateDownloadState)
def download_update(container: Container = Depends(get_container)):
    """开始下载最近一次检查到的新版本安装包（后台线程）；用 GET 轮询进度。"""
    return container.update_service.start_download()


@router.get("/download", response_model=UpdateDownloadState)
def download_state(container: Container = Depends(get_container)):
    return container.update_service.download_state()


@router.post("/apply", response_model=UpdateApplyResult)
def apply_update(
    request: Request,
    container: Container = Depends(get_container),
):
    """安装已下载的更新并重启（仅 Windows 打包版）。源码运行时返回 422 与手动下载地址。"""
    shutdown = getattr(request.app.state, "shutdown_callback", None)
    return container.update_service.apply(shutdown_callback=shutdown)
