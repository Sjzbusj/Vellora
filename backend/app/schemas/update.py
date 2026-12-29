"""应用内更新与系统信息的 Pydantic 模型。"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class UpdateCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    force: bool = False


class UpdateAsset(BaseModel):
    name: str
    size: int = 0
    download_url: str


class UpdateLatest(BaseModel):
    version: str
    tag: str = ""
    name: str = ""
    published_at: str = ""
    html_url: str = ""
    notes: str = ""
    prerelease: bool = False
    asset: UpdateAsset | None = None


class UpdateCheckResult(BaseModel):
    """status: update_available / up_to_date / disabled / error"""

    status: str
    current_version: str
    checked_at: str = ""
    latest: UpdateLatest | None = None
    error: str = ""
    cached: bool = False


class UpdateDownloadState(BaseModel):
    """state: idle / downloading / ready / error / installing"""

    state: str = "idle"
    version: str = ""
    file_name: str = ""
    saved_path: str = ""
    downloaded: int = 0
    total: int = 0
    percent: float = 0.0
    error: str = ""
    can_apply: bool = False


class UpdateInfo(BaseModel):
    app: str
    current_version: str
    repo: str
    repo_url: str
    check_url: str
    enabled: bool
    frozen: bool
    can_self_update: bool
    mode: str
    platform: str
    updates_dir: str
    proxy_configured: bool = False
    token_configured: bool = False
    last_check: UpdateCheckResult | None = None
    download: UpdateDownloadState


class UpdateApplyResult(BaseModel):
    ok: bool
    message: str
    version: str = ""


class SystemInfo(BaseModel):
    app: str
    version: str
    tagline: str = ""
    frozen: bool
    os: str
    python: str
    data_dir: str
    db_path: str
    updates_dir: str
    repo_url: str
    lan_urls: list[str] = []
