"""应用内更新测试：版本比较、检查更新（GitHub Release 模拟）、缓存、下载进度、源码/打包模式安装校验与 API。"""
from __future__ import annotations

import dataclasses
import json
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.errors import ConflictError, ValidationError
from backend.app.main import create_app
from backend.app.services.update_service import (
    UpdateCheckError,
    UpdateService,
    is_newer,
    parse_version,
)
from backend.app.version import VERSION
from backend.tests.conftest import make_settings

EXE_BYTES = b"MZ" + b"\x90" * 2048 + b"VELLORA-FAKE-EXE-PAYLOAD"


def _next_version(version: str) -> str:
    major, minor, patch = version.split(".")
    return f"{major}.{minor}.{int(patch) + 1}"


NEXT_VERSION = _next_version(VERSION)          # 相对当前 VERSION 的下一个补丁版本（如 1.0.1 → 1.0.2）
NEXT_TAG = f"v{NEXT_VERSION}"
NEXT_ASSET = f"Vellora-{NEXT_VERSION}-win-x64.exe"


# ---------- 本地模拟更新源（/release.json + /asset.exe） ----------

class MockReleaseServer:
    def __init__(self) -> None:
        self.release: dict | None = None
        self.release_status = 200
        self.asset_bytes = EXE_BYTES
        self.asset_status = 200
        self.hits: list[str] = []
        state = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _send(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):  # noqa: N802
                state.hits.append(self.path)
                if self.path == "/release.json":
                    if state.release_status != 200:
                        self._send(state.release_status, json.dumps({"message": "err"}).encode(), "application/json")
                        return
                    self._send(200, json.dumps(state.release or {}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                elif self.path == "/asset.exe":
                    if state.asset_status != 200:
                        self._send(state.asset_status, b"missing", "text/plain")
                        return
                    self._send(200, state.asset_bytes, "application/octet-stream")
                else:
                    self._send(404, b"not found", "text/plain")

            def log_message(self, *args):
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def release_payload(
        self,
        tag: str = NEXT_TAG,
        *,
        notes: str = "## 更新内容\n\n- 新增：应用内检查更新与一键升级\n- 修复：若干细节问题\n",
        asset_name: str | None = NEXT_ASSET,
        extra_assets: bool = True,
        asset_url: str | None = None,
        asset_size: int | None = None,
        prerelease: bool = False,
        draft: bool = False,
    ) -> dict:
        assets = []
        if extra_assets:
            assets.append({"name": "SHA256SUMS.txt", "size": 64, "browser_download_url": f"{self.base_url}/asset.exe"})
        if asset_name is not None:
            assets.insert(
                0,
                {
                    "name": asset_name,
                    "size": len(self.asset_bytes) if asset_size is None else asset_size,
                    "browser_download_url": asset_url or f"{self.base_url}/asset.exe",
                },
            )
        return {
            "tag_name": tag,
            "name": f"Vellora {tag}",
            "body": notes,
            "html_url": f"https://github.com/Sjzbusj/Vellora/releases/tag/{tag}",
            "published_at": "2026-12-29T06:00:00Z",
            "prerelease": prerelease,
            "draft": draft,
            "assets": assets,
        }

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def release_server():
    server = MockReleaseServer()
    yield server
    server.close()


def make_service(tmp_path: Path, server: MockReleaseServer | None = None, **overrides) -> UpdateService:
    kwargs = {"update_dir": tmp_path / "updates"}
    if server is not None:
        kwargs["update_check_url"] = f"{server.base_url}/release.json"
    kwargs.update(overrides)
    settings = make_settings(tmp_path, **kwargs)
    return UpdateService(settings)


def wait_download(service: UpdateService, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = service.download_state()
        if state["state"] != "downloading":
            return state
        time.sleep(0.03)
    raise AssertionError("download did not finish in time")


# ---------- 版本工具 ----------

def test_parse_version_and_compare():
    assert parse_version("v1.2.3") == (1, 2, 3, "")
    assert parse_version("2.0.0-beta.1") == (2, 0, 0, "beta.1")
    assert parse_version("nightly") is None
    assert parse_version("") is None
    assert parse_version(None) is None

    assert is_newer("1.0.1", "1.0.0") is True
    assert is_newer("v1.1.0", "1.0.9") is True
    assert is_newer("2.0.0", "1.9.9") is True
    assert is_newer("1.0.0", "1.0.0") is False
    assert is_newer("0.9.9", "1.0.0") is False
    assert is_newer("1.0.0", "1.0.0-beta") is True      # 正式版高于同号预发布
    assert is_newer("1.0.0-beta", "1.0.0") is False
    assert is_newer("1.1.0-beta.1", "1.0.0") is True
    assert is_newer("not-a-version", "1.0.0") is False


# ---------- 检查更新（注入 fetcher，离线） ----------

def test_check_update_available_picks_exe_asset_and_notes(tmp_path: Path):
    calls: list[str] = []

    def fetcher(url: str) -> dict:
        calls.append(url)
        return {
            "tag_name": "v1.2.0",
            "name": "Vellora v1.2.0",
            "body": "## 更新内容\n\n- 新增：某功能\n",
            "html_url": "https://github.com/Sjzbusj/Vellora/releases/tag/v1.2.0",
            "published_at": "2026-12-29T06:00:00Z",
            "prerelease": False,
            "draft": False,
            "assets": [
                {"name": "SHA256SUMS.txt", "size": 10, "browser_download_url": "https://example.com/sums.txt"},
                {"name": "Vellora-1.2.0-linux-x64", "size": 10, "browser_download_url": "https://example.com/linux"},
                {"name": "Vellora-v1.2.0-win-x64.exe", "size": 999, "browser_download_url": "https://example.com/Vellora-v1.2.0-win-x64.exe"},
                {"name": "Vellora-v1.2.0-win-x64.exe.blockmap", "size": 5, "browser_download_url": "https://example.com/b"},
            ],
        }

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=fetcher, check_url="https://updates.example/release.json")
    result = service.check()
    assert result["status"] == "update_available"
    assert result["current_version"] == "1.0.0"
    assert result["cached"] is False
    assert result["error"] == ""
    latest = result["latest"]
    assert latest["version"] == "1.2.0" and latest["tag"] == "v1.2.0"
    assert "新增：某功能" in latest["notes"]
    assert latest["prerelease"] is False
    assert latest["html_url"].endswith("/v1.2.0")
    assert latest["asset"]["name"] == "Vellora-v1.2.0-win-x64.exe"
    assert latest["asset"]["size"] == 999
    assert latest["asset"]["download_url"] == "https://example.com/Vellora-v1.2.0-win-x64.exe"
    assert calls == ["https://updates.example/release.json"]

    # 二次检查命中缓存，不再调用 fetcher；force=True 强制刷新
    again = service.check()
    assert again["cached"] is True and len(calls) == 1
    forced = service.check(force=True)
    assert forced["cached"] is False and len(calls) == 2


def test_check_up_to_date_and_older_release(tmp_path: Path):
    release = {
        "tag_name": "v1.0.0",
        "name": "Vellora v1.0.0",
        "body": "notes",
        "assets": [{"name": "Vellora-v1.0.0-win-x64.exe", "size": 1, "browser_download_url": "https://example.com/a.exe"}],
    }
    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=lambda url: release, check_url="https://x/release.json")
    result = service.check()
    assert result["status"] == "up_to_date"
    assert result["latest"]["version"] == "1.0.0"
    assert result["latest"]["notes"] == "" and result["latest"]["asset"] is None

    older = dict(release, tag_name="v0.9.0")
    service2 = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=lambda url: older, check_url="https://x/release.json")
    assert service2.check()["status"] == "up_to_date"


