"""AI 本机设置测试：保存/掩码/留空保留/清除、环境变量回落、校验、生效与重置。"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from backend.app.schemas.ai import AISettingsUpdate
from backend.app.services import ai_settings_service as settings_module
from backend.app.services.ai_settings_service import MASK_PLAIN, AISettingsService, mask_secret
from backend.tests.conftest import ROOT, make_settings
from backend.tests.helpers import product_payload

API_KEY = "sk-test-secret-1234567890"


def openai_section(**overrides) -> dict:
    section = {"base_url": "https://api.example.com/v1", "model": "demo-model", "api_key": API_KEY, "clear_api_key": False, "timeout_seconds": 60}
    section.update(overrides)
    return section


def opencode_section(**overrides) -> dict:
    section = {"command": "", "model": "", "agent": "", "workdir": "", "timeout_seconds": 120}
    section.update(overrides)
    return section


def payload(provider: str = "openai_compatible", openai: dict | None = None, opencode: dict | None = None) -> dict:
    return {"provider": provider, "openai": openai or openai_section(), "opencode": opencode or opencode_section()}


def engine_map(response_json: dict) -> dict:
    return {e["name"]: e for e in response_json["engines"]}


# ---------- 纯函数 ----------

def test_mask_secret_never_reveals_full_key():
    assert mask_secret("") == ""
    assert mask_secret(None) == ""
    masked = mask_secret(API_KEY)
    assert masked == "sk-…7890"
    assert API_KEY not in masked
    assert mask_secret("sk-short") == MASK_PLAIN


def test_detect_opencode_command_prefers_found_executable(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(settings_module.shutil, "which", lambda name: None)
    monkeypatch.setattr(settings_module.os, "getenv", lambda key, default=None: None)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    assert settings_module.detect_opencode_command() == ""

    exe = tmp_path / "Programs" / "ai.opencode.desktop" / "opencode-cli.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    env = {"LOCALAPPDATA": str(tmp_path)}
    monkeypatch.setattr(settings_module.os, "getenv", lambda key, default=None: env.get(key, default))
    assert settings_module.detect_opencode_command() == str(exe)

    monkeypatch.setattr(settings_module.shutil, "which", lambda name: "/usr/local/bin/opencode" if name == "opencode" else None)
    assert settings_module.detect_opencode_command() == "/usr/local/bin/opencode"


# ---------- 默认状态 ----------

def test_default_settings_view_uses_env_and_hides_key(client, settings):
    resp = client.get("/api/ai/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "mock"
    assert body["provider_source"] == "env"
    assert body["settings_file_exists"] is False
    assert body["openai"] == {
        "base_url": "",
        "model": "",
        "api_key_set": False,
        "api_key_masked": "",
        "api_key_source": "",
        "timeout_seconds": settings.ai_timeout_seconds,
    }
    assert body["opencode"]["workdir"] == str(settings.opencode_workdir)
    assert isinstance(body["detected"].get("opencode_command"), str)
    engines = engine_map(body)
    assert engines["mock"]["available"] is True and engines["mock"]["is_default"] is True
    assert engines["openai_compatible"]["available"] is False
    assert engines["openai_compatible"]["is_default"] is False
    assert API_KEY not in resp.text


# ---------- 保存与生效 ----------

def test_save_openai_settings_writes_file_masks_key_and_activates_engine(client, settings):
    resp = client.put("/api/ai/settings", json=payload())
    assert resp.status_code == 200
    body = resp.json()

    assert API_KEY not in resp.text                      # 响应绝不回显完整密钥
    assert body["provider"] == "openai_compatible"
    assert body["provider_source"] == "settings"
    assert body["settings_file_exists"] is True
    assert body["openai"]["api_key_set"] is True
    assert body["openai"]["api_key_source"] == "settings"
    assert body["openai"]["api_key_masked"] == "sk-…7890"
    assert "…" in body["openai"]["api_key_masked"] and "secret-1234" not in body["openai"]["api_key_masked"]

    engines = engine_map(body)
    assert engines["openai_compatible"]["available"] is True
    assert engines["openai_compatible"]["is_default"] is True
    assert engines["mock"]["available"] is True and engines["mock"]["is_default"] is False
    # 健康说明可以包含地址与模型，但绝不能包含密钥
    assert "https://api.example.com/v1/chat/completions" in engines["openai_compatible"]["message"]
    assert "demo-model" in engines["openai_compatible"]["message"]
    assert API_KEY not in engines["openai_compatible"]["message"]

    # 落盘文件：存在且只在本机（0600）
    file_path: Path = settings.ai_settings_path
    assert file_path.exists()
    saved = json.loads(file_path.read_text(encoding="utf-8"))
    assert saved["ai_provider"] == "openai_compatible"
    assert saved["ai_base_url"] == "https://api.example.com/v1"
    assert saved["ai_model"] == "demo-model"
    assert saved["ai_api_key"] == API_KEY
    assert saved["ai_timeout_seconds"] == 60.0

    # /api/health、/api/ai/providers 与 README 描述一致地反映新默认引擎
    health = client.get("/api/health").json()
    assert health["default_provider"] == "openai_compatible"
    providers = {p["name"]: p for p in client.get("/api/ai/providers").json()}
    assert providers["openai_compatible"]["available"] is True
    assert providers["openai_compatible"]["is_default"] is True

    # 生成报告时若选择 mock 仍可用，且服务内部 settings 已刷新（不触发真实网络调用）
    container = client.app.state.container
    assert container.ai_service.settings.ai_api_key == API_KEY
    assert container.ai_service.settings.ai_provider == "openai_compatible"
    product = client.post("/api/products", json=product_payload()).json()
    report = client.post(f"/api/products/{product['id']}/reports", json={"provider": "mock"}).json()
    assert report["provider"] == "mock" and report["status"] == "success"


def test_blank_api_key_keeps_previous_key(client):
    assert client.put("/api/ai/settings", json=payload()).status_code == 200
    resp = client.put("/api/ai/settings", json=payload(openai=openai_section(api_key="", model="demo-model-2")))
    assert resp.status_code == 200
    body = resp.json()
    assert body["openai"]["api_key_set"] is True
    assert body["openai"]["api_key_masked"] == "sk-…7890"
    assert body["openai"]["model"] == "demo-model-2"
    assert API_KEY not in resp.text

    # 不传 api_key 字段同样保留原密钥
    section = openai_section(model="demo-model-3")
    del section["api_key"]
    resp = client.put("/api/ai/settings", json=payload(openai=section))
    assert resp.status_code == 200
    assert resp.json()["openai"]["api_key_set"] is True


def test_clear_api_key_removes_secret(client, settings):
    client.put("/api/ai/settings", json=payload())
    resp = client.put("/api/ai/settings", json=payload(openai=openai_section(api_key="", clear_api_key=True)))
    assert resp.status_code == 200
    body = resp.json()
    assert body["openai"]["api_key_set"] is False
    assert body["openai"]["api_key_masked"] == ""
    assert body["openai"]["api_key_source"] == ""
    engines = engine_map(body)
    assert engines["openai_compatible"]["available"] is False
    assert "AI_API_KEY" in engines["openai_compatible"]["message"]
    saved = json.loads(settings.ai_settings_path.read_text(encoding="utf-8"))
    assert "ai_api_key" not in saved
    # 其他字段仍在
    assert saved["ai_base_url"] == "https://api.example.com/v1"


def test_reset_removes_file_and_restores_defaults(client, settings):
    client.put("/api/ai/settings", json=payload())
    assert settings.ai_settings_path.exists()

    resp = client.delete("/api/ai/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["settings_file_exists"] is False
    assert body["provider"] == "mock"
    assert body["provider_source"] == "env"
    assert body["openai"]["model"] == ""
    assert body["openai"]["api_key_set"] is False
    engines = engine_map(body)
    assert engines["mock"]["is_default"] is True
    assert engines["openai_compatible"]["available"] is False
    assert not settings.ai_settings_path.exists()
    assert client.get("/api/health").json()["default_provider"] == "mock"

    # 再次删除（已不存在）也安全
    assert client.delete("/api/ai/settings").status_code == 200


def test_opencode_settings_and_detected_path(client, settings, tmp_path: Path):
    # 写入 opencode 命令并让它可执行（Windows 下 .cmd 需要存在；这里直接放一个文件并指向它）
    fake = tmp_path / "opencode-cli.exe"
    fake.write_bytes(b"")
    resp = client.put(
        "/api/ai/settings",
        json=payload(
            provider="opencode",
            openai=openai_section(api_key=""),
            opencode=opencode_section(command=str(fake), model="provider/model-x", agent="build", workdir="scripts", timeout_seconds=150),
        ),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "opencode"
    assert body["opencode"]["command"] == str(fake)
    assert body["opencode"]["model"] == "provider/model-x"
    assert body["opencode"]["agent"] == "build"
    # 相对路径按项目根目录解析为绝对路径
    assert body["opencode"]["workdir"] == str((ROOT / "scripts").resolve())
    assert body["opencode"]["timeout_seconds"] == 150.0
    engines = engine_map(body)
    assert engines["opencode"]["is_default"] is True
    # 可执行文件存在、工作目录存在 → 直接判定可用（不实际执行 CLI）
    assert engines["opencode"]["available"] is True
    assert "scripts" in engines["opencode"]["message"]
    assert engines["openai_compatible"]["available"] is False


# ---------- 环境变量回落 ----------

def test_saved_values_override_env_and_blank_values_fall_back(tmp_path: Path):
    base = dataclasses.replace(
        make_settings(tmp_path),
        ai_provider="mock",
        ai_base_url="https://env.example.com/v1",
        ai_model="env-model",
        ai_api_key="sk-env-key-abcdefgh",
        opencode_command="env-opencode",
    )
    service = AISettingsService(base)

    # 没有任何设置文件：完全使用环境变量
    view = service.public_view()
    assert view["openai"]["base_url"] == "https://env.example.com/v1"
    assert view["openai"]["api_key_source"] == "env"
    assert view["openai"]["api_key_masked"] == "sk-…efgh"
    assert view["opencode"]["command"] == "env-opencode"

    # 只保存 base_url 与 model：密钥与 command 仍回落到环境变量
    update = AISettingsUpdate(**payload(provider="openai_compatible", openai=openai_section(api_key="")))
    service.save(update)
    view = service.public_view()
    assert view["openai"]["base_url"] == "https://api.example.com/v1"
    assert view["openai"]["model"] == "demo-model"
    assert view["openai"]["api_key_set"] is True
    assert view["openai"]["api_key_source"] == "env"          # 文件里没有密钥，回落到环境变量
    assert view["openai"]["api_key_masked"] == "sk-…efgh"
    assert view["opencode"]["command"] == "env-opencode"
    assert service.effective().ai_api_key == "sk-env-key-abcdefgh"

    # 保存密钥后优先使用文件密钥
    service.save(AISettingsUpdate(**payload(provider="openai_compatible", openai=openai_section(api_key="sk-file-key-zzzzzzzz"))))
    view = service.public_view()
    assert view["openai"]["api_key_source"] == "settings"
    assert view["openai"]["api_key_masked"] == "sk-…zzzz"
    assert service.effective().ai_api_key == "sk-file-key-zzzzzzzz"

    # 清除文件密钥后再次回落到环境变量
    service.save(AISettingsUpdate(**payload(provider="openai_compatible", openai=openai_section(api_key="", clear_api_key=True))))
    assert service.public_view()["openai"]["api_key_source"] == "env"
    assert service.effective().ai_api_key == "sk-env-key-abcdefgh"

    # 删除本机设置：provider 也回到环境变量（mock）
    service.reset()
    assert service.public_view()["provider"] == "mock"
    assert service.effective().ai_base_url == "https://env.example.com/v1"


def test_corrupted_settings_file_is_ignored(tmp_path: Path):
    base = make_settings(tmp_path)
    base.ai_settings_path.parent.mkdir(parents=True, exist_ok=True)
    base.ai_settings_path.write_text("{ not valid json ", encoding="utf-8")
    service = AISettingsService(base)
    view = service.public_view()
    assert view["provider"] == "mock"
    assert view["openai"]["base_url"] == ""
    assert service.effective().ai_provider == "mock"

    # 非法取值（未知 provider / 超范围超时）被忽略并按默认处理
    base.ai_settings_path.write_text(json.dumps({"ai_provider": "evil", "ai_timeout_seconds": 99999, "unknown": 1}), encoding="utf-8")
    service = AISettingsService(base)
    assert service.public_view()["provider"] == "mock"
    assert service.effective().ai_timeout_seconds == base.ai_timeout_seconds


# ---------- 校验 ----------

def test_semantic_validation_reports_field_errors_without_writing(client, settings):
    bad = payload(
        openai=openai_section(base_url="ftp://bad-host", api_key="sk-has space"),
        opencode=opencode_section(command="opencode\nwhoami", workdir=str(ROOT / "no-such-dir-xyz")),
    )
    resp = client.put("/api/ai/settings", json=bad)
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error"
    assert body["detail"] == "AI 设置校验失败"
    fields = {e["field"]: e["message"] for e in body["errors"]}
    assert set(fields) == {"openai.base_url", "openai.api_key", "opencode.command", "opencode.workdir"}
    assert "http://" in fields["openai.base_url"]
    assert "空白" in fields["openai.api_key"]
    assert "换行" in fields["opencode.command"]
    assert "no-such-dir-xyz" in fields["opencode.workdir"]
    assert "sk-has space" not in resp.text
    assert not settings.ai_settings_path.exists()


def test_schema_validation_rejects_bad_provider_timeout_and_unknown_fields(client):
    resp = client.put("/api/ai/settings", json={"provider": "gpt-9", "openai": {}, "opencode": {}})
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"

    resp = client.put("/api/ai/settings", json=payload(openai=openai_section(timeout_seconds=1)))
    assert resp.status_code == 422
    errors = {e["field"]: e["message"] for e in resp.json()["errors"]}
    assert "openai.timeout_seconds" in errors

    resp = client.put("/api/ai/settings", json={**payload(), "evil": True})
    assert resp.status_code == 422

    resp = client.put("/api/ai/settings", json={"provider": "mock", "openai": {"base_url": "x", "hack": 1}})
    assert resp.status_code == 422


# ---------- 引擎刷新 ----------

def test_reload_keeps_custom_providers(container):
    class Custom:
        name = "custom"
        label = "Custom"

        def health_dict(self, *, is_default=False):
            return {"name": "custom", "label": "Custom", "available": True, "is_default": is_default, "message": "ok", "model": ""}

    container.ai_service.providers["custom"] = Custom()
    container.ai_settings.save(AISettingsUpdate(**payload(provider="mock", openai=openai_section(api_key="sk-reload-key-123456"))))
    engines = {e["name"]: e for e in container.ai_service.reload_providers()}
    assert "custom" in engines
    assert engines["openai_compatible"]["available"] is True
    assert engines["mock"]["is_default"] is True
    assert container.ai_service.settings.ai_base_url == "https://api.example.com/v1"
    assert container.ai_service.settings.ai_api_key == "sk-reload-key-123456"
    # 保存的 provider 也生效：再保存为 mock 时默认引擎跟随设置
    container.ai_settings.save(AISettingsUpdate(**payload(provider="mock", openai=openai_section(api_key=""))))
    engines = {e["name"]: e for e in container.ai_service.reload_providers()}
    assert engines["mock"]["is_default"] is True
    assert engines["openai_compatible"]["is_default"] is False
    # 留空的 api_key 不会清掉上一次保存的密钥
    assert container.ai_service.settings.ai_api_key == "sk-reload-key-123456"
