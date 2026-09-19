"""HG-13 canonical serialization / identity substrate — adversarial tests (C2).

These tests attack the canonicalization rules themselves: numeric
representation, non-finite and float rejection, timestamp/timezone handling,
Unicode normalization, ordering, enum/bool/null/empty-array handling, and
determinism. A failure here means identities are not reproducible, which is a
run-level integrity failure (BLOCK) for any HG-13 consumer.
"""

from __future__ import annotations

import enum
from decimal import Decimal, ROUND_HALF_EVEN

import pytest

from sigforge.contracts.canonical_serialization import (
    IDENTITY_DECIMAL_PRECISION,
    IDENTITY_DECIMAL_ROUNDING,
    MAX_SIGNIFICANT_DIGITS,
    CanonicalizationError,
    canonical_decimal,
    canonical_enum_value,
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_json,
    canonical_text,
    canonical_timestamp,
    fingerprint,
    is_hex64,
    sha256_hex,
)


class _Colour(enum.Enum):
    ENTRY = "ENTRY"
    exit = "exit"


# ---------------------------------------------------------------------------
# decimal canonicalization
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.5000", "1.5"),
        ("1.0", "1"),
        ("0.000001", "0.000001"),
        ("1E+2", "100"),
        ("1E-7", "0.0000001"),
        ("-0.0", "0"),
        ("0E-8", "0"),
        ("-2.50", "-2.5"),
        ("0.100000000000000000", "0.1"),
    ],
)
def test_canonical_decimal_is_fixed_point_without_scientific_notation(
    raw: str, expected: str
) -> None:
    assert canonical_decimal(Decimal(raw)) == expected
    assert canonical_decimal(raw) == expected  # decimal strings are accepted too


def test_canonical_decimal_normalizes_negative_zero() -> None:
    assert canonical_decimal(Decimal("-0.0")) == "0"
    assert canonical_decimal(Decimal("-0")) == "0"
    assert canonical_decimal(Decimal("0")) == "0"


def test_canonical_decimal_significant_digit_ceiling() -> None:
    assert canonical_decimal("1.23456789012345678")  # 18 significant digits
    with pytest.raises(CanonicalizationError) as exc:
        canonical_decimal("1.234567890123456789")  # 19 significant digits
    assert exc.value.reason == "TOO_MANY_SIGNIFICANT_DIGITS"
    assert MAX_SIGNIFICANT_DIGITS == 18


def test_decimal_context_is_frozen() -> None:
    assert IDENTITY_DECIMAL_PRECISION == 28
    assert IDENTITY_DECIMAL_ROUNDING == ROUND_HALF_EVEN