@pytest.mark.parametrize(
    ("exc", "needle"),
    [
        (UpdateCheckError("自定义错误"), "自定义错误"),
        (urllib.error.URLError("offline"), "无法连接更新服务器"),
        (TimeoutError("slow"), "超时"),
        (ValueError("bad json"), "无法识别的数据"),
    ],
)
def test_check_errors_are_reported_as_status_error(tmp_path: Path, exc, needle):
    def fetcher(url):
        raise exc

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=fetcher, check_url="https://x/release.json")
    result = service.check()
    assert result["status"] == "error"
    assert result["latest"] is None
    assert needle in result["error"]


def test_http_404_and_403_errors_are_friendly(release_server: MockReleaseServer, tmp_path: Path):
    service = make_service(tmp_path, release_server)
    release_server.release_status = 404
    result = service.check()
    assert result["status"] == "error" and "还没有发布 Release" in result["error"]

    release_server.release_status = 403
    result = service.check(force=True)
    assert result["status"] == "error" and "限流" in result["error"]


def test_check_handles_bad_tag_draft_and_disabled(tmp_path: Path):
    def make(payload: dict, **kwargs) -> UpdateService:
        return UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=lambda url: payload, check_url="https://x/release.json", **kwargs)

    bad_tag = make({"tag_name": "nightly", "assets": []}).check()
    assert bad_tag["status"] == "error" and "版本号" in bad_tag["error"]

    draft = make({"tag_name": "v9.9.9", "draft": True, "assets": []}).check()
    assert draft["status"] == "error" and "草稿" in draft["error"]

    not_dict = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=lambda url: ["oops"], check_url="https://x/release.json").check()
    assert not_dict["status"] == "error"

    disabled = UpdateService(
        make_settings(tmp_path, update_check_enabled=False),
        version="1.0.0",
        fetcher=lambda url: {"tag_name": "v9.9.9"},
        check_url="https://x/release.json",
    )
    result = disabled.check()
    assert result["status"] == "disabled"
    assert "VELLORA_UPDATE_CHECK" in result["error"]
    with pytest.raises(ValidationError):
        disabled.start_download()


