"""Data layer Provider Identity + registry tests (C-L1-05 / HG-L1-5 / Q-04)."""

from __future__ import annotations

import pytest

from sigforge.application.data_provider_registry import (
    BINANCE_OFFICIAL_PROVIDER_ID,
    BINANCE_REST_PROVIDER_ID,
    BINANCE_VISION_PROVIDER_ID,
    BINANCE_WS_PROVIDER_ID,
    GATE_PROVIDER_ID,
    TARDIS_PROVIDER_ID,
    all_providers,
    identity_for_source_tag,
    provider_identity,
    substituting_providers,
)
from sigforge.contracts.data_provider_identity import (
    AcquisitionMethod,
    ProviderIdentity,
    ProviderType,
)


def test_registry_names_every_provider_found_in_the_entry_audit() -> None:
    ids = {p.provider_id for p in all_providers()}
    assert ids == {
        TARDIS_PROVIDER_ID,
        BINANCE_WS_PROVIDER_ID,
        BINANCE_OFFICIAL_PROVIDER_ID,
        BINANCE_REST_PROVIDER_ID,
        BINANCE_VISION_PROVIDER_ID,
        GATE_PROVIDER_ID,
    }


def test_research_providers_declare_no_fallback() -> None:
    for provider_id in (TARDIS_PROVIDER_ID, BINANCE_WS_PROVIDER_ID,
                        BINANCE_OFFICIAL_PROVIDER_ID):
        provider = provider_identity(provider_id)
        assert provider.fallback_from == ()
        assert provider.is_substituting is False


def test_operational_fallbacks_are_declared_not_silent() -> None:
    substituting = {p.provider_id: p for p in substituting_providers()}
    assert set(substituting) == {BINANCE_VISION_PROVIDER_ID, GATE_PROVIDER_ID}
    for provider in substituting.values():
        assert provider.fallback_from == (BINANCE_REST_PROVIDER_ID,)
        assert BINANCE_REST_PROVIDER_ID not in (provider.provider_id,)
        assert provider.to_payload()["is_substituting"] is True


def test_source_tags_resolve_back_to_a_provider() -> None:
    assert identity_for_source_tag("tardis:binance-futures:book_ticker").provider_id == (
        TARDIS_PROVIDER_ID
    )
    assert identity_for_source_tag(
        "binance-ws:binance-usds-m-futures:book_ticker"
    ).provider_id == BINANCE_WS_PROVIDER_ID
    assert identity_for_source_tag(
        "binance-official:binance-usds-m-futures:book_ticker"
    ).provider_id == BINANCE_OFFICIAL_PROVIDER_ID
    assert identity_for_source_tag("binance").provider_id == BINANCE_REST_PROVIDER_ID
    assert identity_for_source_tag("gate").provider_id == GATE_PROVIDER_ID
    assert identity_for_source_tag("something-unknown") is None


def test_undeclared_provider_has_no_identity() -> None:
    with pytest.raises(KeyError, match="UNDECLARED_PROVIDER"):
        provider_identity("some-new-vendor")


def test_provider_cannot_fall_back_to_itself() -> None:
    with pytest.raises(ValueError, match="PROVIDER_CANNOT_FALL_BACK_TO_ITSELF"):
        ProviderIdentity(
            provider_id="binance-vision",
            provider_type=ProviderType.VENUE_NATIVE_ARCHIVE,
            provider_version="vision-v1",
            default_source="binance-vision",
            acquisition_method=AcquisitionMethod.REST,
            fallback_from=("binance-vision",),
        )
