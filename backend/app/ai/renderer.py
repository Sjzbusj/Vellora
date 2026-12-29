"""把结构化选品结果渲染成 Markdown 报告（9 个固定章节）。"""
from __future__ import annotations

from typing import Any


def _cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _pct_text(value: str) -> str:
    return value


def render_markdown(structured: dict[str, Any], context: dict[str, Any], meta: dict[str, Any]) -> str:
    product = context["product"]
    profit = context["profit"]
    score = context["score"]
    currency = profit.get("currency", "USD")
    lines: list[str] = []

    lines.append(f"# {product['name']} · 选品分析报告")
    lines.append("")
    lines.append(
        f"> SKU：`{product['sku']}` ｜ 品类：{product['category']} ｜ 平台：{product['marketplace']} ｜ "
        f"市场：{product['country']} ｜ 综合得分：**{score['total_score']}** ｜ 结论：**{structured['final_decision']}**"
    )
    lines.append(
        f"> 生成方式：{meta.get('provider_label', meta.get('provider', ''))} / {meta.get('model', '')} ｜ "
        f"提示词版本：{meta.get('prompt_version', '')} ｜ 生成时间：{meta.get('generated_at', '')}"
    )
    lines.append("")
    lines.append("## 1. 最终结论")
    lines.append("")
    lines.append(f"**{structured['final_decision']}**（综合得分 {score['total_score']}）")
    lines.append("")
    lines.append(structured["summary"])
    lines.append("")
    for reason in score.get("reasons", []):
        lines.append(f"- {reason}")
    lines.append("")

    lines.append("## 2. 硬性门槛检查")
    lines.append("")
    lines.append("| 硬性门槛 | 结果 | 判定依据 |")
    lines.append("| --- | --- | --- |")
    for gate in structured["hard_gates"]:
        status = "通过" if gate["passed"] else "未通过（一票否决）"
        lines.append(f"| {_cell(gate['name'])} | {status} | {_cell(gate['reason'])} |")
    lines.append("")
    lines.append(
        f"硬性门槛整体结果：**{'全部通过' if score['hard_gate_passed'] else '未通过'}**。"
    )
    lines.append("")

    lines.append("## 3. 八维评分表")
    lines.append("")
    lines.append("| 维度 | 维度得分 | 权重 | 加权得分 |")
    lines.append("| --- | ---: | ---: | ---: |")
    for row in structured["score_table"]:
        lines.append(f"| {_cell(row['dimension'])} | {row['score']} | {row['weight']} | {row['weighted_score']} |")
    lines.append(f"| **合计** |  | **100%** | **{score['total_score']}** |")
    lines.append("")

    lines.append("## 4. 利润测算")
    lines.append("")
    lines.append("| 项目 | 金额 / 比例 |")
    lines.append("| --- | ---: |")
    lines.append(f"| 预计售价 | {profit['sell_price']} {currency} |")
    lines.append(f"| 采购成本 | {profit['purchase_price']} {currency} |")
    lines.append(f"| 头程运费 | {profit['first_leg_shipping_cost']} {currency} |")
    lines.append(f"| 尾程运费 | {profit['last_leg_shipping_cost']} {currency} |")
    lines.append(
        f"| 平台佣金（{_pct_text(_pct(profit['platform_fee_rate']))}） | {profit['platform_fee']} {currency} |"
    )
    lines.append(f"| 广告费（单件） | {profit['advertising_cost']} {currency} |")
    lines.append(f"| 仓储费 | {profit['storage_cost']} {currency} |")
    lines.append(
        f"| 退货摊销（退货率 {_pct(profit['return_rate'])}） | {profit['return_amortization']} {currency} |"
    )
    lines.append(f"| 质保/售后费 | {profit['warranty_cost']} {currency} |")
    lines.append(f"| 税费（{_pct(profit['tax_rate'])}） | {profit['tax']} {currency} |")
    lines.append(f"| 汇损（{_pct(profit['exchange_loss_rate'])}） | {profit['exchange_loss']} {currency} |")
    lines.append(f"| **单件毛利（已扣广告费）** | **{profit['gross_profit']} {currency}** |")
    lines.append(f"| **净利率** | **{_pct(profit['net_margin'])}** |")
    lines.append(f"| 目标净利率 | {_pct(profit['target_net_margin'])} |")
    lines.append(f"| 目标利润 | {profit['target_profit']} {currency} |")
    lines.append(f"| 可承受广告成本 | {profit['affordable_ad_cost']} {currency} |")
    lines.append(f"| **保本 ACOS（扣目标利润后）** | **{_pct(profit['breakeven_acos'])}** |")
    lines.append(f"| 当前广告费率 | {_pct(profit['advertising_rate'])} |")
    lines.append("")
    lines.append(
        "> 口径：保本 ACOS =（预计售价 − 采购 − 头程 − 尾程 − 平台佣金 − 仓储 − 退货摊销 − 质保售后 − 税费 − 汇损 − 目标利润）÷ 预计售价。"
        "所有金额由系统使用 Decimal 计算并保留到分。"
    )
    lines.append("")

    lines.append("## 5. 最大风险")
    lines.append("")
    lines.append(structured["biggest_risk"])
    lines.append("")

    lines.append("## 6. 差异化方向")
    lines.append("")
    for item in structured["differentiation"]:
        lines.append(f"- {item}")
    lines.append("")

    lines.append("## 7. 关键词与 Listing 方向")
    lines.append("")
    for item in structured["keywords"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("> 以上仅为关键词与 listing 方向，不代表搜索量或排名数据；正式使用前需用平台关键词工具验证。")
    lines.append("")

    lines.append("## 8. 下一步行动")
    lines.append("")
    for idx, item in enumerate(structured["next_actions"], start=1):
        lines.append(f"{idx}. {item}")
    lines.append("")

    lines.append("## 9. 缺失数据和待验证项")
    lines.append("")
    for item in structured["missing_data"]:
        lines.append(f"- [ ] {item}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(
        "*说明：本报告中的评分、门槛判定与利润数字来自系统规则引擎；AI 仅基于结构化数据生成解释与行动建议。"
        "未接入平台实时数据，所有市场数据均需人工验证后才能作为投资决策依据。*"
    )
    lines.append("")
    return "\n".join(lines)


def _pct(value: Any) -> str:
    from decimal import Decimal, ROUND_HALF_UP

    d = Decimal(str(value))
    return f"{(d * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"