def test_info_reports_mode_and_no_network(tmp_path: Path):
    called: list[str] = []
    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=lambda url: called.append(url) or {}, check_url="https://x/release.json")
    info = service.info()
    assert called == []                       # info 不触发网络请求
    assert info["app"] == "Vellora"
    assert info["current_version"] == "1.0.0"
    assert info["repo"] == "Sjzbusj/Vellora"
    assert info["enabled"] is True
    assert info["frozen"] is False
    assert info["can_self_update"] is False
    assert info["mode"] == "source"
    assert info["last_check"] is None
    assert info["download"]["state"] == "idle"
    assert info["download"]["can_apply"] is False


# ---------- 下载与安装校验 ----------

def test_download_then_apply_in_source_mode_requires_manual_install(release_server: MockReleaseServer, tmp_path: Path):
    service = make_service(tmp_path, release_server)
    with pytest.raises(ValidationError):        # 还没检查过
        service.start_download()

    release_server.release = release_server.release_payload()
    check = service.check()
    assert check["status"] == "update_available"
    assert check["latest"]["asset"]["name"] == NEXT_ASSET

    started = service.start_download()
    assert started["state"] in {"downloading", "ready"}
    state = wait_download(service)
    assert state["state"] == "ready"
    assert state["version"] == NEXT_VERSION
    assert state["percent"] == 100.0
    assert state["downloaded"] == len(EXE_BYTES) == state["total"]
    assert state["error"] == ""
    assert state["can_apply"] is False          # 源码模式不可一键安装
    saved = Path(state["saved_path"])
    assert saved.exists() and saved.parent == tmp_path / "updates"
    assert saved.read_bytes() == EXE_BYTES
    assert not (saved.parent / (saved.name + ".part")).exists()

    # 已就绪时重复调用不会再发起下载，直接返回 ready
    hits_before = release_server.hits.count("/asset.exe")
    again = service.start_download()
    assert again["state"] == "ready"
    assert release_server.hits.count("/asset.exe") == hits_before

    # 源码运行：拒绝一键安装，并给出下载地址
    with pytest.raises(ValidationError) as exc:
        service.apply()
    assert "源码运行模式" in exc.value.message
    assert exc.value.details["reason"] == "not_frozen"
    assert exc.value.details["download_url"].endswith("/asset.exe")


