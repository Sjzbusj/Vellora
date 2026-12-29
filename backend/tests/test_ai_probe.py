"""AI 连通性探测测试：模型列表、连接测试接口、OpenRouter 头与错误提示、失效工作目录回落。"""
from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.ai import probe as probe_module
from backend.app.ai.base import AIProviderError
from backend.app.ai.openai_provider import OpenAICompatibleProvider
from backend.app.ai.probe import fetch_remote_models, probe_opencode
from backend.app.ai.prompting import build_context
from backend.app.errors import ProviderError
from backend.app.main import create_app
from backend.app.schemas.ai import AISettingsUpdate
from backend.app.services.ai_settings_service import AISettingsService
from backend.tests.conftest import make_settings

API_KEY = "sk-or-v1-test-secret-1234567890"
AI_CONTENT = json.dumps(
    {
        "summary": "该产品通过全部硬性门槛，综合得分 80.22，结论为重点开发。",
        "biggest_risk": "需求证据仍待人工验证，真实搜索量与竞品数据尚未接入系统。",
        "differentiation": ["围绕车型与年款做精准适配", "突出耐腐蚀与防滑材质", "提供安装配件套装"],
        "keywords": ["truck side step", "fits Ford F-150", "aluminum running board"],
        "next_actions": ["补齐真实需求证据", "向供应商确认产能与交期", "复核最新头程与尾程报价"],
        "missing_data": ["真实搜索量与销量趋势待验证", "合规与知识产权待核验"],
    },
    ensure_ascii=False,
)


