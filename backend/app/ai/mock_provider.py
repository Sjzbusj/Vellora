"""Mock Provider：完全离线、确定性，仅基于结构化数据生成解释文本。"""
from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from ..utils import pct
from .base import AIProvider, AIProviderError, AIResult


def _d(value: Any) -> Decimal:
    return Decimal(str(value))


class MockProvider(AIProvider):
    name = "mock"
    label = "Mock 离线报告"
    model_name = "mock-selection-v1"

    def health(self) -> tuple[bool, str]:
        return True, "内置离线报告生成器：基于规则引擎结果生成，不联网、不需要 API Key。"

    def analyze_product(self, context: dict[str, Any]) -> AIResult:
        product = context["product"]
        score = context["score"]
        profit = context["profit"]
        dims = score.get("dimensions", [])
        if not dims:
            raise AIProviderError("缺少评分维度数据，无法生成报告", code="invalid_context")

        total = f"{_d(score['total_score']):.2f}"
        label = score["decision_label"]
        decision = score["decision"]
        currency = profit.get("currency", "USD")
        gross = f"{_d(profit['gross_profit']):.2f}"
        margin_pct = pct(profit["net_margin"])
        acos_pct = pct(profit["breakeven_acos"])
        target_pct = pct(profit["target_net_margin"])
        failed = [g for g in score.get("hard_gates", []) if not g.get("passed")]

        summary = self._summary(product, score, profit, failed, total, label, decision, gross, margin_pct, acos_pct)
        biggest_risk = self._biggest_risk(product, score, profit, failed, margin_pct, target_pct, currency)
        differentiation = self._differentiation(product, dims, score)
        keywords = self._keywords(product)
        next_actions = self._next_actions(product, score, profit, failed, decision, margin_pct, acos_pct, currency)

        fields = {
            "summary": summary,
            "biggest_risk": biggest_risk,
            "differentiation": differentiation,
            "keywords": keywords,
            "next_actions": next_actions,
            "missing_data": list(context.get("missing_data_required", [])),
        }
        return AIResult(
            structured=fields,
            raw_response=json.dumps(fields, ensure_ascii=False, indent=2),
            model=self.model_name,
        )

    @staticmethod
    def _summary(product, score, profit, failed, total, label, decision, gross, margin_pct, acos_pct) -> str:
        if failed:
            first = failed[0]
            return (
                f"综合得分 {total}，决策为「{label}」。硬性门槛未全部通过，当前主要卡点是「{first['name']}」：{first['reason']}。"
                f"按一票否决规则，在补齐全部门槛证据前不建议打样、备货或投放广告；当前单件毛利 {gross} {profit.get('currency', 'USD')}、"
                f"净利率 {margin_pct}，仅作为后续整改后的复算基线。"
            )
        if decision == "key_development":
            return (
                f"综合得分 {total}，八项硬性门槛全部通过，达到重点开发阈值。单件毛利 {gross} {profit.get('currency', 'USD')}、"
                f"净利率 {margin_pct}、保本 ACOS {acos_pct}，具备进入小批量测款并准备放大的基础；但仍需用真实广告与退货数据验证需求假设。"
            )
        if decision == "small_batch_test":
            return (
                f"综合得分 {total}，八项硬性门槛全部通过，处于小批量测试区间。单件毛利 {gross} {profit.get('currency', 'USD')}、"
                f"净利率 {margin_pct}、保本 ACOS {acos_pct}；建议用最小起订量测款，先验证点击率、转化率、实际 ACOS 与退货率，再决定是否放量。"
            )
        if decision == "watch":
            return (
                f"综合得分 {total}，硬性门槛全部通过但处于观察区间。单件毛利 {gross} {profit.get('currency', 'USD')}、净利率 {margin_pct}；"
                "当前证据不足以支撑备货，建议先补齐市场数据并优化成本或差异化，再重新评分。"
            )
        return (
            f"综合得分 {total}，虽通过硬性门槛，但低于观察阈值。单件毛利 {gross} {profit.get('currency', 'USD')}、净利率 {margin_pct}；"
            "当前不建议投入，除非成本、售价或竞争切入点出现明显改善。"
        )

    @staticmethod
    def _biggest_risk(product, score, profit, failed, margin_pct, target_pct, currency) -> str:
        if failed:
            first = failed[0]
            extra = f" 其余未通过项：{'、'.join(g['name'] for g in failed[1:])}。" if len(failed) > 1 else ""
            return f"最大风险是「{first['name']}」未通过：{first['reason']}。硬性门槛未解决前推进，失败概率高。{extra}"
        ratings = product["ratings"]
        if ratings["compliance"] <= 3:
            return (
                f"合规与车型适配风险：合规安全评分仅 {ratings['compliance']}/5。认证要求、商标或外观专利、车型/年款适配任一出现偏差，"
                "都可能导致下架、侵权投诉或批量退货，必须在上架前逐项核验。"
            )
        if _d(profit["net_margin"]) < _d(profit["target_net_margin"]):
            return (
                f"利润缓冲不足：净利率 {margin_pct} 低于目标净利率 {target_pct}，广告竞价上涨、物流附加费或退货率上升都会迅速侵蚀利润。"
            )
        if _d(product.get("return_rate", "0")) >= Decimal("0.06"):
            return (
                f"售后与退货风险：退货率假设为 {pct(product['return_rate'])}，退货摊销 {profit['return_amortization']} {currency}；"
                "安装说明不清、配件边界不一致或运输破损都会放大退货与差评。"
            )
        if ratings["competition"] <= 3:
            return (
                f"竞争风险：竞争机会评分 {ratings['competition']}/5，若缺少车型适配、组合装或服务差异，容易陷入同质化价格战。"
            )
        return (
            "需求验证风险：当前结论基于人工评分与录入成本，尚未接入真实搜索量、竞品销量和广告测试数据，"
            "实际需求强度与转化率可能低于预期。"
        )

    @staticmethod
    def _differentiation(product, dims, score) -> list[str]:
        category = product["category"]
        supplier = product.get("supplier_name") or "供应商"
        items = [
            f"用「{category}」的车型/年款适配表、安装难度说明和配件清单降低选错与退货，把“适配准确”做成可验证的专业卖点。",
            f"围绕 {supplier} 的材质、工艺、质保与包装标准提炼卖点，并在 listing 中用实拍、尺寸图和测试说明支撑，避免只拼价格。",
            "针对运输破损、安装错配和售后高频问题，配套图文/视频安装指引与加固包装，并把售后响应时效写进服务承诺。",
        ]
        ratings = product["ratings"]
        if ratings["competition"] <= 3:
            items.append("避开头部 listing 的正面价格战，优先切长尾车型、组合套装或本地仓时效。")
        weakest = min(dims, key=lambda d: _d(d["raw_score"]))
        if weakest["key"] not in {"profit"} and _d(weakest["raw_score"]) <= Decimal("60"):
            items.append(
                f"优先补齐「{weakest['name']}」短板（当前 {weakest['raw_score']} 分）：{weakest['explanation']}，把改进结果转化为 listing 证据。"
            )
        return items[:5]

    @staticmethod
    def _keywords(product) -> list[str]:
        name = product["name"]
        category = product["category"]
        return [
            f"核心产品词：围绕「{name}」保持 SKU 名称、标题与主图表达一致。",
            f"适配词方向：「{category}」+ 车型/年款/位置（如 make + model + year + 部位），仅使用与实物适配表一致的表达。",
            f"属性词方向：「{category}」+ 材质/安装方式/套装数量/左右侧，按实际参数填写，不写无依据的“最好”“第一”。",
            "场景/问题词方向：replacement / upgrade kit / direct fit / heavy duty 等英文场景表达，使用前需用平台搜索词工具验证真实搜索量与相关性。",
            "Listing 标题结构方向：核心品类词 + 适配车型/年款 + 关键材质或位置 + 数量/套装，前 80 个字符讲清“适配什么、解决什么问题”。",
        ]

    @staticmethod
    def _next_actions(product, score, profit, failed, decision, margin_pct, acos_pct, currency) -> list[str]:
        actions: list[str] = []
        if failed:
            for gate in failed[:4]:
                actions.append(f"先补齐「{gate['name']}」：{gate['reason']}；未通过前不进入打样、备货或广告投放。")
            if len(failed) > 4:
                actions.append(f"继续处理其余 {len(failed) - 4} 项未通过门槛，全部通过后在系统内重新评分并生成报告。")
        else:
            if decision == "key_development":
                actions.append(
                    f"按 MOQ {product.get('moq', 1)} 制定小批量测款计划，设定止损线并约定放量前的转化率、ACOS 与退货率复核节点。"
                )
            elif decision == "small_batch_test":
                actions.append(
                    f"以最小起订量做小批量测试；若实际 ACOS 持续高于当前保本 ACOS {acos_pct} 或退货率明显高于假设，应暂停追加备货。"
                )
            elif decision == "watch":
                actions.append("暂不下大货；先用 2–4 周收集平台搜索词、竞品价格与评论增长数据，补齐观察期证据。")
            else:
                actions.append("暂不投入；优先重谈采购/物流成本或调整售价与差异化定位，改善后重新测算再评分。")

        actions.append(
            f"复核利润假设：用最新采购、头程/尾程、平台佣金、仓储、退货与广告数据更新测算；当前净利率 {margin_pct}，保本 ACOS {acos_pct}。"
        )
        if not product.get("demand_verified"):
            actions.append("补充真实需求证据（平台搜索量、竞品销量趋势、评论增长或小预算广告测试）并在产品档案中标记“需求已验证”。")
        if product["ratings"]["compliance"] <= 3:
            actions.append("上线前完成合规与知识产权检索：确认目标市场认证、商标、外观专利与车型/年款适配声明。")
        try:
            missing_dims = float(product.get("weight_kg") or 0) <= 0 or any(
                float(x or 0) <= 0 for x in product.get("package_cm", [])
            )
        except (TypeError, ValueError):
            missing_dims = True
        if missing_dims:
            actions.append("按实际包装称重并测量长宽高，更新物流与仓储成本后重新测算利润。")
        actions.append("用平台关键词工具验证 Listing 关键词方向，并把验证后的真实搜索量、竞品与广告数据回填系统后重新生成报告。")
        return actions[:6]
