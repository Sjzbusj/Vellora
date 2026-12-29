"""AI 报告服务测试：Mock 报告、确定性字段覆盖、失败留痕与重试、Provider 健康状态。"""
from __future__ import annotations

import json

import pytest

from backend.app.ai.base import AIProvider, AIProviderError, AIResult
from backend.app.ai.parsing import extract_json_object
from backend.app.ai.prompting import PROMPT_VERSION, build_context, compose_structured
from backend.app.errors import NotFoundError, ProviderError, ValidationError
from backend.app.schemas.product import ProductCreate
from backend.tests.helpers import product_payload


class FakeProvider(AIProvider):
    """测试用 Provider：记录收到的上下文，返回构造好的结果或抛出错误。"""

    name = "fake"
    label = "Fake Provider"
    model_name = "fake-model-1"

    def __init__(self, result: AIResult | None = None, error: AIProviderError | None = None):
        self.result = result
        self.error = error
        self.calls: list[dict] = []

    def analyze_product(self, context: dict) -> AIResult:
        self.calls.append(context)
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result

    def health(self) -> tuple[bool, str]:
        return True, "测试用 Provider"


def ai_fields(**overrides) -> dict:
    base = {
        "summary": "这是一段由测试 Provider 生成的结论摘要。",
        "biggest_risk": "最大风险是真实市场需求与广告数据尚未验证。",
        "differentiation": ["加厚安装支架与防锈涂层", "提供车型年份对照表与安装视频"],
        "keywords": ["pickup side step", "truck running board", "fit 2019-2024"],
        "next_actions": ["用 30 天广告测试验证点击与转化", "向工厂索取盐雾测试报告"],
        "missing_data": ["真实月搜索量与销量趋势"],
    }
    base.update(overrides)
    return base


@pytest.fixture
def product(container) -> dict:
    return container.product_service.create(ProductCreate(**product_payload()))


# ---------- MockProvider 端到端 ----------

def test_mock_provider_generates_complete_report(container, product):
    report = container.ai_service.generate(product["id"])

    assert report["status"] == "success"
    assert report["provider"] == "mock"
    assert report["model_name"]
    assert report["prompt_version"] == PROMPT_VERSION
    assert report["score_id"] == product["latest_score"]["id"]

    markdown = report["report_markdown"]
    for idx in range(1, 10):
        assert f"## {idx}. " in markdown, f"缺少第 {idx} 章"
    for heading in ("最终结论", "硬性门槛", "八维评分", "利润测算", "最大风险", "差异化方向", "关键词", "下一步行动", "缺失数据"):
        assert heading in markdown
    assert product["sku"] in markdown
    assert "重点开发" in markdown
    assert "80.22" in markdown
    # 缺失数据章节必须提醒待验证
    assert "待验证" in markdown

    structured = report["structured_result"]
    assert structured["final_decision_code"] == "key_development"
    assert structured["final_decision"] == "重点开发"
    assert len(structured["hard_gates"]) == 8
    assert len(structured["score_table"]) == 8
    assert structured["score_table"][0]["weight"] == "20%"
    assert structured["profit_summary"]["sell_price"] == "100.00"
    assert structured["profit_summary"]["gross_profit"] == "20.30"
    assert structured["profit_summary"]["net_margin"] == "20.30%"
    assert structured["profit_summary"]["breakeven_acos"] == "3.30%"
    assert structured["missing_data"]
    assert structured["differentiation"] and structured["keywords"] and structured["next_actions"]


def test_report_is_persisted_and_listed(container, product):
    created = container.ai_service.generate(product["id"])
    listed = container.ai_service.list_reports(product["id"])
    assert [r["id"] for r in listed] == [created["id"]]
    assert listed[0]["status"] == "success"

    fetched = container.ai_service.get_report(created["id"])
    assert fetched["report_markdown"] == created["report_markdown"]

    with pytest.raises(NotFoundError):
        container.ai_service.get_report(999999)
    with pytest.raises(NotFoundError):
        container.ai_service.generate(999999)


