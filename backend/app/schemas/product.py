"""产品相关的 Pydantic 模型。"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..constants import MARKETPLACES, RATE_FIELDS

MONEY_QUANT = Decimal("0.01")
RATE_QUANT = Decimal("0.000001")
NON_NEGATIVE_MONEY = Annotated[Decimal, Field(ge=0, max_digits=14)]
POSITIVE_MONEY = Annotated[Decimal, Field(gt=0, max_digits=14)]
RATE = Annotated[Decimal, Field(ge=0, le=1, max_digits=7)]
RATING = Annotated[int, Field(ge=1, le=5)]


class ProductBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=100)
    marketplace: str = Field(min_length=1, max_length=32)
    country: str = Field(default="US", min_length=2, max_length=2)
    product_url: str = Field(default="", max_length=1000)
    supplier_name: str = Field(default="", max_length=200)

    purchase_price: NON_NEGATIVE_MONEY
    moq: Annotated[int, Field(ge=1, le=1_000_000)] = 1
    weight_kg: NON_NEGATIVE_MONEY = Decimal("0")
    package_length_cm: NON_NEGATIVE_MONEY = Decimal("0")
    package_width_cm: NON_NEGATIVE_MONEY = Decimal("0")
    package_height_cm: NON_NEGATIVE_MONEY = Decimal("0")

    estimated_sell_price: POSITIVE_MONEY
    first_leg_shipping_cost: NON_NEGATIVE_MONEY = Decimal("0")
    last_leg_shipping_cost: NON_NEGATIVE_MONEY = Decimal("0")
    platform_fee_rate: RATE = Decimal("0")
    advertising_cost: NON_NEGATIVE_MONEY = Decimal("0")
    storage_cost: NON_NEGATIVE_MONEY = Decimal("0")
    return_rate: RATE = Decimal("0")
    return_handling_cost: NON_NEGATIVE_MONEY = Decimal("0")
    warranty_cost: NON_NEGATIVE_MONEY = Decimal("0")
    tax_rate: RATE = Decimal("0")
    exchange_loss_rate: RATE = Decimal("0")

    demand_rating: RATING
    demand_verified: bool = False
    competition_rating: RATING
    supply_chain_rating: RATING
    logistics_rating: RATING
    compliance_rating: RATING
    after_sales_rating: RATING
    growth_rating: RATING
    platform_matched: bool = False

    notes: str = Field(default="", max_length=4000)
    status: Literal["active", "archived"] = "active"

    @field_validator("sku")
    @classmethod
    def _normalize_sku(cls, value: str) -> str:
        if not value or any(ch.isspace() for ch in value):
            raise ValueError("SKU 不能为空且不能包含空白字符")
        return value.upper()

    @field_validator("country")
    @classmethod
    def _validate_country(cls, value: str) -> str:
        value = value.upper()
        if not value.isalpha():
            raise ValueError("国家/市场请填写两位字母代码，例如 US、CA、UK、DE")
        return value

    @field_validator("marketplace")
    @classmethod
    def _validate_marketplace(cls, value: str) -> str:
        if value not in MARKETPLACES:
            allowed = "、".join(MARKETPLACES.keys())
            raise ValueError(f"平台必须是以下编码之一：{allowed}")
        return value

    @field_validator(
        "purchase_price",
        "estimated_sell_price",
        "first_leg_shipping_cost",
        "last_leg_shipping_cost",
        "advertising_cost",
        "storage_cost",
        "return_handling_cost",
        "warranty_cost",
        "weight_kg",
        "package_length_cm",
        "package_width_cm",
        "package_height_cm",
    )
    @classmethod
    def _quantize_money(cls, value: Decimal) -> Decimal:
        return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    @field_validator(*RATE_FIELDS)
    @classmethod
    def _quantize_rate(cls, value: Decimal) -> Decimal:
        return value.quantize(RATE_QUANT, rounding=ROUND_HALF_UP)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(ProductBase):
    pass


class ProductOut(ProductBase):
    id: int
    created_at: str
    updated_at: str


class ProductListItem(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    marketplace: str
    marketplace_label: str
    country: str
    supplier_name: str
    estimated_sell_price: Decimal
    purchase_price: Decimal
    demand_rating: int
    demand_verified: bool
    notes: str
    status: str
    created_at: str
    updated_at: str
    score_id: int | None = None
    total_score: Decimal | None = None
    decision: str | None = None
    decision_label: str | None = None
    hard_gate_passed: bool | None = None
    net_profit: Decimal | None = None
    net_margin: Decimal | None = None
    breakeven_acos: Decimal | None = None
    scored_at: str | None = None


class ProductListResponse(BaseModel):
    items: list[ProductListItem]
    total: int
    limit: int
    offset: int
    categories: list[str] = []
    marketplaces: list[dict[str, str]] = []


class ScoreSummary(BaseModel):
    id: int
    product_id: int
    demand_score: Decimal
    competition_score: Decimal
    profit_score: Decimal
    supply_chain_score: Decimal
    logistics_score: Decimal
    compliance_score: Decimal
    after_sales_score: Decimal
    growth_score: Decimal
    total_score: Decimal
    hard_gate_passed: bool
    hard_gates: list[dict]
    decision: str
    decision_label: str
    reasons: list[str]
    net_profit: Decimal
    net_margin: Decimal
    breakeven_acos: Decimal
    profit: dict
    calculation: dict
    rules_version: str
    created_at: str


class ProductDetail(ProductOut):
    latest_score: ScoreSummary | None = None
    score_history: list[ScoreSummary] = []
