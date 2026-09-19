"""HG-13 canonical serialization + hashing substrate (Human Gate APPROVED).

This module is the single canonicalization substrate for every HG-13 identity
(``lifecycle_identity`` / ``economic_sample_id`` / ``event_id`` /
``dataset_identity_fingerprint`` / ``mapping_fingerprint`` / ``sequence_id`` /
``research_run_id`` / ``run_fingerprint``).

Frozen rules (HG-13 Contract A8 / section 15):

* JSON · ``sort_keys=True`` · ``separators=(",", ":")`` · ``ensure_ascii=False``
  · UTF-8 · SHA-256
* identity-bearing numeric fields are ``Decimal``; canonical form is fixed-point,
  no scientific notation, trailing zeros removed, max 18 significant digits,
  context precision 28, ``ROUND_HALF_EVEN``, ``-0`` normalized to ``0``
* ``NaN`` / ``Infinity`` are prohibited anywhere in an identity payload
* ``float`` is REJECTED in identity payloads (callers must pass ``Decimal`` /
  ``int`` / decimal strings through :func:`canonical_decimal`)
* timestamps are UTC, fixed microsecond precision, ``Z`` suffix
* Unicode text is NFC-normalized
* dict keys are strings; arrays are normalized deterministically by the caller

Any violation raises :class:`CanonicalizationError`. Callers MUST map that to
``BLOCK`` (run-level integrity failure), never to FAIL / EXCLUDE / INVALID.

This module deliberately does NOT touch any evidence / certification contract:
no ``measurement_source`` value, no ``evidence_fingerprint``, no threshold.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime, timezone
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from typing import Any

CANONICAL_SERIALIZATION_VERSION = "hg13-canonical-v1"

IDENTITY_DECIMAL_PRECISION = 28
IDENTITY_DECIMAL_ROUNDING = ROUND_HALF_EVEN
MAX_SIGNIFICANT_DIGITS = 18

_IDENTITY_DECIMAL_CONTEXT = Context(
    prec=IDENTITY_DECIMAL_PRECISION,
    rounding=IDENTITY_DECIMAL_ROUNDING,
)

_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%f"


class CanonicalizationError(ValueError):
    """Identity-bearing value cannot be canonicalized.

    Callers MUST treat this as a ``BLOCK`` (run-level integrity failure).
    """

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}:{detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# scalars
# ---------------------------------------------------------------------------


def canonical_decimal(value: Decimal | int | str, *, field: str = "") -> str:
    """Canonical fixed-point decimal string for an identity-bearing field."""
    if isinstance(value, bool):
        raise CanonicalizationError("BOOL_IS_NOT_DECIMAL", field)
    if isinstance(value, float):
        raise CanonicalizationError("FLOAT_NOT_ALLOWED_IN_IDENTITY", field)
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise CanonicalizationError("EMPTY_DECIMAL", field)
        try:
            number = Decimal(text)
        except InvalidOperation as exc:
            raise CanonicalizationError("INVALID_DECIMAL", field) from exc
    else:
        raise CanonicalizationError(
            "UNSUPPORTED_DECIMAL_TYPE", f"{field}:{type(value).__name__}"
        )
    if not number.is_finite():
        raise CanonicalizationError("NON_FINITE_DECIMAL", field)

    with localcontext(_IDENTITY_DECIMAL_CONTEXT):
        number = +number  # apply precision + rounding

    if number == 0:
        return "0"

    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    significant = text.lstrip("-").replace(".", "").lstrip("0")
    if len(significant) > MAX_SIGNIFICANT_DIGITS:
        raise CanonicalizationError("TOO_MANY_SIGNIFICANT_DIGITS", field)
    return text


def canonical_timestamp(value: str, *, field: str = "") -> str:
    """UTC ISO-8601 with fixed microsecond precision and a ``Z`` suffix."""
    if not isinstance(value, str) or not value.strip():
        raise CanonicalizationError("EMPTY_TIMESTAMP", field)
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CanonicalizationError("INVALID_TIMESTAMP", field) from exc
    if parsed.tzinfo is None:
        raise CanonicalizationError("NAIVE_TIMESTAMP", field)
    return parsed.astimezone(timezone.utc).strftime(_TIMESTAMP_FORMAT) + "Z"


def canonical_text(value: str, *, field: str = "") -> str:
    """NFC-normalized identity text (no implicit case/whitespace folding)."""
    if not isinstance(value, str):
        raise CanonicalizationError("NOT_TEXT", field)
    return unicodedata.normalize("NFC", value)


def canonical_identifier(value: str, *, field: str = "") -> str:
    """Non-empty NFC identifier (used for ids, refs, symbols, enums)."""
    text = canonical_text(value, field=field)
    if not text.strip():
        raise CanonicalizationError("EMPTY_IDENTIFIER", field)
    return text


def canonical_enum_value(value: Any, *, field: str = "") -> str:
    """Enum -> its string value (never its ordinal/index)."""
    raw = getattr(value, "value", value)
    if not isinstance(raw, str):
        raise CanonicalizationError("ENUM_VALUE_NOT_TEXT", field)
    return canonical_identifier(raw, field=field)


def canonical_identifier_tuple(
    values: Any, *, field: str = "", allow_empty: bool = False
) -> tuple[str, ...]:
    """Normalize an identifier array: NFC, sorted ascending, duplicates rejected.

    Deterministic array normalization is part of the frozen contract: the same
    logical set must never hash differently because of input ordering.
    """
    if isinstance(values, (str, bytes)) or values is None:
        raise CanonicalizationError("NOT_AN_ARRAY", field)
    items = [canonical_identifier(v, field=field) for v in values]
    if not items and not allow_empty:
        raise CanonicalizationError("EMPTY_IDENTIFIER_ARRAY", field)
    if len(set(items)) != len(items):
        raise CanonicalizationError("DUPLICATE_IDENTIFIER_IN_ARRAY", field)
    return tuple(sorted(items))


# ---------------------------------------------------------------------------
# payload -> canonical JSON -> SHA-256
# ---------------------------------------------------------------------------


def canonicalize_payload(node: Any, path: str = "$") -> Any:
    """Return a canonically-normalized deep copy of an identity payload.

    Enforces the frozen payload rules and applies Unicode NFC to every string
    (values *and* dict keys), so two semantically identical spellings can never
    hash differently. Rejects ``float`` / ``Decimal`` (callers must use
    :func:`canonical_decimal`) and any non-JSON node type.
    """
    if node is None or isinstance(node, bool):
        return node
    if isinstance(node, str):
        return unicodedata.normalize("NFC", node)
    if isinstance(node, int):
        return node
    if isinstance(node, float):
        raise CanonicalizationError(
            "FLOAT_NOT_ALLOWED_IN_IDENTITY", f"{path}:use canonical_decimal()"
        )
    if isinstance(node, Decimal):
        raise CanonicalizationError(
            "DECIMAL_MUST_BE_STRINGIFIED", f"{path}:use canonical_decimal()"
        )
    if isinstance(node, dict):
        out: dict[str, Any] = {}
        for key, value in node.items():
            if not isinstance(key, str):
                raise CanonicalizationError("NON_STRING_DICT_KEY", f"{path}")
            normalized = unicodedata.normalize("NFC", key)
            if normalized in out:
                raise CanonicalizationError(
                    "DICT_KEY_COLLISION_AFTER_NFC", f"{path}.{normalized}"
                )
            out[normalized] = canonicalize_payload(value, f"{path}.{normalized}")
        return out
    if isinstance(node, (list, tuple)):
        return [
            canonicalize_payload(value, f"{path}[{index}]")
            for index, value in enumerate(node)
        ]
    raise CanonicalizationError("UNSUPPORTED_PAYLOAD_TYPE", f"{path}:{type(node).__name__}")


def canonical_json(payload: dict[str, Any]) -> str:
    """Deterministic canonical JSON (sorted keys, tight separators, UTF-8)."""
    if not isinstance(payload, dict):
        raise CanonicalizationError("PAYLOAD_NOT_A_DICT", type(payload).__name__)
    normalized = canonicalize_payload(payload, "$")
    return json.dumps(
        normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprint(payload: dict[str, Any]) -> str:
    """SHA-256 over the canonical JSON of an identity payload."""
    return sha256_hex(canonical_json(payload))


def is_hex64(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        c in "0123456789abcdef" for c in value
    )


def coerce(fn: Any, value: Any, *, field: str = "") -> Any:
    """Run a canonicalizer, converting :class:`CanonicalizationError` to ValueError.

    Model-layer convenience only: pydantic validators must fail with
    ``ValueError``. The underlying reason code is preserved in the message so a
    downstream builder can still map the cause to ``BLOCK``.
    """
    try:
        return fn(value, field=field)
    except CanonicalizationError as exc:
        raise ValueError(str(exc)) from exc
