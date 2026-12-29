"""领域计算结果对象（与 API 的 Pydantic schema 区分）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class GateResult:
    code: str
    name: str
    passed: bool
    reason: str


@dataclass(frozen=True)
class DimensionResult:
    key: str
    name: str
    rating: int | None
    raw_score: Decimal
    weight: Decimal
    weighted_score: Decimal
    explanation: str


@dataclass(frozen=True)
class ProfitResult:
    currency: str
    sell_price: Decimal
    purchase_price: Decimal
    first_leg_shipping_cost: Decimal
    last_leg_shipping_cost: Decimal
    platform_fee_rate: Decimal
    platform_fee: Decimal
    advertising_cost: Decimal
    advertising_rate: Decimal
    storage_cost: Decimal
    return_rate: Decimal
    return_handling_cost: Decimal
    return_amortization: Decimal
    warranty_cost: Decimal
    tax_rate: Decimal
    tax: Decimal
    exchange_loss_rate: Decimal
    exchange_loss: Decimal
    total_cost_before_ads: Decimal
    total_cost_with_ads: Decimal
    gross_profit: Decimal
    net_margin: Decimal
    target_net_margin: Decimal
    target_profit: Decimal
    affordable_ad_cost: Decimal
    breakeven_acos: Decimal
    minimum_net_margin: Decimal
    meets_minimum_margin: bool

    def to_dict(self) -> dict:
        data = dict(self.__dict__)
        return data


@dataclass
class ScoreResult:
    dimensions: list[DimensionResult]
    hard_gates: list[GateResult]
    total_score: Decimal
    hard_gate_passed: bool
    decision: str
    decision_label: str
    reasons: list[str]
    profit: ProfitResult
    rules_version: str
    extra: dict = field(default_factory=dict)