def test_providers_health_lists_three_engines(container):
    providers = {p["name"]: p for p in container.ai_service.list_providers()}
    assert set(providers) == {"mock", "openai_compatible", "opencode"}
    assert providers["mock"]["available"] is True
    assert providers["mock"]["is_default"] is True
    # 未配置密钥 / 未安装 CLI 时标记为不可用，且不能泄露密钥
    assert providers["openai_compatible"]["available"] is False
    assert "AI_API_KEY" in providers["openai_compatible"]["message"]   # 只提示变量名，不包含密钥值
    assert providers["opencode"]["available"] is False


def test_provider_health_never_leaks_api_key(settings):
    import dataclasses

    from backend.app.ai.openai_provider import OpenAICompatibleProvider

    configured = dataclasses.replace(
        settings,
        ai_base_url="https://llm.example.com/v1",
        ai_model="gpt-test",
        ai_api_key="sk-super-secret-value",
    )
    provider = OpenAICompatibleProvider(configured)
    available, message = provider.health()
    assert available is True
    assert "sk-super-secret-value" not in message
    assert "gpt-test" in message
    assert "https://llm.example.com/v1/chat/completions" in message


def test_unsupported_provider_is_rejected(container, product):
    with pytest.raises(ValidationError) as exc:
        container.ai_service.generate(product["id"], "no_such_provider")
    assert "不支持的 AI Provider" in exc.value.message


# ---------- 确定性字段覆盖 ----------

def test_ai_output_cannot_override_deterministic_result(container, product):
    tampered = ai_fields(
        final_decision="淘汰",
        final_decision_code="reject",
        hard_gates=[{"code": "stable_demand", "name": "伪造门槛", "passed": False, "reason": "伪造"}],
        score_table=[{"key": "demand", "score": "0.00"}],
        profit_summary={"sell_price": "1.00", "gross_profit": "999.99", "net_margin": "999%"},
        missing_data=[],  # AI 漏掉待验证项
    )
    provider = FakeProvider(AIResult(structured=tampered, raw_response='{"ok": true}', model="fake-model-2"))
    container.ai_service.providers["fake"] = provider

    report = container.ai_service.generate(product["id"], "fake")

    structured = report["structured_result"]
    # 结论、门槛、评分表、利润摘要全部来自系统确定性计算
    assert structured["final_decision"] == "重点开发"
    assert structured["final_decision_code"] == "key_development"
    assert len(structured["hard_gates"]) == 8
    assert all(g["passed"] is True for g in structured["hard_gates"])
    assert len(structured["score_table"]) == 8
    assert structured["score_table"][2]["score"] == "81.20"
    assert structured["profit_summary"]["gross_profit"] == "20.30"
    assert structured["profit_summary"]["net_margin"] == "20.30%"
    # AI 文本字段被保留
    assert structured["summary"] == tampered["summary"]
    assert structured["biggest_risk"] == tampered["biggest_risk"]
    # 系统要求的待验证项必须出现，即使 AI 没写
    assert structured["missing_data"]
    assert len(structured["missing_data"]) >= len(tampered["missing_data"])
    # 保存的模型标识来自 Provider 返回
    assert report["model_name"] == "fake-model-2"
    assert report["raw_response"] == '{"ok": true}'
    assert len(provider.calls) == 1

    markdown = report["report_markdown"]
    conclusion_section = markdown.split("## 1. 最终结论")[1].split("## 2.")[0]
    assert "**重点开发**（综合得分 80.22）" in conclusion_section   # 最终结论不得被 AI 篡改
    assert "999.99" not in markdown
    assert "| 利润" in markdown and "81.20" in markdown
    assert "16.30" not in markdown.split("## 4. 利润测算")[1].split("## 5.")[0]  # 利润章节不得出现篡改数字


def test_context_contains_all_required_inputs(container, product):
    provider = FakeProvider(AIResult(structured=ai_fields()))
    container.ai_service.providers["fake"] = provider
    container.ai_service.generate(product["id"], "fake")

    context = provider.calls[0]
    assert context["product"]["sku"] == product["sku"]
    assert context["score"]["total_score"] is not None
    assert len(context["score"]["hard_gates"]) == 8
    assert len(context["score"]["dimensions"]) == 8
    assert context["profit"]["sell_price"] is not None
    assert context["rules"]["weights"]
    required = context["missing_data_required"]
    assert len(required) >= 3
    assert any("真实需求" in item or "搜索量" in item for item in required)
    assert any("合规" in item and "商标" in item for item in required)
    assert any("利润假设" in item for item in required)
    assert context["product"]["demand_verified"] is True


