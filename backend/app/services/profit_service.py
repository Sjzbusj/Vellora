"""利润测算服务：全部使用 Decimal，金额保留到分。"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Mapping

from ..models.entities import ProfitResult

MONEY = Decimal("0.01")
RATE = Decimal("0.0001")


def dec(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def q_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def q_rate(value: Decimal) -> Decimal:
    return value.quantize(RATE, rounding=ROUND_HALF_UP)


class ProfitService:
    """按 rules.profit 中的最低净利率与目标净利率计算单件经济模型。"""

    def calculate(
        self,
        product: Mapping[str, Any],
        *,
        minimum_net_margin: Decimal | str,
        target_net_margin: Decimal | str,
        currency: str = "USD",
    ) -> ProfitResult:
        minimum = dec(minimum_net_margin)
        target = dec(target_net_margin)

        sell = q_money(dec(product["estimated_sell_price"]))
        if sell <= 0:
            raise ValueError("预计售价必须大于 0")

        purchase = q_money(dec(product["purchase_price"]))
        first_leg = q_money(dec(product["first_leg_shipping_cost"]))
        last_leg = q_money(dec(product["last_leg_shipping_cost"]))
        fee_rate = dec(product["platform_fee_rate"])
        advertising = q_money(dec(product["advertising_cost"]))
        storage = q_money(dec(product["storage_cost"]))
        return_rate = dec(product["return_rate"])
        return_handling = q_money(dec(product["return_handling_cost"]))
        warranty = q_money(dec(product["warranty_cost"]))
        tax_rate = dec(product["tax_rate"])
        fx_rate = dec(product["exchange_loss_rate"])

        platform_fee = q_money(sell * fee_rate)
        tax = q_money(sell * tax_rate)
        exchange_loss = q_money(sell * fx_rate)
        # 退货摊销 = 退货率 × (采购成本 + 头程 + 尾程 + 退货处理费)
        return_amortization = q_money(return_rate * (purchase + first_leg + last_leg + return_handling))

        total_before_ads = q_money(
            purchase
            + first_leg
            + last_leg
            + platform_fee
            + storage
            + return_amortization
            + warranty
            + tax
            + exchange_loss
        )
        total_with_ads = q_money(total_before_ads + advertising)
        gross_profit = q_money(sell - total_with_ads)
        net_margin = q_rate(gross_profit / sell)

        target_profit = q_money(sell * target)
        affordable_ad = q_money(sell - total_before_ads - target_profit)
        breakeven_acos = q_rate(affordable_ad / sell)
        advertising_rate = q_rate(advertising / sell)

        return ProfitResult(
            currency=currency,
            sell_price=sell,
            purchase_price=purchase,
            first_leg_shipping_cost=first_leg,
            last_leg_shipping_cost=last_leg,
            platform_fee_rate=fee_rate,
            platform_fee=platform_fee,
            advertising_cost=advertising,
            advertising_rate=advertising_rate,
            storage_cost=storage,
            return_rate=return_rate,
            return_handling_cost=return_handling,
            return_amortization=return_amortization,
            warranty_cost=warranty,
            tax_rate=tax_rate,
            tax=tax,
            exchange_loss_rate=fx_rate,
            exchange_loss=exchange_loss,
            total_cost_before_ads=total_before_ads,
            total_cost_with_ads=total_with_ads,
            gross_profit=gross_profit,
            net_margin=net_margin,
            target_net_margin=target,
            target_profit=target_profit,
            affordable_ad_cost=affordable_ad,
            breakeven_acos=breakeven_acos,
            minimum_net_margin=minimum,
            meets_minimum_margin=net_margin >= minimum,
        )
