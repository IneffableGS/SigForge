"""Phase 1D BLK-1 — skip flags forbidden on testnet/live."""

from __future__ import annotations

import pytest

from sigforge.layer5_execution.truth.skip_policy import (
    SkipFlagsForbiddenError,
    assert_skip_flags_allowed,
)


def test_paper_allows_skip_flags() -> None:
    assert_skip_flags_allowed(mode="paper", skip_recover=True, skip_sync=True)


def test_testnet_forbids_skip_recover() -> None:
    with pytest.raises(SkipFlagsForbiddenError, match="skip-recover"):
        assert_skip_flags_allowed(mode="testnet", skip_recover=True, skip_sync=False)


def test_testnet_forbids_skip_sync() -> None:
    with pytest.raises(SkipFlagsForbiddenError, match="skip-sync"):
        assert_skip_flags_allowed(mode="testnet", skip_recover=False, skip_sync=True)


def test_live_forbids_both_skips() -> None:
    with pytest.raises(SkipFlagsForbiddenError):
        assert_skip_flags_allowed(mode="live", skip_recover=True, skip_sync=True)


def test_testnet_allows_no_skips() -> None:
    assert_skip_flags_allowed(mode="testnet", skip_recover=False, skip_sync=False)
