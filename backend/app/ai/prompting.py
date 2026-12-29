"""提示词、上下文和确定性字段合成。AI 只负责解释，确定性结论由系统覆盖写入。"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from ..constants import MARKETPLACES
from ..utils import pct
from .base import AIProviderError

PROMPT_VERSION = "selection-report-v1"

SYSTEM_PROMPT = """你是一名跨境电商选品分析师，服务对象是做北美市场（以美国为主）皮卡与重卡外部改装件的运营团队。
你的任务是：只基于用户提供的结构化产品、利润测算、八维评分与硬性门槛结果，生成选品分析解释。

硬性规则：
1. 最终结论、硬性门槛结果、八维评分、利润数字全部由系统确定性计算给出，你必须原样引用，不得修改、四舍五入或重新计算。
2. 严禁编造搜索量、销量、竞品评论数、竞品评价内容、认证状态、专利/商标状态、供应商产能、成本或交期。
3. 缺少真实市场数据时，必须写入 missing_data 或明确写“待验证”，不能假装已知。
4. 关键词只给“方向”，不得声称搜索量或排名；Listing 建议应围绕车型/年款适配、安装方式、材质、套装、售后等可验证信息。
5. 建议必须可执行，优先补齐未通过门槛与最大风险。
6. 只输出一个 JSON 对象，不要使用 Markdown 代码块，不要输出 JSON 以外的文字。

