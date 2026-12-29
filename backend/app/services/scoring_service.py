"""选品评分服务：八维加权评分 + 硬性门槛一票否决。"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Mapping

from ..constants import DECISION_LABELS, DIMENSION_FIELDS, DIMENSION_LABELS, DIMENSION_RATING_FIELDS
from ..models.entities import DimensionResult, GateResult, ScoreResult
from ..serialization import to_jsonable
from ..utils import now_iso, pct
from .profit_service import ProfitService, dec, q_money
from .rules_service import RulesService

SCORE_QUANT = Decimal("0.01")


class ScoringService:
    def __init__(self, rules_service: RulesService, profit_service: ProfitService):
        self.rules_service = rules_service
        self.profit_service = profit_service

    def score(self, product: Mapping[str, Any], rules: dict | None = None) -> ScoreResult:
        rules = rules or self.rules_service.load()
        weights = {key: dec(rules["weights"][key]) for key in DIMENSION_FIELDS}
        rating_min = int(rules["ratings"]["gate_min"])
        profit_cfg = rules["profit"]
        min_margin = dec(profit_cfg["minimum_net_margin"])
        target_margin = dec(profit_cfg["target_net_margin"])
        thresholds = rules["decision_thresholds"]

        profit = self.profit_service.calculate(
            product,
            minimum_net_margin=min_margin,
            target_net_margin=target_margin,
            currency=str(rules.get("currency", "USD")),
        )

        dimensions: list[DimensionResult] = []
        for key in DIMENSION_FIELDS:
            label = DIMENSION_LABELS[key]
            if key == "profit":
                raw_ratio = (profit.net_margin / target_margin * Decimal("100")) if target_margin > 0 else Decimal("0")
                raw = raw_ratio.quantize(SCORE_QUANT, rounding=ROUND_HALF_UP)
                capped = min(Decimal("100"), max(Decimal("0"), raw))
                note = (
                    f"净利率 {pct(profit.net_margin)} ÷ 目标净利率 {pct(target_margin)} × 100 = {raw}，"
                    f"按 0–100 截断后为 {capped}"
                )
                dimensions.append(
                    DimensionResult(key, label, None, capped, weights[key], Decimal("0"), note)
                )
                continue
            rating_field = DIMENSION_RATING_FIELDS[key]
            rating = int(product[rating_field])
            raw = (Decimal(rating) * Decimal("20")).quantize(SCORE_QUANT, rounding=ROUND_HALF_UP)
            dimensions.append(
                DimensionResult(
                    key,
                    label,
                    rating,
                    raw,
                    weights[key],
                    Decimal("0"),
                    f"专家评分 {rating}/5 × 20 = {raw}",
                )
            )

        total = Decimal("0")
        finalized: list[DimensionResult] = []
        for dim in dimensions:
            weighted = (dim.raw_score * dim.weight).quantize(SCORE_QUANT, rounding=ROUND_HALF_UP)
            total += weighted
            finalized.append(
                DimensionResult(
                    dim.key,
                    dim.name,
                    dim.rating,
                    dim.raw_score,
                    dim.weight,
                    weighted,
                    dim.explanation,
                )
            )
        total = total.quantize(SCORE_QUANT, rounding=ROUND_HALF_UP)

        gate_checks: dict[str, tuple[bool, str]] = {
            "stable_demand": self._demand_gate(product, rating_min),
            "competition_enterable": self._rating_gate(
                "竞争机会", product["competition_rating"], rating_min
            ),
            "profit_meets_minimum": (
                profit.meets_minimum_margin,
                f"净利率 {pct(profit.net_margin)} {'达到' if profit.meets_minimum_margin else '低于'}"
                f"最低要求 {pct(min_margin)}",
            ),
            "supply_chain_stable": self._rating_gate(
                "供应链", product["supply_chain_rating"], rating_min
            ),
            "logistics_suitable": self._rating_gate(
                "物流仓储", product["logistics_rating"], rating_min
            ),
            "compliance_low_risk": self._rating_gate(
                "合规安全", product["compliance_rating"], rating_min
            ),
            "after_sales_manageable": self._rating_gate(
                "售后可控", product["after_sales_rating"], rating_min
            ),
            "platform_matched": (
                bool(product["platform_matched"]),
                "已确认平台与模式匹配" if product["platform_matched"] else "平台与模式尚未确认匹配",
            ),
        }

        gates: list[GateResult] = []
        for definition in rules["hard_gates"]:
            code = definition["code"]
            passed, reason = gate_checks[code]
            gates.append(GateResult(code=code, name=definition["name"], passed=bool(passed), reason=reason))

        hard_gate_passed = all(g.passed for g in gates)
        failed = [g for g in gates if not g.passed]

        kd = dec(thresholds["key_development"])
        sb = dec(thresholds["small_batch_test"])
        watch = dec(thresholds["watch"])

        if failed:
            decision = "reject"
            reasons = [
                "硬性门槛未通过：" + "、".join(g.name for g in failed),
                "规则：任一硬性门槛未通过即淘汰，总分不参与最终决策。",
            ]
        elif total >= kd:
            decision = "key_development"
            reasons = [f"全部硬性门槛通过；综合得分 {total} 不低于重点开发阈值 {kd}。"]
        elif total >= sb:
            decision = "small_batch_test"
            reasons = [f"全部硬性门槛通过；综合得分 {total} 处于小批量测试区间 [{sb}, {kd})。"]
        elif total >= watch:
            decision = "watch"
            reasons = [f"全部硬性门槛通过；综合得分 {total} 处于观察区间 [{watch}, {sb})。"]
        else:
            decision = "reject"
            reasons = [f"全部硬性门槛通过，但综合得分 {total} 低于观察阈值 {watch}，建议淘汰。"]

        return ScoreResult(
            dimensions=finalized,
            hard_gates=gates,
            total_score=total,
            hard_gate_passed=hard_gate_passed,
            decision=decision,
            decision_label=DECISION_LABELS[decision],
            reasons=reasons,
            profit=profit,
            rules_version=str(rules.get("version", "")),
        )

    @staticmethod
    def _demand_gate(product: Mapping[str, Any], rating_min: int) -> tuple[bool, str]:
        rating = int(product["demand_rating"])
        if not bool(product["demand_verified"]):
            return False, "需求尚未验证：缺少真实需求证据"
        if rating < rating_min:
            return False, f"需求已验证，但需求强度评分 {rating}/5 低于门槛 {rating_min}/5"
        return True, f"需求已验证，需求强度评分 {rating}/5 达到门槛 {rating_min}/5"

    @staticmethod
    def _rating_gate(label: str, rating_value: Any, rating_min: int) -> tuple[bool, str]:
        rating = int(rating_value)
        if rating < rating_min:
            return False, f"{label}评分 {rating}/5 低于门槛 {rating_min}/5"
        return True, f"{label}评分 {rating}/5 达到门槛 {rating_min}/5"

    def build_snapshot(self, product_id: int, result: ScoreResult) -> dict[str, Any]:
        """转换为 product_scores 表的一行（JSON 列已序列化）。"""
        dim_scores = {dim.key: dim.raw_score for dim in result.dimensions}
        profit = result.profit
        calculation = {
            "dimensions": [
                {
                    "key": d.key,
                    "name": d.name,
                    "rating": d.rating,
                    "raw_score": d.raw_score,
                    "weight": d.weight,
                    "weighted_score": d.weighted_score,
                    "explanation": d.explanation,
                }
                for d in result.dimensions
            ],
            "total_score": result.total_score,
            "hard_gate_passed": result.hard_gate_passed,
            "decision": result.decision,
            "decision_label": result.decision_label,
            "reasons": result.reasons,
            "rules_version": result.rules_version,
        }
        return {
            "product_id": product_id,
            "demand_score": dim_scores["demand"],
            "competition_score": dim_scores["competition"],
            "profit_score": dim_scores["profit"],
            "supply_chain_score": dim_scores["supply_chain"],
            "logistics_score": dim_scores["logistics"],
            "compliance_score": dim_scores["compliance"],
            "after_sales_score": dim_scores["after_sales"],
            "growth_score": dim_scores["growth"],
            "total_score": result.total_score,
            "hard_gate_passed": result.hard_gate_passed,
            "hard_gates_json": json.dumps(to_jsonable(result.hard_gates), ensure_ascii=False),
            "decision": result.decision,
            "decision_label": result.decision_label,
            "reasons_json": json.dumps(result.reasons, ensure_ascii=False),
            "net_profit": q_money(profit.gross_profit),
            "net_margin": profit.net_margin,
            "breakeven_acos": profit.breakeven_acos,
            "profit_json": json.dumps(to_jsonable(profit), ensure_ascii=False),
            "calculation_json": json.dumps(to_jsonable(calculation), ensure_ascii=False),
            "rules_version": result.rules_version,
            "created_at": now_iso(),
        }
