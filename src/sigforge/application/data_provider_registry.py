"""Declared data-layer providers (C-L1-05). Reference data only -- no behaviour change.

The registry names the providers SigForge actually uses and states, per
provider, whether it substitutes another one. The research adapters
(``book_ticker_providers``) deliberately have NO fallback: a missing Tardis key or a
missing self-collected file fails closed. The two operational fallbacks
(binance-vision, gate.io) are declared here so provenance can name them instead
of silently continuing as the primary provider.
"""

from __future__ import annotations

from sigforge.contracts.data_provider_identity import (
    AcquisitionMethod,
    ProviderIdentity,
    ProviderType,
)

TARDIS_PROVIDER_ID = "tardis.dev"
BINANCE_WS_PROVIDER_ID = "binance-ws"
BINANCE_OFFICIAL_PROVIDER_ID = "binance-official"
BINANCE_REST_PROVIDER_ID = "binance-rest-fapi"
BINANCE_VISION_PROVIDER_ID = "binance-vision"
GATE_PROVIDER_ID = "gate.io"

#: Source strings already written by the repository (collector / adapters /
#: operational REST sources); used to resolve a source tag back to a provider.
SOURCE_TAG_ALIASES: dict[str, str] = {
    "binance": BINANCE_REST_PROVIDER_ID,
    "gate": GATE_PROVIDER_ID,
}

_KNOWN: tuple[ProviderIdentity, ...] = (
    ProviderIdentity(
        provider_id=TARDIS_PROVIDER_ID,
        provider_type=ProviderType.VENDOR_MIRROR,
        provider_version="adapter-v1",
        default_source="tardis:binance-futures:book_ticker",
        acquisition_method=AcquisitionMethod.VENDOR_CSV,
        notes="paid vendor mirror of Binance USDS-M book_ticker; no fallback",
    ),
    ProviderIdentity(
        provider_id=BINANCE_WS_PROVIDER_ID,
        provider_type=ProviderType.VENUE_SELF_COLLECTED,
        provider_version="0.1.0",
        default_source="binance-ws:binance-usds-m-futures:book_ticker",
        acquisition_method=AcquisitionMethod.WS_SELF,
        notes="keyless WORM self-collection; no fallback, no synthetic history",
    ),
    ProviderIdentity(
        provider_id=BINANCE_OFFICIAL_PROVIDER_ID,
        provider_type=ProviderType.VENUE_NATIVE_ARCHIVE,
        provider_version="adapter-v1",
        default_source="binance-official:binance-usds-m-futures:book_ticker",
        acquisition_method=AcquisitionMethod.OFFICIAL_ARCHIVE,
        notes="data.binance.vision archive; no fallback",
    ),
    ProviderIdentity(
        provider_id=BINANCE_REST_PROVIDER_ID,
        provider_type=ProviderType.VENUE_REST,
        provider_version="fapi-v1",
        default_source="binance",
        acquisition_method=AcquisitionMethod.REST,
        notes="primary operational REST source (fapi / api.binance.com)",
    ),
    ProviderIdentity(
        provider_id=BINANCE_VISION_PROVIDER_ID,
        provider_type=ProviderType.VENUE_NATIVE_ARCHIVE,
        provider_version="vision-v1",
        default_source="binance-vision",
        acquisition_method=AcquisitionMethod.REST,
        fallback_from=(BINANCE_REST_PROVIDER_ID,),
        notes="public market-data mirror used when api.binance.com returns 451",
    ),
    ProviderIdentity(
        provider_id=GATE_PROVIDER_ID,
        provider_type=ProviderType.THIRD_PARTY,
        provider_version="v4",
        default_source="gate",
        acquisition_method=AcquisitionMethod.REST,
        fallback_from=(BINANCE_REST_PROVIDER_ID,),
        notes="third-party fallback for funding history",
    ),
)

_BY_ID: dict[str, ProviderIdentity] = {p.provider_id: p for p in _KNOWN}


def all_providers() -> tuple[ProviderIdentity, ...]:
    return _KNOWN


def provider_identity(provider_id: str) -> ProviderIdentity:
    """Fail-closed lookup: an undeclared provider has no identity."""
    try:
        return _BY_ID[str(provider_id)]
    except KeyError as exc:
        raise KeyError(f"UNDECLARED_PROVIDER:{provider_id}") from exc


def identity_for_source_tag(source_tag: str) -> ProviderIdentity | None:
    """Resolve an existing source string to its declared provider (None if unknown)."""
    tag = str(source_tag)
    if tag in SOURCE_TAG_ALIASES:
        return _BY_ID[SOURCE_TAG_ALIASES[tag]]
    for provider in _KNOWN:
        if provider.default_source == tag:
            return provider
    return None


def substituting_providers() -> tuple[ProviderIdentity, ...]:
    """Providers declared as substituting another provider (must be recorded)."""
    return tuple(p for p in _KNOWN if p.is_substituting)


__all__ = [
    "BINANCE_OFFICIAL_PROVIDER_ID",
    "BINANCE_REST_PROVIDER_ID",
    "BINANCE_VISION_PROVIDER_ID",
    "BINANCE_WS_PROVIDER_ID",
    "GATE_PROVIDER_ID",
    "SOURCE_TAG_ALIASES",
    "TARDIS_PROVIDER_ID",
    "all_providers",
    "identity_for_source_tag",
    "provider_identity",
    "substituting_providers",
]
