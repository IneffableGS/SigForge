"""The React build is served at /ui/react even though the legacy UI owns /ui."""

from fastapi.testclient import TestClient

import sigforge.api.frontend_bridge as bridge
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app


def test_react_build_is_served_under_ui_react(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>react-build</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('react')", encoding="utf-8")
    monkeypatch.setattr(bridge, "_DIST", dist)

    client = TestClient(create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True), api_key="k"))

    index = client.get("/ui/react/")
    assert index.status_code == 200
    assert "react-build" in index.text
    assert client.get("/ui/react/assets/app.js").status_code == 200
    # The legacy vanilla UI keeps /ui.
    assert client.get("/ui/").status_code == 200
