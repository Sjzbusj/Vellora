"""八维加权评分与硬性门槛一票否决测试（含决策阈值边界）。"""
from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from backend.app.services.profit_service import ProfitService
from backend.app.services.scoring_service import ScoringService
from backend.app.services.rules_service import RulesService
from backend.tests.helpers import scoring_input

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def rules() -> dict:
    return RulesService(ROOT / "rules" / "selection_rules.json").load()


@pytest.fixture(scope="module")
def scoring() -> ScoringService:
    service = ScoringService(RulesService(ROOT / "rules" / "selection_rules.json"), ProfitService())
    return service


def dim_map(result) -> dict:
    return {d.key: d for d in result.dimensions}


def test_default_product_scores_80_22_and_is_key_development(scoring: ScoringService):
    result = scoring.score(scoring_input())

    assert result.hard_gate_passed is True
    assert result.total_score == Decimal("80.22")
    assert result.decision == "key_development"
    assert result.decision_label == "重点开发"
    assert all(g.passed for g in result.hard_gates)

    dims = dim_map(result)
    # 非利润七维：评分 4/5 → 80 分；利润维：净利率 20.30% ÷ 目标 25% × 100 = 81.20
    assert dims["demand"].raw_score == Decimal("80.00")
    assert dims["demand"].weighted_score == Decimal("16.00")
    assert dims["competition"].weighted_score == Decimal("14.40")
    assert dims["profit"].rating is None
    assert dims["profit"].raw_score == Decimal("81.20")
    assert dims["profit"].weighted_score == Decimal("14.62")   # 81.20 × 18% = 14.616 → 14.62
    assert dims["supply_chain"].weighted_score == Decimal("9.60")
    assert dims["logistics"].weighted_score == Decimal("8.00")
    assert dims["compliance"].weighted_score == Decimal("8.00")
    assert dims["after_sales"].weighted_score == Decimal("6.40")
    assert dims["growth"].weighted_score == Decimal("3.20")


def test_weights_sum_to_one_hundred_percent(scoring: ScoringService, rules: dict):
    assert sum(Decimal(str(w)) for w in rules["weights"].values()) == Decimal("1")
    assert [g["code"] for g in rules["hard_gates"]] == [
        "stable_demand",
        "competition_enterable",
        "profit_meets_minimum",
        "supply_chain_stable",
        "logistics_suitable",
        "compliance_low_risk",
        "after_sales_manageable",
        "platform_matched",
    ]


def test_weighted_scores_round_half_up_per_dimension(scoring: ScoringService):
    """净利率 16.30% → 利润维原始分 65.20，加权 65.20 × 18% = 11.736 → 11.74。"""
    result = scoring.score(scoring_input(advertising_cost="12.00"))
    dims = dim_map(result)

    assert dims["profit"].raw_score == Decimal("65.20")
    assert dims["profit"].weighted_score == Decimal("11.74")
    assert result.total_score == Decimal("77.34")
    assert result.decision == "small_batch_test"   # 65 ≤ 77.34 < 80


def test_watch_band_between_50_and_65(scoring: ScoringService):
    result = scoring.score(
        scoring_input(
            demand_rating=3, competition_rating=3, supply_chain_rating=3, logistics_rating=3,
            compliance_rating=3, after_sales_rating=3, growth_rating=3,
        )
    )
    dims = dim_map(result)
    assert result.hard_gate_passed is True
    assert dims["profit"].weighted_score == Decimal("14.62")
    assert result.total_score == Decimal("63.82")
    assert result.decision == "watch"   # 50 ≤ 63.82 < 65


def test_profit_dimension_is_capped_at_100(scoring: ScoringService):
    result = scoring.score(
        scoring_input(
            purchase_price="10.00", first_leg_shipping_cost="0", last_leg_shipping_cost="0",
            platform_fee_rate="0", advertising_cost="0", storage_cost="0", return_rate="0",
            return_handling_cost="0", warranty_cost="0", tax_rate="0", exchange_loss_rate="0",
        )
    )
    dims = dim_map(result)
    assert dims["profit"].raw_score == Decimal("100")  # 净利率 90% ÷ 25% × 100 = 360 → 截断 100
    assert dims["profit"].weighted_score == Decimal("18.00")
    assert result.total_score == Decimal("83.60")
    assert result.decision == "key_development"


def test_profit_dimension_is_floored_at_zero(scoring: ScoringService):
    result = scoring.score(scoring_input(purchase_price="60.00", advertising_cost="8.00"))
    dims = dim_map(result)
    profit = result.profit
    assert profit.gross_profit < 0
    assert dims["profit"].raw_score == Decimal("0.00")
    assert dims["profit"].weighted_score == Decimal("0.00")
    # 利润维 0 分，其余 7 维 4 分 → 65.60
    assert result.total_score == Decimal("65.60")
    # 净利率为负 → 利润门槛一票否决
    failed = [g.code for g in result.hard_gates if not g.passed]
    assert failed == ["profit_meets_minimum"]
    assert result.hard_gate_passed is False
    assert result.decision == "reject"


