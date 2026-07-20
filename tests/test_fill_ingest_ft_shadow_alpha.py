"""FT fill-ingest must not feed promotion live_alpha."""

from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.schema import FillEngine


def test_ft_fill_uses_ft_shadow_alpha_kind():
    assert FillIngestService._ledger_kind_for_fill(FillEngine.FREQTRADE) == "ft_shadow_alpha"


def test_paper_fill_still_uses_paper_alpha():
    assert FillIngestService._ledger_kind_for_fill(FillEngine.PAPER) == "paper_alpha"