class MockOpenAIServer:
    """本地模拟 OpenAI 兼容服务：/v1/models 与 /v1/chat/completions。"""

    def __init__(self) -> None:
        self.expected_key = API_KEY
        self.requests: list[dict] = []
        self.chat_status = 200
        self.chat_payload: dict | None = None
        self.models: list[dict] = [
            {"id": "openai/gpt-4o-mini", "name": "OpenAI: GPT-4o-mini", "context_length": 128000, "pricing": {"prompt": "0.00000015", "completion": "0.0000006"}},
            {"id": "deepseek/deepseek-chat", "name": "DeepSeek V3", "context_length": 163840, "pricing": {"prompt": "0.00000025", "completion": "0.000001"}},
            {"id": "free/test-model", "name": "Free Model", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "openai/gpt-4o-mini", "name": "duplicate should be ignored"},
        ]
        state = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _send(self, status: int, body: bytes, content_type: str = "application/json") -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def _authorized(self) -> bool:
                return self.headers.get("Authorization") == f"Bearer {state.expected_key}"

            def _record(self, body: bytes = b"") -> None:
                state.requests.append(
                    {
                        "path": self.path,
                        "method": self.command,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                        "body": body.decode("utf-8", errors="replace"),
                    }
                )

            def do_GET(self):  # noqa: N802
                self._record()
                if self.path == "/v1/models":
                    if not self._authorized():
                        self._send(401, json.dumps({"error": {"message": "No auth credentials found", "code": 401}}).encode())
                        return
                    self._send(200, json.dumps({"data": state.models}, ensure_ascii=False).encode("utf-8"))
                    return
                self._send(404, b'{"error":{"message":"not found"}}')

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                self._record(body)
                if self.path != "/v1/chat/completions":
                    self._send(404, b'{"error":{"message":"not found"}}')
                    return
                if not self._authorized():
                    self._send(401, json.dumps({"error": {"message": "User not found."}}).encode())
                    return
                if state.chat_status != 200:
                    self._send(state.chat_status, json.dumps({"error": {"message": "upstream error detail"}}).encode())
                    return
                if state.chat_payload is not None:
                    self._send(200, json.dumps(state.chat_payload, ensure_ascii=False).encode("utf-8"))
                    return
                payload = {
                    "id": "chatcmpl-test",
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": AI_CONTENT}, "finish_reason": "stop"}],
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

            def log_message(self, *args):
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def openai_server():
    server = MockOpenAIServer()
    yield server
    server.close()


def make_client(tmp_path: Path, **overrides) -> TestClient:
    settings = make_settings(tmp_path, **overrides)
    return TestClient(create_app(settings))


# ---------- 模型列表 ----------

def test_fetch_remote_models_normalizes_prices_and_dedupes(openai_server: MockOpenAIServer):
    models = fetch_remote_models(openai_server.base_url, API_KEY)
    ids = [m["id"] for m in models]
    assert ids == ["deepseek/deepseek-chat", "free/test-model", "openai/gpt-4o-mini"]   # 排序 + 去重
    by_id = {m["id"]: m for m in models}
    gpt = by_id["openai/gpt-4o-mini"]
    assert gpt["name"] == "OpenAI: GPT-4o-mini"
    assert gpt["context_length"] == 128000
    assert gpt["prompt_usd_per_m"] == "0.15"
    assert gpt["completion_usd_per_m"] == "0.6"
    assert by_id["free/test-model"]["prompt_usd_per_m"] == "0"
    # 请求带上 Bearer 与 OpenRouter 之外不附加 Referer
    req = openai_server.requests[-1]
    assert req["headers"]["authorization"] == f"Bearer {API_KEY}"
    assert "http-referer" not in req["headers"]


def test_fetch_remote_models_reports_invalid_key_without_leaking_it(openai_server: MockOpenAIServer):
    wrong = "sk-wrong-key-should-not-leak-123"
    with pytest.raises(ProviderError) as exc:
        fetch_remote_models(openai_server.base_url, wrong)
    message = exc.value.message
    assert "API Key 无效" in message and "401" in message
    assert wrong not in message


def test_fetch_remote_models_messages_for_404_and_unreachable():
    with pytest.raises(ProviderError) as exc:
        fetch_remote_models("http://127.0.0.1:1/v1", "sk-any-key-1234567890", timeout=3)
    assert "无法连接模型接口" in exc.value.message
    assert "sk-any-key-1234567890" not in exc.value.message

    # 地址不带 scheme → 校验错误
    from backend.app.errors import ValidationError

    with pytest.raises(ValidationError):
        fetch_remote_models("api.example.com/v1", "sk-key")


def test_openrouter_request_headers_include_referer_and_title():
    headers = probe_module._auth_headers("https://openrouter.ai/api/v1", API_KEY)
    assert headers["Authorization"] == f"Bearer {API_KEY}"
    assert headers["X-Title"] == "Vellora"
    assert "github.com/Sjzbusj/Vellora" in headers["HTTP-Referer"]
    assert API_KEY not in headers["HTTP-Referer"]


# ---------- OpenAI 兼容 Provider ----------

def _context() -> dict:
    """Provider 测试只需要一个能被 json 序列化的结构化上下文。"""
    return {
        "product": {"sku": "T-PROBE-001", "name": "皮卡货箱侧踏板"},
        "score": {"total_score": "80.22", "decision": "key_development", "decision_label": "重点开发"},
        "profit": {"breakeven_acos": "0.0310"},
        "rules": {"version": "1.0.0"},
        "missing_data_required": ["真实需求证据待验证"],
    }


def test_openai_provider_analyzes_and_sends_expected_request(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_model="openai/gpt-4o-mini", ai_api_key=API_KEY)
    provider = OpenAICompatibleProvider(settings)
    result = provider.analyze_product(_context())
    assert result.model == "openai/gpt-4o-mini"
    assert result.structured["summary"].startswith("该产品通过全部硬性门槛")
    assert len(result.structured["differentiation"]) == 3
    sent = openai_server.requests[-1]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["headers"]["authorization"] == f"Bearer {API_KEY}"
    body = json.loads(sent["body"])
    assert body["model"] == "openai/gpt-4o-mini"
    assert body["messages"][0]["role"] == "system"


def test_openai_provider_errors_are_actionable(openai_server: MockOpenAIServer, tmp_path: Path):
    bad_key = "sk-bad-key-zzzzzzzzzzzz"
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_model="openai/gpt-4o-mini", ai_api_key=bad_key)
    with pytest.raises(AIProviderError) as exc:
        OpenAICompatibleProvider(settings).analyze_product(_context())
    assert "API Key 无效" in exc.value.message and bad_key not in exc.value.message

    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_model="openai/gpt-4o-mini", ai_api_key=API_KEY)
    openai_server.chat_status = 429
    with pytest.raises(AIProviderError) as exc:
        OpenAICompatibleProvider(settings).analyze_product(_context())
    assert "请求过于频繁" in exc.value.message

    # 200 响应里带 error 对象（少数网关行为）
    openai_server.chat_status = 200
    openai_server.chat_payload = {"error": {"message": "model temporarily unavailable"}}
    with pytest.raises(AIProviderError) as exc:
        OpenAICompatibleProvider(settings).analyze_product(_context())
    assert "模型接口返回错误" in exc.value.message

    # 空内容 + finish_reason → 提示截断/换模型
    openai_server.chat_payload = {"choices": [{"index": 0, "message": {"role": "assistant", "content": ""}, "finish_reason": "length"}]}
    with pytest.raises(AIProviderError) as exc:
        OpenAICompatibleProvider(settings).analyze_product(_context())
    assert "模型返回内容为空" in exc.value.message and "截断" in exc.value.message