def test_download_rejects_non_loopback_http_and_missing_asset(release_server: MockReleaseServer, tmp_path: Path):
    service = make_service(tmp_path, release_server)
    release_server.release = release_server.release_payload(asset_url="http://example.com/Vellora.exe")
    assert service.check()["status"] == "update_available"
    with pytest.raises(ValidationError) as exc:
        service.start_download()
    assert "下载地址不合法" in exc.value.message

    release_server.release = release_server.release_payload(asset_name=None)
    assert service.check(force=True)["status"] == "update_available"
    assert service._last_result["latest"]["asset"] is None
    with pytest.raises(ValidationError) as exc:
        service.start_download()
    assert "没有提供 Windows 安装包" in exc.value.message


def test_download_failure_sets_error_state_and_cleans_part_file(release_server: MockReleaseServer, tmp_path: Path):
    service = make_service(tmp_path, release_server)
    release_server.release = release_server.release_payload()
    service.check()
    release_server.asset_status = 404
    service.start_download()
    state = wait_download(service)
    assert state["state"] == "error"
    assert "下载更新包失败" in state["error"] or "HTTP 404" in state["error"]
    assert list((tmp_path / "updates").glob("*.part")) == []

    # 恢复正常后重新下载可以成功
    release_server.asset_status = 200
    service.start_download()
    state = wait_download(service)
    assert state["state"] == "ready"


def test_apply_requires_ready_and_valid_exe_and_resets_when_version_changes(release_server: MockReleaseServer, tmp_path: Path):
    service = make_service(tmp_path, release_server)
    with pytest.raises(ConflictError):
        service.apply()

    # 模拟打包环境：仅验证前置校验（不真正启动 PowerShell / 覆盖程序）
    frozen_settings = dataclasses.replace(make_settings(tmp_path, update_check_url=f"{release_server.base_url}/release.json"), frozen=True)
    frozen = UpdateService(frozen_settings, version="1.0.0")
    release_server.release = release_server.release_payload()
    frozen.check()
    assert frozen.info()["mode"] == "windows-exe"
    frozen.start_download()
    state = wait_download(frozen)
    assert state["state"] == "ready" and state["can_apply"] is True

    # 更新包不是 PE 文件 → 拒绝（用「打包模式」服务验证前置校验；不会启动系统更新脚本或覆盖文件）
    bad = make_service(tmp_path, release_server)
    bad.settings = dataclasses.replace(bad.settings, frozen=True)
    release_server.asset_bytes = b"this is not an executable"
    release_server.release = release_server.release_payload("v1.1.0")
    bad.check()
    bad.start_download()
    assert wait_download(bad)["state"] == "ready"
    saved = Path(bad.download_state()["saved_path"])
    with pytest.raises(ValidationError) as exc:
        bad.apply()
    assert "不是有效的 Windows 可执行文件" in exc.value.message

    # 更新包被删除 → 状态重置并提示重新下载
    saved.unlink()
    with pytest.raises(ConflictError):
        bad.apply()
    assert bad.download_state()["state"] == "idle"

    # 远端出现更新版本后，旧的 ready 状态会被重置
    release_server.asset_bytes = EXE_BYTES
    release_server.release = release_server.release_payload("v1.2.0")
    frozen.check(force=True)
    assert frozen.download_state()["state"] == "idle"


# ---------- HTTP 接口 ----------