def test_hard_gate_vetoes_high_total_score(scoring: ScoringService):
    """需求未验证：总分仍是 80.22（≥ 80），但硬性门槛一票否决 → 淘汰。"""
    result = scoring.score(scoring_input(demand_verified=False))

    assert result.total_score == Decimal("80.22")
    assert result.hard_gate_passed is False
    assert result.decision == "reject"
    assert result.reasons[0].startswith("硬性门槛未通过：")
    assert "真实稳定需求" in result.reasons[0]
    failed = [g for g in result.hard_gates if not g.passed]
    assert [g.code for g in failed] == ["stable_demand"]
    assert "需求尚未验证" in failed[0].reason


@pytest.mark.parametrize(
    ("overrides", "gate_code"),
    [
        ({"demand_rating": 2}, "stable_demand"),
        ({"competition_rating": 2}, "competition_enterable"),
        ({"supply_chain_rating": 2}, "supply_chain_stable"),
        ({"logistics_rating": 2}, "logistics_suitable"),
        ({"compliance_rating": 2}, "compliance_low_risk"),
        ({"after_sales_rating": 2}, "after_sales_manageable"),
        ({"platform_matched": False}, "platform_matched"),
        ({"demand_rating": 3, "demand_verified": False}, "stable_demand"),
    ],
)
def test_each_hard_gate_can_veto(scoring: ScoringService, overrides: dict, gate_code: str):
    result = scoring.score(scoring_input(**overrides))
    assert result.hard_gate_passed is False
    assert result.decision == "reject"
    failed = [g.code for g in result.hard_gates if not g.passed]
    assert gate_code in failed


def test_rating_gate_minimum_is_three(scoring: ScoringService):
    result = scoring.score(
        scoring_input(
            demand_rating=3, competition_rating=3, supply_chain_rating=3, logistics_rating=3,
            compliance_rating=3, after_sales_rating=3, growth_rating=3,
        )
    )
    assert result.hard_gate_passed is True    # 3 分刚好达到门槛
    assert all(g.passed for g in result.hard_gates)


def test_profit_gate_requires_minimum_net_margin(scoring: ScoringService):
    # 售价 100，非广告成本 71.70 + 广告 15.00 = 86.70 → 净利率 13.30% < 15%
    result = scoring.score(scoring_input(advertising_cost="15.00"))
    profit = result.profit
    assert profit.net_margin == Decimal("0.1330")
    assert profit.meets_minimum_margin is False
    failed = [g for g in result.hard_gates if not g.passed]
    assert [g.code for g in failed] == ["profit_meets_minimum"]
    assert "低于最低要求 15.00%" in failed[0].reason
    assert result.decision == "reject"


def test_thresholds_come_from_rules_config(scoring: ScoringService, rules: dict):
    custom = copy.deepcopy(rules)
    custom["decision_thresholds"] = {"key_development": 95, "small_batch_test": 90, "watch": 75}
    result = scoring.score(scoring_input(), custom)
    assert result.total_score == Decimal("80.22")
    assert result.hard_gate_passed is True
    assert result.decision == "watch"          # 75 ≤ 80.22 < 90

    custom_low = copy.deepcopy(rules)
    custom_low["decision_thresholds"] = {"key_development": 90, "small_batch_test": 85, "watch": 88}
    strict = scoring.score(scoring_input(), custom_low)
    assert strict.hard_gate_passed is True
    assert strict.decision == "reject"          # 全部门槛通过，但总分 80.22 < 观察阈值 88
    assert "低于观察阈值" in strict.reasons[0]


def test_minimum_margin_also_comes_from_rules_config(scoring: ScoringService, rules: dict):
    custom = copy.deepcopy(rules)
    custom["profit"] = {"minimum_net_margin": 0.20, "target_net_margin": 0.25}
    # 默认产品净利率 20.30% ≥ 20% 仍通过；16.30% 则不再通过
    assert scoring.score(scoring_input(), custom).hard_gate_passed is True
    result = scoring.score(scoring_input(advertising_cost="12.00"), custom)
    assert result.hard_gate_passed is False
    assert [g.code for g in result.hard_gates if not g.passed] == ["profit_meets_minimum"]


def test_snapshot_is_json_serializable_and_consistent(scoring: ScoringService):
    result = scoring.score(scoring_input())
    snapshot = scoring.build_snapshot(42, result)

    assert snapshot["product_id"] == 42
    assert snapshot["total_score"] == Decimal("80.22")
    assert snapshot["decision"] == "key_development"
    assert snapshot["net_margin"] == Decimal("0.2030")
    assert snapshot["net_profit"] == Decimal("20.30")
    assert snapshot["profit_score"] == Decimal("81.20")
    assert snapshot["rules_version"] == "1.0.0"

    gates = json.loads(snapshot["hard_gates_json"])
    assert len(gates) == 8 and all(g["passed"] is True for g in gates)
    calculation = json.loads(snapshot["calculation_json"])
    assert len(calculation["dimensions"]) == 8
    assert calculation["total_score"] == "80.22"
    assert json.loads(snapshot["profit_json"])["gross_profit"] == "20.30"