@pytest.mark.parametrize("bad", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_non_finite_decimal_is_rejected(bad: Decimal) -> None:
    with pytest.raises(CanonicalizationError) as exc:
        canonical_decimal(bad)
    assert exc.value.reason == "NON_FINITE_DECIMAL"


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf", "Infinity", "NaN"])
def test_non_finite_decimal_strings_are_rejected(bad: str) -> None:
    with pytest.raises(CanonicalizationError):
        canonical_decimal(bad)


def test_float_is_rejected_for_identity_numerics() -> None:
    with pytest.raises(CanonicalizationError) as exc:
        canonical_decimal(0.1)
    assert exc.value.reason == "FLOAT_NOT_ALLOWED_IN_IDENTITY"


def test_bool_is_not_a_decimal() -> None:
    with pytest.raises(CanonicalizationError) as exc:
        canonical_decimal(True)
    assert exc.value.reason == "BOOL_IS_NOT_DECIMAL"


def test_int_is_accepted_as_exact_decimal() -> None:
    assert canonical_decimal(42) == "42"
    assert canonical_decimal(-7) == "-7"


@pytest.mark.parametrize("bad", ["", "   ", "abc", "1.2.3"])
def test_invalid_decimal_strings_are_rejected(bad: str) -> None:
    with pytest.raises(CanonicalizationError):
        canonical_decimal(bad)


# ---------------------------------------------------------------------------
# timestamps
# ---------------------------------------------------------------------------


def test_timestamp_is_utc_microsecond_z() -> None:
    assert canonical_timestamp("2026-01-01T00:00:00Z") == "2026-01-01T00:00:00.000000Z"
    assert (
        canonical_timestamp("2026-01-01T00:00:00.5+00:00")
        == "2026-01-01T00:00:00.500000Z"
    )


def test_timestamp_offsets_are_converted_to_utc() -> None:
    assert (
        canonical_timestamp("2026-01-01T08:00:00+08:00") == "2026-01-01T00:00:00.000000Z"
    )


def test_naive_timestamp_is_rejected() -> None:
    with pytest.raises(CanonicalizationError) as exc:
        canonical_timestamp("2026-01-01T00:00:00")
    assert exc.value.reason == "NAIVE_TIMESTAMP"


@pytest.mark.parametrize("bad", ["", "   ", "not-a-timestamp", "2026-13-01T00:00:00Z"])
def test_invalid_timestamps_are_rejected(bad: str) -> None:
    with pytest.raises(CanonicalizationError):
        canonical_timestamp(bad)


# ---------------------------------------------------------------------------
# Unicode / identifiers / enums
# ---------------------------------------------------------------------------


def test_text_is_nfc_normalized() -> None:
    assert canonical_text("e\u0301") == "\u00e9"
    assert canonical_text("e\u0301") == canonical_text("\u00e9")


def test_identifier_requires_non_empty_text() -> None:
    with pytest.raises(CanonicalizationError):
        canonical_identifier("")
    with pytest.raises(CanonicalizationError):
        canonical_identifier("   ")


def test_identifier_tuple_is_sorted_and_deduplicated_by_rejection() -> None:
    assert canonical_identifier_tuple(["b", "a"]) == ("a", "b")
    with pytest.raises(CanonicalizationError) as exc:
        canonical_identifier_tuple(["a", "a"])
    assert exc.value.reason == "DUPLICATE_IDENTIFIER_IN_ARRAY"
    with pytest.raises(CanonicalizationError):
        canonical_identifier_tuple([])
    assert canonical_identifier_tuple([], allow_empty=True) == ()


def test_enum_serializes_its_value_not_its_name_or_ordinal() -> None:
    assert canonical_enum_value(_Colour.ENTRY) == "ENTRY"
    assert canonical_enum_value(_Colour.exit) == "exit"
    assert canonical_enum_value("PLAIN") == "PLAIN"
    with pytest.raises(CanonicalizationError):
        canonical_enum_value(1)


# ---------------------------------------------------------------------------
# canonical JSON payload rules
# ---------------------------------------------------------------------------


def test_canonical_json_is_key_order_and_whitespace_independent() -> None:
    left = {"b": 1, "a": {"y": [1, 2], "x": "v"}}
    right = {"a": {"x": "v", "y": [1, 2]}, "b": 1}
    assert canonical_json(left) == canonical_json(right)
    assert fingerprint(left) == fingerprint(right)


def test_canonical_json_preserves_null_and_empty_array_keys() -> None:
    payload = {"a": None, "b": [], "c": 0, "d": False}
    text = canonical_json(payload)
    assert text == '{"a":null,"b":[],"c":0,"d":false}'


def test_canonical_json_rejects_float_and_decimal() -> None:
    with pytest.raises(CanonicalizationError) as exc:
        canonical_json({"x": 1.5})
    assert exc.value.reason == "FLOAT_NOT_ALLOWED_IN_IDENTITY"
    with pytest.raises(CanonicalizationError) as exc2:
        canonical_json({"x": Decimal("1.5")})
    assert exc2.value.reason == "DECIMAL_MUST_BE_STRINGIFIED"


def test_canonical_json_rejects_nested_float() -> None:
    with pytest.raises(CanonicalizationError):
        canonical_json({"a": [{"b": [1, 2, 3.0]}]})


def test_canonical_json_rejects_unsupported_types_and_non_string_keys() -> None:
    with pytest.raises(CanonicalizationError):
        canonical_json({"x": b"bytes"})
    with pytest.raises(CanonicalizationError):
        canonical_json({"x": {1, 2}})
    with pytest.raises(CanonicalizationError) as exc:
        canonical_json({1: "x"})  # type: ignore[dict-item]
    assert exc.value.reason == "NON_STRING_DICT_KEY"
    with pytest.raises(CanonicalizationError) as exc2:
        canonical_json(["not", "a", "dict"])  # type: ignore[arg-type]
    assert exc2.value.reason == "PAYLOAD_NOT_A_DICT"


def test_canonical_json_normalizes_nfc_text_values_and_keys() -> None:
    composed = canonical_json({"s": "\u00e9"})
    decomposed = canonical_json({"s": "e\u0301"})
    assert composed == decomposed
    assert canonical_json({"\u00e9": 1}) == canonical_json({"e\u0301": 1})
    assert fingerprint({"s": "e\u0301"}) == fingerprint({"s": "\u00e9"})


def test_canonical_json_rejects_nfc_key_collision() -> None:
    """Two keys that normalize to the same NFC form must never silently merge."""
    with pytest.raises(CanonicalizationError) as exc:
        canonical_json({"\u00e9": 1, "e\u0301": 2})
    assert exc.value.reason == "DICT_KEY_COLLISION_AFTER_NFC"


def test_float_and_int_are_distinct_in_payloads() -> None:
    assert canonical_json({"x": 1}) == '{"x":1}'
    assert canonical_json({"x": True}) == '{"x":true}'


# ---------------------------------------------------------------------------
# fingerprint determinism / self-exclusion
# ---------------------------------------------------------------------------


def test_fingerprint_is_deterministic_and_sha256_shaped() -> None:
    payload = {"a": 1, "b": "two"}
    assert fingerprint(payload) == fingerprint({"b": "two", "a": 1})
    assert is_hex64(fingerprint(payload))
    assert fingerprint(payload) == sha256_hex(canonical_json(payload))


def test_identity_input_change_changes_fingerprint() -> None:
    base = {"a": 1, "b": "two"}
    assert fingerprint(base) != fingerprint({"a": 2, "b": "two"})
    assert fingerprint(base) != fingerprint({"a": 1, "b": "three"})
    assert fingerprint(base) != fingerprint({"a": 1, "b": "two", "c": 0})


def test_self_exclusion_payload_is_stable() -> None:
    """An identity payload that excludes its own id must be re-derivable."""
    inputs = {"run_kind": "RESEARCH_DECLARATION", "research_unit_ref": "U"}
    first = fingerprint(inputs)
    payload_with_id = dict(inputs, research_run_id=first)
    assert fingerprint(payload_with_id) != first  # including the id would change it
    assert fingerprint(inputs) == first  # recomputing from inputs is stable
