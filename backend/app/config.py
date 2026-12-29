"""应用配置：路径与参数通过环境变量注入；AI 密钥默认走环境变量或本机设置文件。

路径解析同时兼容两种运行方式：
- 源码运行：资源根与数据根都在项目目录（项目/rules、项目/data …），与开发时一致；
- PyInstaller 打包（sys.frozen）：静态资源 / rules / migrations 位于解包目录 _MEIPASS，
  数据（products.db、exports、templates、ai_settings.json、updates）放在用户数据目录
  （Windows: %LOCALAPPDATA%\\Vellora；macOS: ~/Library/Application Support/Vellora；Linux: ~/.local/share/Vellora），
  可用 VELLORA_DATA_DIR 覆盖。打包版如需便携，也可把 VELLORA_DATA_DIR 指向 exe 同目录下的 data。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .version import DEFAULT_UPDATE_URL

BASE_DIR = Path(__file__).resolve().parents[2]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """只读资源（static / rules / migrations）所在目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", BASE_DIR)).resolve()
    return BASE_DIR


def _path_from_env(name: str, default: str, base: Path) -> Path:
    raw = os.getenv(name, default)
    path = Path(raw).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise RuntimeError(f"环境变量 {name} 必须是数字") from exc


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _data_root(base: Path, frozen: bool) -> Path:
    raw = os.getenv("VELLORA_DATA_DIR", "").strip()
    if raw:
        path = Path(raw).expanduser()
        return path if path.is_absolute() else (base / path).resolve()
    if not frozen:
        return base / "data"
    if os.name == "nt":
        root = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.getenv("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
    return (root / "Vellora").resolve()


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    db_path: Path
    rules_path: Path
    migrations_dir: Path
    export_dir: Path
    template_dir: Path
    data_dir: Path = BASE_DIR / "data"
    ai_settings_path: Path = BASE_DIR / "data" / "ai_settings.json"
    ai_provider: str = "mock"
    ai_model: str = ""
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: float = 90.0
    ai_proxy: str = ""
    opencode_command: str = "opencode"
    opencode_model: str = ""
    opencode_agent: str = ""
    opencode_workdir: Path = BASE_DIR
    opencode_timeout_seconds: float = 120.0
    # 应用内更新
    update_check_url: str = DEFAULT_UPDATE_URL
    update_check_enabled: bool = True
    update_dir: Path = BASE_DIR / "data" / "updates"
    update_proxy: str = ""
    github_token: str = ""
    frozen: bool = False

    @classmethod
    def from_env(cls, base_dir: Path | None = None) -> "Settings":
        frozen = is_frozen()
        if base_dir is not None:
            base = base_dir.resolve()
        elif frozen:
            # 打包版：以 exe 所在目录为基准（用户数据仍写 _data_root），避免把
            # OpenCode 默认工作目录指向 _MEIxxxx 临时解包目录（exe 退出后即失效）。
            base = Path(sys.executable).resolve().parent
        else:
            base = BASE_DIR
        resources = Path(getattr(sys, "_MEIPASS", base)).resolve() if frozen else base
        data_root = _data_root(base, frozen)
        return cls(
            base_dir=base,
            data_dir=data_root,
            db_path=_path_from_env("DATABASE_PATH", str(data_root / "products.db"), base),
            rules_path=_path_from_env("RULES_PATH", str(resources / "rules" / "selection_rules.json"), base),
            migrations_dir=resources / "backend" / "migrations",
            export_dir=_path_from_env("EXPORT_DIR", str(data_root / "exports"), base),
            template_dir=_path_from_env("TEMPLATE_DIR", str(data_root / "templates"), base),
            ai_settings_path=_path_from_env("AI_SETTINGS_PATH", str(data_root / "ai_settings.json"), base),
            ai_provider=(os.getenv("AI_PROVIDER", "mock").strip().lower() or "mock"),
            ai_model=os.getenv("AI_MODEL", "").strip(),
            ai_base_url=os.getenv("AI_BASE_URL", "").strip(),
            ai_api_key=os.getenv("AI_API_KEY", "").strip(),
            ai_timeout_seconds=_float_env("AI_TIMEOUT_SECONDS", 90.0),
            ai_proxy=(os.getenv("AI_PROXY", "").strip() or os.getenv("VELLORA_AI_PROXY", "").strip()),
            opencode_command=os.getenv("OPENCODE_COMMAND", "opencode").strip() or "opencode",
            opencode_model=os.getenv("OPENCODE_MODEL", "").strip(),
            opencode_agent=os.getenv("OPENCODE_AGENT", "").strip(),
            opencode_workdir=_path_from_env("OPENCODE_WORKDIR", str(data_root) if frozen else ".", base),
            opencode_timeout_seconds=_float_env("OPENCODE_TIMEOUT_SECONDS", 120.0),
            update_check_url=(os.getenv("VELLORA_UPDATE_URL", "").strip() or DEFAULT_UPDATE_URL),
            update_check_enabled=_bool_env("VELLORA_UPDATE_CHECK", True),
            update_dir=_path_from_env("VELLORA_UPDATE_DIR", str(data_root / "updates"), base),
            update_proxy=os.getenv("VELLORA_UPDATE_PROXY", "").strip(),
            github_token=(os.getenv("VELLORA_GITHUB_TOKEN", "").strip() or os.getenv("GITHUB_TOKEN", "").strip()),
            frozen=frozen,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