# ---------- 失败留痕与重试 ----------

def test_provider_failure_is_recorded_and_can_be_retried(container, product):
    failing = FakeProvider(
        error=AIProviderError("模拟上游超时", raw_response="partial raw", code="timeout")
    )
    container.ai_service.providers["fake"] = failing

    with pytest.raises(ProviderError) as exc:
        container.ai_service.generate(product["id"], "fake")

    assert "模拟上游超时" in exc.value.message
    report_id = exc.value.details["report_id"]
    assert exc.value.details["provider"] == "fake"

    failed = container.ai_service.get_report(report_id)
    assert failed["status"] == "failed"
    assert failed["report_markdown"] == ""
    assert "模拟上游超时" in failed["error_message"]
    assert failed["raw_response"] == "partial raw"
    assert failed["structured_result"] == {}

    # 失败报告不影响产品与评分，产品仍在
    detail = container.product_service.get_detail(product["id"])
    assert detail["latest_score"] is not None

    # 换回可用引擎重试成功，历史中同时保留失败与成功记录
    retried = container.ai_service.generate(product["id"], "mock")
    assert retried["status"] == "success"
    reports = container.ai_service.list_reports(product["id"])
    statuses = {r["id"]: r["status"] for r in reports}
    assert statuses[report_id] == "failed"
    assert statuses[retried["id"]] == "success"


def test_invalid_ai_payload_is_recorded_as_failed(container, product):
    container.ai_service.providers["fake"] = FakeProvider(
        result=AIResult(structured={"summary": "缺少其他字段"}, raw_response="{}")
    )
    with pytest.raises(ProviderError) as exc:
        container.ai_service.generate(product["id"], "fake")
    failed = container.ai_service.get_report(exc.value.details["report_id"])
    assert failed["status"] == "failed"
    assert "biggest_risk" in failed["error_message"]
    assert failed["report_markdown"] == ""


# ---------- 解析与合成单元测试 ----------

def test_extract_json_object_handles_common_wrappers():
    assert extract_json_object('{"a": 1}') == {"a": 1}
    assert extract_json_object('```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
    assert extract_json_object('说明文字\n```\n{"b": "中文"}\n```\n结束') == {"b": "中文"}
    assert extract_json_object('模型日志: 开始生成 {"c": {"d": true}} 后续噪声') == {"c": {"d": True}}
    with pytest.raises(ValueError):
        extract_json_object("")
    with pytest.raises(ValueError):
        extract_json_object("完全没有 JSON 的文本")
    with pytest.raises(ValueError):
        extract_json_object("[1, 2, 3]")   # 顶层必须是对象


def test_compose_structured_validates_ai_text_fields(container, product):
    rules = container.rules.load()
    context = build_context(product, product["latest_score"], rules)

    with pytest.raises(AIProviderError) as exc:
        compose_structured(ai_fields(summary="   "), context)
    assert "summary" in exc.value.message

    with pytest.raises(AIProviderError) as exc:
        compose_structured(ai_fields(biggest_risk=None), context)
    assert "biggest_risk" in exc.value.message

    with pytest.raises(AIProviderError) as exc:
        compose_structured(ai_fields(differentiation=["只有一条"]), context)
    assert "differentiation" in exc.value.message

    with pytest.raises(AIProviderError) as exc:
        compose_structured(ai_fields(keywords="不是数组"), context)
    assert "keywords" in exc.value.message

    # 正常输入：去重、截断、合并且待验证项
    long_list = [f"关键词 {i}" for i in range(20)]
    structured = compose_structured(ai_fields(keywords=long_list, missing_data=["真实退货率", "真实退货率"]), context)
    assert len(structured["keywords"]) <= 8
    assert structured["missing_data"].count("真实退货率") == 1
    json.dumps(structured, ensure_ascii=False)  # 必须可 JSON 序列化