# ---------- OpenCode CLI 探测 ----------

def test_probe_opencode_uses_executable_and_reports_missing(tmp_path: Path):
    ok = probe_opencode(sys.executable, tmp_path)
    assert ok["ok"] is True
    assert "Python" in ok["version"] or "python" in ok["version"].lower()

    missing = probe_opencode(str(tmp_path / "no-such-opencode.exe"), tmp_path)
    assert missing["ok"] is False and "未找到" in missing["message"]

    bad_dir = probe_opencode(sys.executable, tmp_path / "missing-workdir")
    assert bad_dir["ok"] is False and "工作目录不存在" in bad_dir["message"]


# ---------- HTTP 接口 ----------

def test_ai_models_and_test_endpoints(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="mock")
    with TestClient(create_app(settings)) as client:
        # 保存 OpenRouter 风格配置（用本地模拟接口）
        saved = client.put("/api/ai/settings", json={
            "provider": "openai_compatible",
            "openai": {"base_url": openai_server.base_url, "model": "openai/gpt-4o-mini", "api_key": API_KEY, "clear_api_key": False, "timeout_seconds": 60},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": str(tmp_path), "timeout_seconds": 120},
        })
        assert saved.status_code == 200, saved.text
        assert API_KEY not in saved.text

        models = client.post("/api/ai/models", json={"base_url": openai_server.base_url, "api_key": ""}).json()
        assert models["count"] == 3 and models["models"][0]["id"] == "deepseek/deepseek-chat"

        ok = client.post("/api/ai/test", json={"provider": "openai_compatible"}).json()
        assert ok["ok"] is True and "当前模型「openai/gpt-4o-mini」在可用列表中" in ok["message"]
        assert ok["latency_ms"] >= 0 and ok["models_count"] == 3
        assert API_KEY not in json.dumps(ok, ensure_ascii=False)

        missing_model = client.post("/api/ai/test", json={"provider": "openai_compatible", "openai": {"model": "gpt-4o-mini"}}).json()
        assert missing_model["ok"] is False
        assert "不在列表中" in missing_model["message"] and "openai/gpt-4o-mini" in missing_model["message"]

        wrong = client.post("/api/ai/test", json={"provider": "openai_compatible", "openai": {"api_key": "sk-wrong-key-123456"}}).json()
        assert wrong["ok"] is False and "API Key 无效" in wrong["message"]
        assert "sk-wrong-key-123456" not in json.dumps(wrong, ensure_ascii=False)

        mock = client.post("/api/ai/test", json={"provider": "mock"}).json()
        assert mock["ok"] is True

        oc = client.post("/api/ai/test", json={"provider": "opencode", "opencode": {"command": sys.executable, "workdir": str(tmp_path)}}).json()
        assert oc["ok"] is True and "Python" in oc["detail"].get("version", "")

        # 生成一份报告走的是同一个模拟接口（不触发真实网络）
        from backend.tests.helpers import product_payload

        product = client.post("/api/products", json=product_payload(sku="T-PROBE-API")).json()
        report = client.post(f"/api/products/{product['id']}/reports", json={"provider": "openai_compatible"})
        assert report.status_code == 201, report.text
        body = report.json()
        assert body["status"] == "success" and body["model_name"] == "openai/gpt-4o-mini"
        assert "## 1. 最终结论" in body["report_markdown"] and API_KEY not in report.text


