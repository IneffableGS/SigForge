import pytest

from sigforge.application.factory import build_paper_app
from sigforge.application.alerts.watch_service import resolve_watch_push


def test_resolve_watch_push_defaults_to_feishu(tmp_path):
    app = build_paper_app(data_dir=tmp_path / "data", static_data=True)
    assert resolve_watch_push(app, push=None) is True


def test_resolve_watch_push_explicit(tmp_path):
    app = build_paper_app(data_dir=tmp_path / "data", static_data=True)
    assert resolve_watch_push(app, push=False) is False


def test_create_app_without_watch_loop(tmp_path):
    from fastapi.testclient import TestClient
    from sigforge.api.app import create_app

    app = create_app(
        build_paper_app(data_dir=tmp_path / "data", static_data=True),
        watch_loop=False,
    )
    with TestClient(app, headers={"X-API-Key": "test-secret-key"}) as client:
        assert client.get("/health").status_code == 200
