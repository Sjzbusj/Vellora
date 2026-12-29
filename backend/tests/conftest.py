"""测试公共夹具：临时数据库、独立设置、测试客户端。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.config import Settings  # noqa: E402
from backend.app.container import build_container  # noqa: E402


def make_settings(tmp_path: Path, **overrides) -> Settings:
    kwargs = dict(
        base_dir=ROOT,
        db_path=tmp_path / "test.db",
        rules_path=ROOT / "rules" / "selection_rules.json",
        migrations_dir=ROOT / "backend" / "migrations",
        export_dir=tmp_path / "exports",
        template_dir=tmp_path / "templates",
        data_dir=tmp_path,
        ai_settings_path=tmp_path / "ai_settings.json",
        update_dir=tmp_path / "updates",
        update_check_enabled=True,
        frozen=False,
        ai_provider="mock",
    )
    kwargs.update(overrides)
    return Settings(**kwargs)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def container(settings: Settings):
    return build_container(settings)


@pytest.fixture
def client(settings: Settings):
    from fastapi.testclient import TestClient

    from backend.app.main import create_app

    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