# ---------- 失效工作目录回落（打包版历史遗留配置） ----------

def _raw_settings(base_url: str | None = None, workdir: str = "") -> dict:
    return {
        "ai_provider": "openai_compatible",
        "ai_base_url": base_url or "https://openrouter.ai/api/v1",
        "ai_model": "openai/gpt-4o-mini",
        "ai_api_key": API_KEY,
        "ai_timeout_seconds": 90.0,
        "opencode_command": "opencode",
        "opencode_model": "",
        "opencode_agent": "",
        "opencode_workdir": workdir,
        "opencode_timeout_seconds": 120.0,
    }


def test_stale_saved_workdir_falls_back_to_existing_default(tmp_path: Path):
    base = make_settings(tmp_path)
    gone = tmp_path / "gone_MEI123456"
    base.ai_settings_path.write_text(json.dumps(_raw_settings(workdir=str(gone)), ensure_ascii=False), encoding="utf-8")

    service = AISettingsService(base)
    view = service.public_view()
    assert view["opencode"]["workdir"] == str(base.opencode_workdir)
    assert service.effective().opencode_workdir == base.opencode_workdir
    assert service.effective().ai_provider == "openai_compatible"

    # 表单用回落后依然有效的目录提交保存 → 成功（旧版会因目录不存在而 422，导致无法切换引擎/模型）
    update = AISettingsUpdate(
        provider="openai_compatible",
        openai={"base_url": "https://openrouter.ai/api/v1", "model": "openai/gpt-4o-mini", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
        opencode={"command": "opencode", "model": "", "agent": "", "workdir": view["opencode"]["workdir"], "timeout_seconds": 120},
    )
    saved = service.save(update)
    assert saved["provider"] == "openai_compatible"
    assert saved["openai"]["model"] == "openai/gpt-4o-mini"


def test_stale_workdir_falls_back_to_data_dir_when_default_missing(tmp_path: Path):
    base = make_settings(tmp_path, opencode_workdir=tmp_path / "missing-default-dir")
    base.ai_settings_path.write_text(json.dumps(_raw_settings(workdir=str(tmp_path / "gone")), ensure_ascii=False), encoding="utf-8")
    service = AISettingsService(base)
    assert service.effective().opencode_workdir == base.data_dir
    assert service.public_view()["opencode"]["workdir"] == str(base.data_dir)


def test_invalid_submitted_workdir_is_still_rejected(tmp_path: Path):
    """用户主动填写的无效路径仍然校验失败（回落只针对已保存的失效旧值）。"""
    from backend.app.errors import ValidationError

    service = AISettingsService(make_settings(tmp_path))
    with pytest.raises(ValidationError) as exc:
        service.save(
            AISettingsUpdate(
                provider="mock",
                openai={"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
                opencode={"command": "", "model": "", "agent": "", "workdir": str(tmp_path / "definitely-missing"), "timeout_seconds": 120},
            )
        )
    fields = {e["field"] for e in exc.value.details}
    assert "opencode.workdir" in fields


def test_ai_test_reports_region_blocked_model(openai_server: MockOpenAIServer, tmp_path: Path):
    """接口与 Key 有效、模型在列表里，但对话接口返回 403 地区限制 → 测试必须失败并说明原因。"""
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="openai_compatible",
                             ai_model="openai/gpt-4o-mini", ai_api_key=API_KEY)
    openai_server.chat_status = 403
    with TestClient(create_app(settings)) as client:
        res = client.post("/api/ai/test", json={"provider": "openai_compatible"}).json()
    assert res["ok"] is False
    assert "模型连通性测试失败" in res["message"]
    assert "没有访问权限" in res["message"] and "地区受限" in res["message"]
    assert res["detail"].get("chat_ok") is False
    assert API_KEY not in json.dumps(res, ensure_ascii=False)


def test_probe_chat_payload_is_minimal(openai_server: MockOpenAIServer):
    from backend.app.ai.probe import probe_chat

    result = probe_chat(openai_server.base_url, API_KEY, "openai/gpt-4o-mini")
    assert result["ok"] is True and result["latency_ms"] >= 0
    sent = openai_server.requests[-1]
    body = json.loads(sent["body"])
    assert body["model"] == "openai/gpt-4o-mini"
    assert body["max_tokens"] == 16
    assert sent["headers"]["authorization"] == f"Bearer {API_KEY}"


# ---------- 网络代理、重试与免费模型限流提示（1.0.2） ----------

def test_fetch_models_falls_back_to_direct_when_proxy_is_unreachable(openai_server: MockOpenAIServer):
    # 本机代理未启动时代理应快速回退直连，而不是整条链路不可用
    models = fetch_remote_models(openai_server.base_url, API_KEY, proxy="http://127.0.0.1:9", timeout=5)
    assert len(models) == 3
    assert [m["id"] for m in models] == ["deepseek/deepseek-chat", "free/test-model", "openai/gpt-4o-mini"]


def test_network_error_message_suggests_ai_proxy_setting():
    with pytest.raises(ProviderError) as exc:
        fetch_remote_models("http://127.0.0.1:1/v1", "sk-any-key-1234567890", timeout=3)
    msg = exc.value.message
    assert "无法连接模型接口" in msg
    assert "AI 设置" in msg and "网络代理" in msg


def test_free_model_429_message_suggests_paid_model(openai_server: MockOpenAIServer):
    from backend.app.ai.probe import probe_chat

    openai_server.chat_status = 429
    with pytest.raises(ProviderError) as exc:
        probe_chat(openai_server.base_url, API_KEY, "google/gemma-4-31b-it:free")
    msg = exc.value.message
    assert "请求过于频繁" in msg
    assert "免费模型" in msg and "deepseek/deepseek-chat" in msg

    with pytest.raises(ProviderError) as exc2:
        probe_chat(openai_server.base_url, API_KEY, "deepseek/deepseek-chat")
    assert "请求过于频繁" in exc2.value.message
    assert "免费模型" not in exc2.value.message


def test_ai_proxy_setting_is_normalized_validated_and_persisted(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="mock")
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/ai/settings").json()
        assert body["ai_proxy"] == ""
        assert isinstance(body["detected"].get("proxies"), list)

        bad = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "socks5://127.0.0.1:7890",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert bad.status_code == 422
        assert any(e["field"] == "ai_proxy" and "http" in e["message"] for e in bad.json()["errors"])

        no_port = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "http://127.0.0.1",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert no_port.status_code == 422
        assert any(e["field"] == "ai_proxy" and "端口" in e["message"] for e in no_port.json()["errors"])

        # 省略协议自动补 http://
        ok = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "127.0.0.1:7897",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert ok.status_code == 200 and ok.json()["ai_proxy"] == "http://127.0.0.1:7897"
        saved = json.loads(settings.ai_settings_path.read_text(encoding="utf-8"))
        assert saved["ai_proxy"] == "http://127.0.0.1:7897"

        # 清空代理
        cleared = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert cleared.status_code == 200 and cleared.json()["ai_proxy"] == ""


def test_ai_test_with_unreachable_proxy_falls_back_direct(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="openai_compatible",
                             ai_model="openai/gpt-4o-mini", ai_api_key=API_KEY)
    with TestClient(create_app(settings)) as client:
        res = client.post("/api/ai/test", json={"provider": "openai_compatible", "ai_proxy": "http://127.0.0.1:9"}).json()
    assert res["ok"] is True, res
    assert res["detail"].get("chat_ok") is True


# ---------- 网络代理、重试与免费模型限流提示（1.0.2） ----------

def test_fetch_models_falls_back_to_direct_when_proxy_is_unreachable(openai_server: MockOpenAIServer):
    # 本机代理未启动时代理应快速回退直连，而不是整条链路不可用
    models = fetch_remote_models(openai_server.base_url, API_KEY, proxy="http://127.0.0.1:9", timeout=5)
    assert len(models) == 3
    assert [m["id"] for m in models] == ["deepseek/deepseek-chat", "free/test-model", "openai/gpt-4o-mini"]


def test_network_error_message_suggests_ai_proxy_setting():
    with pytest.raises(ProviderError) as exc:
        fetch_remote_models("http://127.0.0.1:1/v1", "sk-any-key-1234567890", timeout=3)
    msg = exc.value.message
    assert "无法连接模型接口" in msg
    assert "AI 设置" in msg and "网络代理" in msg


def test_free_model_429_message_suggests_paid_model(openai_server: MockOpenAIServer):
    from backend.app.ai.probe import probe_chat

    openai_server.chat_status = 429
    with pytest.raises(ProviderError) as exc:
        probe_chat(openai_server.base_url, API_KEY, "google/gemma-4-31b-it:free")
    msg = exc.value.message
    assert "请求过于频繁" in msg
    assert "免费模型" in msg and "deepseek/deepseek-chat" in msg

    with pytest.raises(ProviderError) as exc2:
        probe_chat(openai_server.base_url, API_KEY, "deepseek/deepseek-chat")
    assert "请求过于频繁" in exc2.value.message
    assert "免费模型" not in exc2.value.message


def test_ai_proxy_setting_is_normalized_validated_and_persisted(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="mock")
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/ai/settings").json()
        assert body["ai_proxy"] == ""
        assert isinstance(body["detected"].get("proxies"), list)

        bad = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "socks5://127.0.0.1:7890",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert bad.status_code == 422
        assert any(e["field"] == "ai_proxy" and "http" in e["message"] for e in bad.json()["errors"])

        no_port = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "http://127.0.0.1",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert no_port.status_code == 422
        assert any(e["field"] == "ai_proxy" and "端口" in e["message"] for e in no_port.json()["errors"])

        # 省略协议自动补 http://
        ok = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "127.0.0.1:7897",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert ok.status_code == 200 and ok.json()["ai_proxy"] == "http://127.0.0.1:7897"
        saved = json.loads(settings.ai_settings_path.read_text(encoding="utf-8"))
        assert saved["ai_proxy"] == "http://127.0.0.1:7897"

        # 清空代理
        cleared = client.put("/api/ai/settings", json={
            "provider": "mock",
            "ai_proxy": "",
            "openai": {"base_url": "", "model": "", "api_key": "", "clear_api_key": False, "timeout_seconds": 90},
            "opencode": {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120},
        })
        assert cleared.status_code == 200 and cleared.json()["ai_proxy"] == ""


def test_ai_test_with_unreachable_proxy_falls_back_direct(openai_server: MockOpenAIServer, tmp_path: Path):
    settings = make_settings(tmp_path, ai_base_url=openai_server.base_url, ai_provider="openai_compatible",
                             ai_model="openai/gpt-4o-mini", ai_api_key=API_KEY)
    with TestClient(create_app(settings)) as client:
        res = client.post("/api/ai/test", json={"provider": "openai_compatible", "ai_proxy": "http://127.0.0.1:9"}).json()
    assert res["ok"] is True, res
    assert res["detail"].get("chat_ok") is True