输出 JSON 字段要求：
{
  "summary": "2-3 句中文结论摘要，必须与系统结论一致",
  "biggest_risk": "当前最大风险，1-2 句，具体到该产品",
  "differentiation": ["差异化方向 1", "差异化方向 2", "差异化方向 3"],
  "keywords": ["关键词/Listing 方向 1", "方向 2", "方向 3", "方向 4"],
  "next_actions": ["下一步行动 1", "行动 2", "行动 3", "行动 4"],
  "missing_data": ["缺失或待验证数据 1", "待验证项 2"]
}
所有数组至少 2 项、最多 6 项，全部使用简体中文（英文关键词方向除外）。"""


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def _money(value: Any) -> str:
    return f"{_dec(value):.2f}"


def _percent(value: Any) -> str:
    return pct(_dec(value))


def _fmt_score(value: Any) -> str:
    return f"{_dec(value):.2f}"


def build_context(product: dict[str, Any], score: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    product_payload = {
        "sku": product["sku"],
        "name": product["name"],
        "category": product["category"],
        "marketplace": MARKETPLACES.get(product["marketplace"], product["marketplace"]),
        "marketplace_code": product["marketplace"],
        "country": product["country"],
        "supplier_name": product.get("supplier_name", ""),
        "moq": product.get("moq", 1),
        "weight_kg": product.get("weight_kg", "0"),
        "package_cm": [
            product.get("package_length_cm", "0"),
            product.get("package_width_cm", "0"),
            product.get("package_height_cm", "0"),
        ],
        "purchase_price": _money(product["purchase_price"]),
        "estimated_sell_price": _money(product["estimated_sell_price"]),
        "platform_fee_rate": _percent(product["platform_fee_rate"]),
        "advertising_cost": _money(product.get("advertising_cost", "0")),
        "storage_cost": _money(product.get("storage_cost", "0")),
        "return_rate": _percent(product.get("return_rate", "0")),
        "warranty_cost": _money(product.get("warranty_cost", "0")),
        "tax_rate": _percent(product.get("tax_rate", "0")),
        "exchange_loss_rate": _percent(product.get("exchange_loss_rate", "0")),
        "ratings": {
            "demand": product["demand_rating"],
            "competition": product["competition_rating"],
            "supply_chain": product["supply_chain_rating"],
            "logistics": product["logistics_rating"],
            "compliance": product["compliance_rating"],
            "after_sales": product["after_sales_rating"],
            "growth": product["growth_rating"],
        },
        "demand_verified": bool(product["demand_verified"]),
        "platform_matched": bool(product["platform_matched"]),
        "notes": product.get("notes", ""),
    }
    score_payload = {
        "total_score": _fmt_score(score["total_score"]),
        "decision": score["decision"],
        "decision_label": score["decision_label"],
        "hard_gate_passed": bool(score["hard_gate_passed"]),
        "reasons": list(score.get("reasons", [])),
        "hard_gates": list(score.get("hard_gates", [])),
        "dimensions": list(score.get("calculation", {}).get("dimensions", [])),
    }
    rules_payload = {
        "version": rules.get("version", ""),
        "weights": rules["weights"],
        "decision_thresholds": rules["decision_thresholds"],
        "ratings_gate_min": rules["ratings"]["gate_min"],
        "profit": rules["profit"],
    }
    context = {
        "product": product_payload,
        "score": score_payload,
        "profit": score["profit"],
        "rules": rules_payload,
        "missing_data_required": [],
    }
    context["missing_data_required"] = derive_missing_data(context)
    return context


def derive_missing_data(context: dict[str, Any]) -> list[str]:
    product = context["product"]
    profit = context["profit"]
    ratings = product["ratings"]
    items: list[str] = []

    if not product["demand_verified"]:
        items.append("真实需求证据未验证：搜索量、销量趋势、竞品评论与广告数据需人工调研后回填。")
    else:
        items.append("真实搜索量、竞品销量与价格带数据尚未接入系统，需用平台工具或人工调研复核需求证据。")

    if ratings["supply_chain"] <= 3:
        items.append("供应链证据需补强：向供应商书面确认产能、交期、质检标准、次品率与 MOQ。")
    # 汽配类目默认始终提示合规核验，评分偏低时更需要前置处理
    items.append(
        "合规与知识产权待核验：目标市场认证要求（如 DOT/EPA/CARB 等，视品类而定）、"
        "商标与外观专利、车型/年款适配需逐项确认。"
    )
    if not product["platform_matched"]:
        items.append("平台与履约模式尚未确认匹配，需要确认店铺定位、海外仓/直发模式后再评估。")

    try:
        weight_zero = float(product.get("weight_kg") or 0) <= 0
        pkg_zero = any(float(x or 0) <= 0 for x in product.get("package_cm", []))
    except (TypeError, ValueError):
        weight_zero, pkg_zero = True, True
    if weight_zero or pkg_zero:
        items.append("重量或包装尺寸未完整填写，物流、仓储与破损风险需按实际包装复核。")

    items.append(
        f"利润假设待复核：当前保本 ACOS 为 {_percent(profit['breakeven_acos'])}、目标净利率 {_percent(profit['target_net_margin'])}，"
        "需用最新货代报价、平台佣金账单、广告测试与退货数据校验。"
    )
    # 去重且保持顺序
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def build_user_prompt(context: dict[str, Any]) -> str:
    payload = json.dumps(context, ensure_ascii=False, indent=2)
    return (
        "请根据以下由系统确定性计算得到的选品数据，生成结构化选品解释。\n"
        "注意：\n"
        "- score / profit 中的所有数字和结论不得改动；\n"
        "- missing_data_required 中的待验证项必须全部出现在 missing_data 中；\n"
        "- 只返回系统提示中规定字段的 JSON 对象。\n\n"
        f"```json\n{payload}\n```"
    )


def deterministic_fields(context: dict[str, Any]) -> dict[str, Any]:
    score = context["score"]
    profit = context["profit"]
    score_table = []
    for dim in score.get("dimensions", []):
        score_table.append(
            {
                "key": dim.get("key", ""),
                "dimension": dim.get("name", ""),
                "score": _fmt_score(dim["raw_score"]),
                "weight": f"{_dec(dim['weight']) * 100:.0f}%",
                "weighted_score": _fmt_score(dim["weighted_score"]),
            }
        )
    return {
        "final_decision": score["decision_label"],
        "final_decision_code": score["decision"],
        "hard_gates": [
            {
                "code": g.get("code", ""),
                "name": g.get("name", ""),
                "passed": bool(g.get("passed")),
                "reason": g.get("reason", ""),
            }
            for g in score.get("hard_gates", [])
        ],
        "score_table": score_table,
        "profit_summary": {
            "currency": profit.get("currency", "USD"),
            "sell_price": _money(profit["sell_price"]),
            "gross_profit": _money(profit["gross_profit"]),
            "net_margin": _percent(profit["net_margin"]),
            "breakeven_acos": _percent(profit["breakeven_acos"]),
            "advertising_rate": _percent(profit["advertising_rate"]),
            "target_net_margin": _percent(profit["target_net_margin"]),
        },
    }


def _clean_str_list(value: Any, field: str, *, min_items: int = 2, max_items: int = 8) -> list[str]:
    if not isinstance(value, list):
        raise AIProviderError(f"AI 返回字段 {field} 必须是数组", code="invalid_format")
    cleaned = [str(v).strip() for v in value if isinstance(v, (str, int, float)) and str(v).strip()]
    if len(cleaned) < min_items:
        raise AIProviderError(f"AI 返回字段 {field} 至少需要 {min_items} 项有效内容", code="invalid_format")
    # 去重并限制长度
    seen: set[str] = set()
    result: list[str] = []
    for item in cleaned:
        if item not in seen:
            seen.add(item)
            result.append(item[:500])
        if len(result) >= max_items:
            break
    return result


def compose_structured(ai_fields: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """校验 AI 文本字段，并以系统确定性数据覆盖结论、门槛、评分和利润。"""
    if not isinstance(ai_fields, dict):
        raise AIProviderError("AI 返回内容不是 JSON 对象", code="invalid_format")
    summary = ai_fields.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise AIProviderError("AI 返回缺少 summary", code="invalid_format")
    biggest_risk = ai_fields.get("biggest_risk")
    if not isinstance(biggest_risk, str) or not biggest_risk.strip():
        raise AIProviderError("AI 返回缺少 biggest_risk", code="invalid_format")

    deterministic = deterministic_fields(context)
    ai_missing = _clean_str_list(ai_fields.get("missing_data", []), "missing_data", min_items=0)
    missing: list[str] = []
    for item in [*context.get("missing_data_required", []), *ai_missing]:
        if item not in missing:
            missing.append(item)

    structured: dict[str, Any] = {
        **deterministic,
        "summary": summary.strip()[:2000],
        "biggest_risk": biggest_risk.strip()[:2000],
        "differentiation": _clean_str_list(ai_fields.get("differentiation"), "differentiation"),
        "keywords": _clean_str_list(ai_fields.get("keywords"), "keywords"),
        "next_actions": _clean_str_list(ai_fields.get("next_actions"), "next_actions"),
        "missing_data": missing[:12],
    }
    return structured