def test_update_api_endpoints(tmp_path: Path, release_server: MockReleaseServer):
    release_server.release = release_server.release_payload()
    settings = make_settings(
        tmp_path,
        update_check_url=f"{release_server.base_url}/release.json",
        update_dir=tmp_path / "updates",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["version"] == VERSION
        assert health["app"] == "Vellora 跨境选品工作台"
        assert health["frozen"] is False

        info = client.get("/api/update/info").json()
        assert info["current_version"] == VERSION and info["enabled"] is True and info["mode"] == "source"
        assert info["last_check"] is None and info["download"]["state"] == "idle"

        checked = client.post("/api/update/check", json={"force": True})
        assert checked.status_code == 200
        body = checked.json()
        assert body["status"] == "update_available"
        assert body["latest"]["version"] == NEXT_VERSION
        assert "新增：应用内检查更新与一键升级" in body["latest"]["notes"]
        assert body["latest"]["asset"]["name"].endswith(".exe")

        cached = client.post("/api/update/check").json()
        assert cached["cached"] is True

        started = client.post("/api/update/download")
        assert started.status_code == 200
        deadline = time.monotonic() + 10
        state = {}
        while time.monotonic() < deadline:
            state = client.get("/api/update/download").json()
            if state["state"] != "downloading":
                break
            time.sleep(0.03)
        assert state["state"] == "ready" and state["percent"] == 100.0
        assert state["can_apply"] is False

        # 源码模式下申请一键安装 → 422，带手动下载地址
        applied = client.post("/api/update/apply")
        assert applied.status_code == 422
        err = applied.json()
        assert err["code"] == "validation_error"
        assert "不支持一键更新" in err["detail"]
        assert str(err["errors"]["reason"]) == "not_frozen"
        assert err["errors"]["download_url"].startswith(release_server.base_url)

        # 续传查询：info 里能看到下载状态
        info2 = client.get("/api/update/info").json()
        assert info2["download"]["state"] == "ready" and info2["last_check"]["status"] == "update_available"

        # 请求体校验
        assert client.post("/api/update/check", json={"force": "maybe"}).status_code == 422
        assert client.post("/api/update/check", json={"unknown": 1}).status_code == 422


def test_update_api_disabled_and_system_info(tmp_path: Path):
    settings = make_settings(tmp_path, update_check_enabled=False)
    app = create_app(settings)
    with TestClient(app) as client:
        info = client.get("/api/update/info").json()
        assert info["enabled"] is False
        checked = client.post("/api/update/check").json()
        assert checked["status"] == "disabled"
        assert client.post("/api/update/download").status_code == 422

        system = client.get("/api/system/info").json()
        assert system["app"] == "Vellora"
        assert system["version"] == VERSION
        assert system["frozen"] is False
        assert system["data_dir"] == str(tmp_path)
        assert system["db_path"] == str(tmp_path / "test.db")
        assert system["updates_dir"] == str(tmp_path / "updates")
        assert system["repo_url"] == "https://github.com/Sjzbusj/Vellora"
        assert isinstance(system["lan_urls"], list)


def test_apply_without_ready_download_returns_409(tmp_path: Path, release_server: MockReleaseServer):
    settings = make_settings(tmp_path, update_check_url=f"{release_server.base_url}/release.json", update_dir=tmp_path / "updates")
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.post("/api/update/apply")
        assert resp.status_code == 409
        assert resp.json()["code"] == "conflict"


# ---------- 联网诊断、代理 / Token 配置 ----------

def test_update_info_reports_proxy_and_token_flags_without_leaking_token(tmp_path: Path):
    service = UpdateService(
        make_settings(tmp_path, update_proxy="http://127.0.0.1:7890", github_token="ghp_supersecret1234567890"),
        version="1.0.0",
        fetcher=lambda url: {},
        check_url="https://x/release.json",
    )
    info = service.info()
    assert info["proxy_configured"] is True and info["token_configured"] is True
    assert "ghp_supersecret" not in json.dumps(info, ensure_ascii=False)
    headers = service._auth_headers()
    assert headers["Authorization"] == "Bearer ghp_supersecret1234567890"
    assert "X-GitHub-Api-Version" in headers


def test_update_errors_include_repo_reason_and_proxy_hint(tmp_path: Path):
    import io

    def err404(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", None, io.BytesIO(b'{"message":"Not Found"}'))

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=err404, check_url="https://x/release.json")
    result = service.check()
    assert result["status"] == "error"
    assert "Sjzbusj/Vellora" in result["error"] and "还没有发布 Release" in result["error"]

    def offline(url):
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=offline, check_url="https://x/release.json")
    result = service.check()
    assert "无法连接更新服务器" in result["error"]
    assert "连接被拒绝" in result["error"]
    assert "VELLORA_UPDATE_PROXY" in result["error"]


