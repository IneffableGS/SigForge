"""The quote-based paper account and its routes were removed 2026-11-11 (owner: approved deleting the paper account and
its approval flow; CHG-2026-11-066). It had no quote source since the per-second collector was retired (CHG-2026-11-061)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app


def test_the_paper_account_routes_are_gone(tmp_path):
    app = create_app(build_paper_app(data_dir=tmp_path, static_data=True), api_key="k")
    with TestClient(app, headers={"X-API-Key": "k"}) as client:
        assert client.get("/api/simulation/paper/state").status_code == 404
        assert client.post("/api/simulation/paper/orders", json={}).status_code in (404, 405)
        assert client.post("/api/simulation/paper/settle", json={}).status_code in (404, 405)
        # the controlled simulation was a different system; it was removed later the same day (CHG-2026-11-070)
        assert client.get("/api/simulation/ledger-state").status_code == 404
