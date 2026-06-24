import pytest

from sigforge.application.factory import build_paper_app


def test_tui_module_import():
    pytest.importorskip("textual")
    from sigforge.tui.app import DashboardApp

    app = build_paper_app(static_data=True)
    assert DashboardApp(app)._symbol
