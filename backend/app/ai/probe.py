"""AI 引擎连通性探测：拉取远程模型列表、探测 OpenCode CLI。

仅使用标准库；API Key 只用于请求头，不写入日志，也不会出现在错误信息中。
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ..errors import ProviderError, ValidationError

MAX_MODELS = 800
MAX_MODELS_BYTES = 4 * 1024 * 1024
MODELS_TIMEOUT_SECONDS = 20.0
PROBE_USER_AGENT = "Vellora/1.0 (+https://github.com/Sjzbusj/Vellora)"
OPENROUTER_REFERER = "https://github.com/Sjzbusj/Vellora"


def _auth_headers(base_url: str, api_key: str) -> dict[str, str]:
    headers = {"Accept": "application/json", "User-Agent": PROBE_USER_AGENT}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    # OpenRouter 建议带 Referer / 标题，用于统计与限额识别；不包含任何密钥
    if "openrouter.ai" in (base_url or "").lower():
        headers["HTTP-Referer"] = OPENROUTER_REFERER
        headers["X-Title"] = "Vellora"
    return headers


def http_error_detail(exc: urllib.error.HTTPError) -> str:
    """从错误响应里提取简短原因（兼容 OpenAI / OpenRouter 的 error.message 结构）。"""
    try:
        raw = exc.read().decode("utf-8", errors="replace")[:2000]
    except Exception:  # pragma: no cover - 读取失败时保持为空
        return ""
    try:
        data = json.loads(raw)
    except ValueError:
        return raw.strip()[:200]
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")[:240]
        if isinstance(err, str):
            return err[:240]
        if isinstance(data.get("message"), str):
            return str(data["message"])[:240]
    return ""


def http_error_message(code: int, detail: str = "", *, what: str = "模型接口") -> str:
    """把常见 HTTP 状态码翻译成可操作的中文提示（不包含密钥）。"""
    if code == 401:
        base = "API Key 无效或已过期（HTTP 401）：请检查密钥是否复制完整、是否属于该接口服务商。"
    elif code == 402:
        base = "账户额度不足（HTTP 402）：请到服务商控制台充值或更换 Key。"
    elif code == 403:
        base = "没有访问权限（HTTP 403）：可能是 Key 被限制、地区受限或该模型未开放。"
    elif code == 404:
        base = "接口地址或模型不存在（HTTP 404）：请检查接口地址是否以 /v1 结尾，以及模型名称是否拼写正确。"
    elif code == 429:
        base = "请求过于频繁或额度受限（HTTP 429）：请稍后重试。"
    elif 500 <= code < 600:
        base = f"服务商暂时不可用（HTTP {code}）：请稍后重试。"
    else:
        base = f"{what}返回 HTTP {code}。"
    if detail:
        base += f" 详情：{detail[:200]}"
    return base


def reason_text(reason: Any) -> str:
    """把底层网络异常翻译成简短原因，避免抛出过长堆栈。"""
    if isinstance(reason, socket.gaierror):
        return "域名解析失败，请检查网络或 DNS"
    if isinstance(reason, ConnectionRefusedError):
        return "连接被拒绝，请检查接口地址或代理"
    if isinstance(reason, ConnectionResetError):
        return "连接被重置，可能是网络限制或代理问题"
    if isinstance(reason, ssl.SSLError):
        return "TLS/SSL 握手失败（可能是网络受限、代理或系统时间问题）"
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "连接超时"
    text = str(reason or "").strip()
    return text[:140] if text else "网络不可用"


def _per_million(value: Any) -> str:
    """把「每 token 美元价格」换算为「每百万 token 美元」字符串；空/非法返回空串。"""
    if value is None or value == "":
        return ""
    try:
        price = Decimal(str(value)) * Decimal(1_000_000)
    except (InvalidOperation, ValueError):
        return ""
    if price < 0:
        return ""
    if price == 0:
        return "0"
    quant = price.quantize(Decimal("0.0001")) if price < Decimal("1") else price.quantize(Decimal("0.01"))
    text = format(quant.normalize(), "f")
    return text


def build_proxy_opener(proxy: str = "") -> urllib.request.OpenerDirector:
    """构建 opener：proxy 非空时走指定 HTTP(S) 代理；为空时沿用系统/环境变量代理。"""
    text = (proxy or "").strip()
    if text:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": text, "https": text}))
    return urllib.request.build_opener()


def open_url(
    request: urllib.request.Request,
    *,
    timeout: float,
    proxy: str = "",
    attempts: int = 2,
    max_bytes: int = 4 * 1024 * 1024,
) -> bytes:
    """发送请求并返回响应体。

    - 网络 / TLS / 超时类错误自动重试（默认 2 次）；HTTP 状态错误直接抛出，由调用方翻译成中文原因；
    - 填写了代理但代理连不上时自动回退直连，避免本机代理软件没启动时整条链路不可用。
    """
    text = (proxy or "").strip()
    if text:
        plan: list[tuple[urllib.request.OpenerDirector, int]] = [
            (build_proxy_opener(text), max(1, attempts)),
            (urllib.request.build_opener(urllib.request.ProxyHandler({})), max(1, attempts)),
        ]
    else:
        plan = [(build_proxy_opener(""), max(1, attempts))]
    last_exc: BaseException | None = None
    for opener, tries in plan:
        for attempt in range(tries):
            try:
                with opener.open(request, timeout=timeout) as response:
                    return response.read(max_bytes + 1)
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_exc = exc
                if attempt + 1 < tries:
                    time.sleep(0.45)
    if last_exc is not None:
        raise last_exc
    raise ProviderError("网络请求失败：未知错误")


def network_error_text(url: str, exc: BaseException, proxy: str = "") -> str:
    """把网络 / TLS / 超时异常翻译成可操作的中文提示（附带代理或重试建议）。"""
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
    else:
        reason = exc
    detail = "连接超时" if isinstance(reason, (TimeoutError, socket.timeout)) else reason_text(reason)
    if (proxy or "").strip():
        tail = f" 已尝试代理 {proxy.strip()} 与直连均失败，请确认代理程序正在运行、端口是否正确。"
    else:
        tail = " 如直连不稳定，可在「AI 设置 → 网络代理」填写本机代理（例如 Clash 的 http://127.0.0.1:7897）后重试。"
    return f"无法连接模型接口（{url}）：{detail}。{tail}"


COMMON_PROXY_PORTS = (7897, 7890, 10809, 10808, 2080, 1080, 8118, 33210)


def detect_local_proxies(host: str = "127.0.0.1") -> list[str]:
    """探测本机常见代理端口（Clash / Clash Verge / v2rayN / 通用 HTTP 代理），仅检查端口是否能连上。"""
    found: list[str] = []
    for port in COMMON_PROXY_PORTS:
        try:
            with socket.create_connection((host, port), timeout=0.3):
                found.append(f"http://{host}:{port}")
        except OSError:
            continue
    return found


def fetch_remote_models(
    base_url: str,
    api_key: str = "",
    *,
    timeout: float = MODELS_TIMEOUT_SECONDS,
    proxy: str = "",
) -> list[dict[str, Any]]:
    """请求 `{base_url}/models` 并归一化模型列表（OpenAI 兼容格式，兼容 OpenRouter 附加字段）。"""
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise ValidationError("请先填写接口地址（AI_BASE_URL），例如 https://openrouter.ai/api/v1")
    parsed = urlparse(base)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError("接口地址需以 http:// 或 https:// 开头，并包含主机名（例如 https://openrouter.ai/api/v1）")

    url = base + "/models"
    request = urllib.request.Request(url, headers=_auth_headers(base, api_key or ""), method="GET")
    try:
        raw = open_url(request, timeout=timeout, proxy=proxy, max_bytes=MAX_MODELS_BYTES)
    except urllib.error.HTTPError as exc:
        detail = http_error_detail(exc)
        code = exc.code
        if code == 404:
            message = "该接口不支持 /models 列表（HTTP 404）：可跳过拉取，直接手动填写模型名称。"
        else:
            message = http_error_message(code, detail)
        raise ProviderError(message, details={"status": code}) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(network_error_text(url, exc, proxy)) from exc
    if len(raw) > MAX_MODELS_BYTES:
        raise ProviderError("模型列表响应过大，已中止读取")
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError as exc:
        raise ProviderError("模型接口返回的不是合法 JSON，请检查接口地址是否正确（通常应以 /v1 结尾）") from exc

    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ProviderError("模型接口返回格式无法识别（缺少 data 列表）")

    collected: dict[str, dict[str, Any]] = {}
    for item in items:
        if isinstance(item, str):
            model_id, name, context, pricing = item.strip(), item.strip(), None, {}
        elif isinstance(item, dict):
            model_id = str(item.get("id") or "").strip()
            name = str(item.get("name") or model_id).strip()
            context = item.get("context_length")
            pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
        else:
            continue
        if not model_id or model_id in collected:
            continue
        collected[model_id] = {
            "id": model_id,
            "name": name[:140],
            "context_length": int(context) if isinstance(context, (int, float)) and context > 0 else None,
            "prompt_usd_per_m": _per_million(pricing.get("prompt")),
            "completion_usd_per_m": _per_million(pricing.get("completion")),
        }
        if len(collected) >= MAX_MODELS:
            break
    return [collected[key] for key in sorted(collected, key=lambda text: text.lower())]


def probe_chat(
    base_url: str,
    api_key: str,
    model: str,
    *,
    timeout: float = 30.0,
    proxy: str = "",
) -> dict[str, Any]:
    """用极小请求（最多 16 个输出 token）验证「模型真的可用」，能发现地区限制、无权限、模型下线等问题。"""
    base = (base_url or "").strip().rstrip("/")
    if not base or not model:
        raise ValidationError("请填写接口地址与模型名称后再测试模型")
    url = base + "/chat/completions"
    body = {
        "model": model,
        "max_tokens": 16,
        "temperature": 0,
        "messages": [{"role": "user", "content": "ping. Reply with OK only."}],
    }
    headers = {**_auth_headers(base, api_key or ""), "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    started = time.monotonic()
    try:
        raw = open_url(request, timeout=timeout, proxy=proxy, max_bytes=2 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        detail = http_error_detail(exc)
        message = http_error_message(exc.code, detail, what="模型对话接口")
        if exc.code == 429 and str(model).strip().lower().endswith(":free"):
            message += (
                " 当前模型是 OpenRouter 免费模型（ID 以 :free 结尾），免费额度经常被限流；"
                "建议改用低价付费模型（如 deepseek/deepseek-chat）或稍后重试。"
            )
        raise ProviderError(message) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(network_error_text(url, exc, proxy)) from exc
    elapsed = int((time.monotonic() - started) * 1000)
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError as exc:
        raise ProviderError("模型对话接口返回的不是合法 JSON，请检查接口地址是否以 /v1 结尾") from exc
    if not isinstance(payload, dict):
        raise ProviderError("模型对话接口返回了无法识别的数据格式")
    if payload.get("error") and not payload.get("choices"):
        err = payload.get("error")
        message = err.get("message") if isinstance(err, dict) else str(err)
        raise ProviderError(f"模型对话接口返回错误：{str(message)[:220]}")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ProviderError("模型对话接口响应缺少 choices（该模型可能不受支持或需要不同的请求格式）")
    message_obj = choices[0].get("message") if isinstance(choices[0].get("message"), dict) else {}
    content = message_obj.get("content")
    if isinstance(content, list):
        content = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return {
        "ok": True,
        "latency_ms": elapsed,
        "provider": str(payload.get("provider") or ""),
        "finish_reason": str(choices[0].get("finish_reason") or ""),
        "text": str(content or "")[:80],
    }


def probe_opencode(
    command: str,
    workdir: str | Path | None = None,
    *,
    timeout: float = 12.0,
) -> dict[str, Any]:
    """检查 OpenCode 命令是否存在并尝试执行 `--version`。不联网。"""
    from .opencode_provider import split_command

    parts = split_command((command or "").strip() or "opencode") or ["opencode"]
    exe = parts[0]
    candidate = Path(exe).expanduser()
    resolved = str(candidate) if candidate.exists() and candidate.is_file() else (shutil.which(exe) or "")
    result: dict[str, Any] = {"ok": False, "latency_ms": 0, "version": "", "resolved": resolved, "message": ""}
    if not resolved:
        result["message"] = f"未找到可执行文件：{exe}。请填写完整路径，或先安装 OpenCode 并加入 PATH。"
        return result

    cwd: str | None = None
    if workdir:
        dir_path = Path(str(workdir)).expanduser()
        if not dir_path.is_dir():
            result["message"] = f"工作目录不存在或不是文件夹：{dir_path}"
            return result
        cwd = str(dir_path)

    creationflags = int(getattr(subprocess, "CREATE_NO_WINDOW", 0) or 0) if os.name == "nt" else 0
    started = time.monotonic()
    try:
        completed = subprocess.run(
            [resolved, *parts[1:], "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=cwd,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired:
        result["message"] = f"执行 {exe} --version 超时（{timeout:g}s）"
        return result
    except OSError as exc:
        result["message"] = f"无法执行 {resolved}：{exc}"
        return result

    result["latency_ms"] = int((time.monotonic() - started) * 1000)
    output = (completed.stdout or completed.stderr or "").strip()
    first_line = output.splitlines()[0][:120] if output else ""
    result["version"] = first_line
    if completed.returncode == 0:
        result["ok"] = True
        result["message"] = f"可执行文件可用：{resolved}" + (f"（{first_line}）" if first_line else "")
    else:
        result["message"] = f"执行 {exe} --version 失败（退出码 {completed.returncode}）：{first_line or '无输出'}"
    return result
