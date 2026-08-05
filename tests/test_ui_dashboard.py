from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.ui import ui_static_dir


def test_ui_static_dir_has_index():
    assert (ui_static_dir() / "index.html").is_file()
    assert (ui_static_dir() / "app.js").is_file()


def test_ui_config_endpoint(tmp_path):
    app = create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True))
    client = TestClient(app, headers={"X-API-Key": "test-secret-key"})
    resp = client.get("/ui/config")
    assert resp.status_code == 200
    data = resp.json()
    assert "1h" in data["timeframes"]
    assert data["debounce_ms"] >= 0


def test_ui_index_served(tmp_path):
    app = create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True))
    client = TestClient(app, headers={"X-API-Key": "test-secret-key"})
    resp = client.get("/ui/")
    assert resp.status_code == 200
    assert "SigForge Dashboard" in resp.text
