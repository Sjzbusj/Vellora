"""AI 报告、导入批次等 Pydantic 模型。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str | None = Field(default=None, description="mock / openai_compatible / opencode，默认取服务端 AI_PROVIDER")


class AIReportSummary(BaseModel):
    id: int
    product_id: int
    score_id: int | None
    provider: str
    model_name: str
    prompt_version: str
    status: str
    error_message: str
    created_at: str


class AIReportOut(AIReportSummary):
    report_markdown: str = ""
    structured_result: dict[str, Any] = {}
    raw_response: str = ""


class ProviderHealth(BaseModel):
    name: str
    label: str
    available: bool
    is_default: bool
    message: str
    model: str = ""


class AISettingsOpenAI(BaseModel):
    """OpenAI 兼容接口配置。api_key 留空/不传表示保持原密钥不变。"""

    model_config = ConfigDict(extra="forbid")
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=200)
    api_key: str | None = Field(default=None, max_length=500)
    clear_api_key: bool = False
    timeout_seconds: float = Field(default=90, ge=5, le=900)


class AISettingsOpenCode(BaseModel):
    """OpenCode CLI 配置。"""

    model_config = ConfigDict(extra="forbid")
    command: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=200)
    agent: str = Field(default="", max_length=100)
    workdir: str = Field(default="", max_length=500)
    timeout_seconds: float = Field(default=120, ge=5, le=900)


class AISettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["mock", "openai_compatible", "opencode"] = "mock"
    openai: AISettingsOpenAI = Field(default_factory=AISettingsOpenAI)
    opencode: AISettingsOpenCode = Field(default_factory=AISettingsOpenCode)
    ai_proxy: str = Field(default="", max_length=500, description="网络代理（http/https），留空则沿用系统/环境变量代理")


class AISettingsOpenAIView(BaseModel):
    base_url: str
    model: str
    api_key_set: bool
    api_key_masked: str = ""
    api_key_source: str = ""
    timeout_seconds: float


class AISettingsOpenCodeView(BaseModel):
    command: str
    model: str
    agent: str
    workdir: str
    timeout_seconds: float


class AISettingsPublic(BaseModel):
    provider: str
    provider_source: str = "env"
    ai_proxy: str = ""
    openai: AISettingsOpenAIView
    opencode: AISettingsOpenCodeView
    settings_file: str
    settings_file_exists: bool
    detected: dict[str, Any] = {}
    env_defaults: dict[str, str] = {}
    note: str = ""
    engines: list[ProviderHealth] = []


class AIModelInfo(BaseModel):
    id: str
    name: str = ""
    context_length: int | None = None
    prompt_usd_per_m: str = ""
    completion_usd_per_m: str = ""


class AIModelsRequest(BaseModel):
    """拉取远程模型列表；base_url / api_key / ai_proxy 为 None 或留空时使用当前生效配置。"""

    model_config = ConfigDict(extra="forbid")
    base_url: str = Field(default="", max_length=500)
    api_key: str | None = Field(default=None, max_length=500)
    ai_proxy: str | None = Field(default=None, max_length=500)


class AIModelsResult(BaseModel):
    base_url: str
    count: int
    models: list[AIModelInfo] = []


class AITestRequest(BaseModel):
    """测试引擎连通性：openai / opencode 段留空字段时回落到当前已保存/环境变量配置。"""

    model_config = ConfigDict(extra="forbid")
    provider: Literal["mock", "openai_compatible", "opencode"] = "mock"
    openai: AISettingsOpenAI | None = None
    opencode: AISettingsOpenCode | None = None
    ai_proxy: str | None = Field(default=None, max_length=500)


class AITestResult(BaseModel):
    ok: bool
    provider: str
    message: str
    latency_ms: int = 0
    model: str = ""
    models_count: int = 0
    detail: dict[str, Any] = {}


class ImportErrorItem(BaseModel):
    row: int
    sku: str = ""
    field: str = ""
    message: str


class ImportPreviewRow(BaseModel):
    row: int
    sku: str
    name: str
    category: str
    marketplace: str
    marketplace_label: str
    estimated_sell_price: str
    net_profit: str
    net_margin: str
    breakeven_acos: str
    total_score: str
    decision: str
    decision_label: str
    hard_gate_passed: bool


class ImportResult(BaseModel):
    batch_id: int | None = None
    filename: str
    file_type: str
    dry_run: bool
    total_rows: int
    valid_rows: int
    imported_rows: int
    error_rows: int
    errors: list[ImportErrorItem] = []
    preview: list[ImportPreviewRow] = []
    status: str


class ImportBatchOut(BaseModel):
    id: int
    filename: str
    file_type: str
    total_rows: int
    valid_rows: int
    imported_rows: int
    error_rows: int
    status: str
    errors: list[dict[str, Any]] = []
    created_at: str
