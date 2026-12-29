"""利润测算单元测试：Decimal 精度、四舍五入、退货摊销与保本 ACOS 口径。"""
from __future__ import annotations

from decimal import Decimal

import pytest

from backend.app.services.profit_service import ProfitService
from backend.tests.helpers import profit_input


@pytest.fixture
def service() -> ProfitService:
    return ProfitService()


def calc(service: ProfitService, **overrides):
    return service.calculate(profit_input(**overrides), minimum_net_margin="0.15", target_net_margin="0.25")


def test_profit_model_matches_hand_calculation(service: ProfitService):
    """售价 100、成本合计 83.70（含广告 12）→ 单件毛利 16.30、净利率 16.30%、保本 ACOS 3.30%。"""
    result = calc(service)

    assert result.sell_price == Decimal("100.00")
    assert result.platform_fee == Decimal("15.00")          # 100 × 15%
    assert result.return_amortization == Decimal("2.70")    # 5% × (30 + 10 + 8 + 6)
    assert result.tax == Decimal("2.00")                    # 100 × 2%
    assert result.exchange_loss == Decimal("0.50")          # 100 × 0.5%
    assert result.total_cost_before_ads == Decimal("71.70")
    assert result.total_cost_with_ads == Decimal("83.70")
    assert result.gross_profit == Decimal("16.30")
    assert result.net_margin == Decimal("0.1630")
    assert result.advertising_rate == Decimal("0.1200")
    assert result.target_profit == Decimal("25.00")         # 100 × 25%
    assert result.affordable_ad_cost == Decimal("3.30")     # 100 − 71.70 − 25.00
    assert result.breakeven_acos == Decimal("0.0330")
    assert result.meets_minimum_margin is True              # 16.30% ≥ 15%


def test_all_amounts_are_decimals_quantized_to_cents(service: ProfitService):
    result = calc(service, estimated_sell_price="99.99", platform_fee_rate="0.15")

    money_fields = [
        result.sell_price, result.purchase_price, result.first_leg_shipping_cost, result.last_leg_shipping_cost,
        result.platform_fee, result.advertising_cost, result.storage_cost, result.return_amortization,
        result.return_handling_cost, result.warranty_cost, result.tax, result.exchange_loss,
        result.total_cost_before_ads, result.total_cost_with_ads, result.gross_profit,
        result.target_profit, result.affordable_ad_cost,
    ]
    for value in money_fields:
        assert isinstance(value, Decimal)
        assert value.as_tuple().exponent == -2, f"{value} 未保留到分"

    # 99.99 × 15% = 14.9985 → ROUND_HALF_UP → 15.00
    assert result.platform_fee == Decimal("15.00")


def test_rounding_is_half_up(service: ProfitService):
    # 10.10 × 5% = 0.505 → 0.51（half up，而非银行家舍入的 0.50）
    tax = calc(
        service,
        estimated_sell_price="10.10",
        purchase_price="0",
        first_leg_shipping_cost="0",
        last_leg_shipping_cost="0",
        platform_fee_rate="0",
        advertising_cost="0",
        storage_cost="0",
        return_rate="0",
        return_handling_cost="0",
        warranty_cost="0",
        tax_rate="0.05",
        exchange_loss_rate="0",
    )
    assert tax.tax == Decimal("0.51")


def test_zero_return_rate_produces_zero_amortization(service: ProfitService):
    result = calc(service, return_rate="0")
    assert result.return_amortization == Decimal("0.00")
    assert result.gross_profit == Decimal("19.00")  # 原 16.30 + 2.70 退货摊销
    assert result.net_margin == Decimal("0.1900")


def test_negative_margin_is_reported_and_fails_minimum(service: ProfitService):
    result = calc(service, advertising_cost="40.00")
    assert result.gross_profit == Decimal("-11.70")
    assert result.net_margin == Decimal("-0.1170")
    assert result.meets_minimum_margin is False
    assert result.advertising_rate == Decimal("0.4000")
    # 保本 ACOS 只看「售价 − 非广告成本 − 目标利润」，与当前广告费无关：仍为 3.30%
    assert result.breakeven_acos == Decimal("0.0330")
    # 实际广告费率 40% 远高于保本 ACOS 3.30%，所以亏损
    assert result.advertising_rate > result.breakeven_acos


def test_minimum_margin_flag_follows_rule_value(service: ProfitService):
    strict = service.calculate(
        profit_input(), minimum_net_margin="0.20", target_net_margin="0.25"
    )
    assert strict.meets_minimum_margin is False   # 16.30% < 20%
    loose = service.calculate(
        profit_input(), minimum_net_margin="0.10", target_net_margin="0.25"
    )
    assert loose.meets_minimum_margin is True


def test_zero_sell_price_is_rejected(service: ProfitService):
    with pytest.raises(ValueError):
        calc(service, estimated_sell_price="0")


def test_high_margin_caps_below_one_hundred_percent_acos(service: ProfitService):
    result = calc(
        service,
        purchase_price="10.00",
        first_leg_shipping_cost="0",
        last_leg_shipping_cost="0",
        platform_fee_rate="0",
        advertising_cost="0",
        storage_cost="0",
        return_rate="0",
        return_handling_cost="0",
        warranty_cost="0",
        tax_rate="0",
        exchange_loss_rate="0",
    )
    assert result.gross_profit == Decimal("90.00")
    assert result.net_margin == Decimal("0.9000")
    # 售价 100 − 非广告成本 10 − 目标利润 25 = 65 → 保本 ACOS 65%
    assert result.breakeven_acos == Decimal("0.6500")