def test_default_fetcher_reaches_a_local_release_server(release_server: MockReleaseServer, tmp_path: Path):
    """不注入 fetcher 时走真实 urllib 路径（指向本地模拟 Release 服务）。"""
    release_server.release = release_server.release_payload()
    service = UpdateService(
        make_settings(tmp_path, update_check_url=f"{release_server.base_url}/release.json", update_dir=tmp_path / "updates"),
        version="1.0.0",
    )
    result = service.check()
    assert result["status"] == "update_available", result
    assert result["latest"]["version"] == NEXT_VERSION
    assert any(hit == "/release.json" for hit in release_server.hits)


# ---------- 联网诊断、代理 / Token 配置 ----------

def test_update_info_reports_proxy_and_token_flags_without_leaking_token(tmp_path: Path):
    service = UpdateService(
        make_settings(tmp_path, update_proxy="http://127.0.0.1:7890", github_token="ghp_supersecret1234567890"),
        version="1.0.0",
        fetcher=lambda url: {},
        check_url="https://x/release.json",
    )
    info = service.info()
    assert info["proxy_configured"] is True and info["token_configured"] is True
    assert "ghp_supersecret" not in json.dumps(info, ensure_ascii=False)
    headers = service._auth_headers()
    assert headers["Authorization"] == "Bearer ghp_supersecret1234567890"
    assert "X-GitHub-Api-Version" in headers


def test_update_errors_include_repo_reason_and_proxy_hint(tmp_path: Path):
    import io

    def err404(url):
        raise urllib.error.HTTPError(url, 404, "Not Found", None, io.BytesIO(b'{"message":"Not Found"}'))

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=err404, check_url="https://x/release.json")
    result = service.check()
    assert result["status"] == "error"
    assert "Sjzbusj/Vellora" in result["error"] and "还没有发布 Release" in result["error"]

    def offline(url):
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    service = UpdateService(make_settings(tmp_path), version="1.0.0", fetcher=offline, check_url="https://x/release.json")
    result = service.check()
    assert "无法连接更新服务器" in result["error"]
    assert "连接被拒绝" in result["error"]
    assert "VELLORA_UPDATE_PROXY" in result["error"]


def test_default_fetcher_reaches_a_local_release_server(release_server: MockReleaseServer, tmp_path: Path):
    """不注入 fetcher 时走真实 urllib 路径（指向本地模拟 Release 服务）。"""
    release_server.release = release_server.release_payload()
    service = UpdateService(
        make_settings(tmp_path, update_check_url=f"{release_server.base_url}/release.json", update_dir=tmp_path / "updates"),
        version="1.0.0",
    )
    result = service.check()
    assert result["status"] == "update_available", result
    assert result["latest"]["version"] == NEXT_VERSION
    assert any(hit == "/release.json" for hit in release_server.hits)

def test_update_proxy_falls_back_to_direct_when_unreachable(release_server: MockReleaseServer, tmp_path: Path):
    """显式设置了 VELLORA_UPDATE_PROXY 但代理不可达时，自动回退直连；AI 代理不会被自动用于更新检查。"""
    release_server.release = release_server.release_payload()
    settings = make_settings(tmp_path, update_check_url=f"{release_server.base_url}/release.json",
                             update_dir=tmp_path / "updates", update_proxy="http://127.0.0.1:9")
    service = UpdateService(settings, version="1.0.0")
    assert service.info()["proxy_configured"] is True
    result = service.check()
    assert result["status"] == "update_available", result
    assert result["latest"]["version"] == NEXT_VERSION

    # 只设置 AI 代理时，更新服务仍视为未配置代理（避免共享代理出口的 GitHub 限流）
    ai_only = make_settings(tmp_path, update_dir=tmp_path / "updates", update_proxy="", ai_proxy="http://127.0.0.1:7897")
    assert UpdateService(ai_only, version="1.0.0", fetcher=lambda url: {}).info()["proxy_configured"] is False
