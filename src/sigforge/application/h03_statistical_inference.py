"""H03 statistical inference producer — Moving Block Bootstrap (VS-02C implementation).

Implements exactly the LOCKED H03 statistical contract
(``data/foundation_runs/vs02b-h03/statistical_contract/statistical_contract.json``):

    inference_family     = MOVING_BLOCK_BOOTSTRAP  (non-circular)
    block_length         = 3  (FIXED_PREDECLARED; never sqrt(n), never adaptive)
    bootstrap_R          = 5000
    seed_discipline      = IDENTITY_DERIVED_DERIVE_EVENT_SEED (P1 derive_event_seed)
    small_sample_correction = NONE  (declared; the n = 13 limitation is recorded)
    ci_construction      = PERCENTILE  (2.5 / 97.5 of the bootstrap mean distribution)
    direction            = LONG and SHORT computed separately (never pooled)

The contract is authoritative: every run parameter is READ from the contract, and
the contract is re-validated (schema + content fingerprint) before any computation.
No second parameter source exists in this module.

Cost handling: the caller supplies GROSS direction-adjusted observation returns in
bps. The contract's ``cost_bps`` (17 bps, CONSERVATIVE_MODEL, never realized
execution cost) is subtracted EXACTLY ONCE inside this module; the artifact records
``cost_applied_count = 1``. The 17 bps is a research model assumption, not a fee.

Producer/validator only: the inference artifact is a NON-IDENTITY artifact. Nothing
here is wired into Qualification, Certification, Candidate, EvidencePackage or the
Claim plane.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from sigforge.application.event_qualification_statistics import derive_event_seed
from sigforge.application.multiplicity_governance import holm_step_down
from sigforge.application.statistical_contract import (
    DEFAULT_CONTRACT_PATH,
    contract_fingerprint,
    load_any_statistical_contract,
    validate_any_statistical_contract,
)
from sigforge.contracts.canonical_serialization import canonical_decimal, canonical_timestamp

DIRECTIONS: tuple[str, str] = ("long", "short")
PRODUCER_REF = "sigforge.application.h03_statistical_inference"
STATISTIC_PRECISION_BPS = "0.000001"
RETURNS_BASIS = "GROSS_DIRECTION_ADJUSTED_BPS"

DEFAULT_INFERENCE_DIR = Path(
    "data/foundation_runs/vs02b-h03/statistical_contract/inference"
)

MULTIPLICITY_ALPHA = "0.05"
MULTIPLICITY_METHOD = "HOLM_BONFERRONI"


class H03InferenceError(RuntimeError):
    """Fail-closed inference error (machine-readable reason)."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stat_text(value: float) -> str:
    """Canonical fixed-point text for a reported statistic (declared precision)."""
    return canonical_decimal(f"{float(value):.6f}", field="statistic")


def _require_direction(direction: str) -> str:
    if direction not in DIRECTIONS:
        raise H03InferenceError(f"H03_INFERENCE_DIRECTION_INVALID:{direction!r}")
    return direction


def _require_returns(gross_returns_bps: Sequence[float]) -> list[float]:
    if isinstance(gross_returns_bps, (str, bytes)) or gross_returns_bps is None:
        raise H03InferenceError("H03_INFERENCE_RETURNS_MALFORMED")
    values: list[float] = []
    for item in gross_returns_bps:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise H03InferenceError("H03_INFERENCE_RETURNS_MALFORMED")
        value = float(item)
        if not math.isfinite(value):
            raise H03InferenceError("H03_INFERENCE_RETURNS_NON_FINITE")
        values.append(value)
    if not values:
        raise H03InferenceError("H03_INFERENCE_RETURNS_EMPTY")
    return values


def contract_parameters(contract: Mapping[str, Any]) -> dict[str, Any]:
    """Read the run parameters from the validated contract (single source)."""
    try:
        return {
            "contract_fingerprint": contract["content_fingerprint"],
            "research_run_id": contract["research_run_id"],
            "research_unit_ref": contract["research_unit_ref"],
            "hypothesis_ref": contract["hypothesis_ref"],
            "dataset_ref": contract["dataset_ref"],
            "evidence_ref": contract["evidence_ref"],
            "observation_semantics": contract["observation_semantics"],
            "observation_unit": contract["observation_unit"],
            "horizon_bars": contract["horizon_bars"],
            "overlap_policy": contract["overlap_policy"],
            "inference_family": contract["inference_family"],
            "block_length": int(contract["block_length"]),
            "block_length_rule": contract["block_length_rule"],
            "bootstrap_R": int(contract["bootstrap_R"]),
            "seed_discipline": contract["seed_discipline"],
            "seed_material_definition": list(contract["seed_material_definition"]),
            "small_sample_correction": contract["small_sample_correction"],
            "ci_construction": contract["ci_construction"],
            "tail_alpha": contract["tail_alpha"],
            "lower_quantile": contract["lower_tail"],
            "upper_quantile": contract["upper_tail"],
            "cost_model": contract["cost_model"],
            "cost_bps": contract["cost_bps"],
        }
    except KeyError as exc:  # pragma: no cover - loader already validates
        raise H03InferenceError(f"H03_INFERENCE_CONTRACT_FIELD_MISSING:{exc}") from exc


def load_locked_contract(path: Path | str = DEFAULT_CONTRACT_PATH) -> dict[str, Any]:
    """Load + validate the locked contract (fingerprint re-verified)."""
    return load_any_statistical_contract(path)


# ---------------------------------------------------------------------------
# Moving Block Bootstrap (non-circular)
# ---------------------------------------------------------------------------


def moving_block_resample_indices(
    n: int, *, block_length: int, rng: np.random.Generator
) -> list[int]:
    """Index array of ONE replicate: contiguous length-L blocks, no wrap-around.

    Start positions are drawn from ``0 .. n - L`` only, so a block can never wrap
    from the end of the series to its beginning (that would be a circular block
    bootstrap, which this contract forbids).
    """
    if n <= 0:
        raise H03InferenceError("H03_INFERENCE_N_INVALID")
    if block_length <= 0 or block_length > n:
        raise H03InferenceError("H03_INFERENCE_BLOCK_LENGTH_INVALID")
    starts_pool = n - block_length + 1
    blocks_needed = math.ceil(n / block_length)
    starts = rng.integers(0, starts_pool, size=blocks_needed)
    indices: list[int] = []
    for start in starts:
        base = int(start)
        indices.extend(range(base, base + block_length))
    return indices[:n]


def moving_block_bootstrap_means(
    values: Sequence[float],
    *,
    block_length: int,
    replicates: int,
    seed: int,
) -> np.ndarray:
    """Bootstrap mean distribution (deterministic given ``seed``)."""
    arr = np.asarray(list(values), dtype=float)
    n = int(arr.shape[0])
    if n == 0:
        raise H03InferenceError("H03_INFERENCE_RETURNS_EMPTY")
    if replicates < 1:
        raise H03InferenceError("H03_INFERENCE_REPLICATES_INVALID")
    rng = np.random.default_rng(seed)
    means = np.empty(replicates, dtype=float)
    for i in range(replicates):
        idx = moving_block_resample_indices(n, block_length=block_length, rng=rng)
        sample = arr[np.asarray(idx, dtype=int)]
        means[i] = float(sample.mean())
    return means


def percentile_interval(
    means: np.ndarray, *, lower_quantile: float, upper_quantile: float
) -> tuple[float, float]:
    """Central percentile interval (numpy default linear interpolation)."""
    if lower_quantile >= upper_quantile:
        raise H03InferenceError("H03_INFERENCE_QUANTILES_INVALID")
    low = float(np.quantile(means, lower_quantile))
    high = float(np.quantile(means, upper_quantile))
    return low, high


def bootstrap_means_fingerprint(means: np.ndarray) -> str:
    """Content fingerprint of the bootstrap mean distribution (value-stable)."""
    return contract_fingerprint(
        {"bootstrap_means_repr": [repr(float(m)) for m in np.asarray(means, dtype=float)]}
    )


# ---------------------------------------------------------------------------
# Seed (P1 derive_event_seed, identity material from the contract)
# ---------------------------------------------------------------------------


def seed_material(params: Mapping[str, Any]) -> list[str]:
    """Build the seed material from the contract's declared definition order."""
    parts: list[str] = []
    for name in params["seed_material_definition"]:
        if name not in params:
            raise H03InferenceError(f"H03_INFERENCE_SEED_MATERIAL_UNKNOWN:{name}")
        parts.append(f"{name}={params[name]}")
    return parts


def derive_h03_seed(params: Mapping[str, Any]) -> tuple[int, list[str]]:
    """Deterministic identity-derived seed (P1) + the material that produced it."""
    parts = seed_material(params)
    return derive_event_seed(*parts), parts


# ---------------------------------------------------------------------------
# Inference artifact
# ---------------------------------------------------------------------------


def run_direction_inference(
    *,
    direction: str,
    gross_returns_bps: Sequence[float],
    returns_provenance: Mapping[str, Any],
    contract: Mapping[str, Any] | None = None,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
    created_at_utc: str | None = None,
) -> dict[str, Any]:
    """Run the contract-bound MBB inference for ONE direction."""
    direction = _require_direction(direction)
    values = _require_returns(gross_returns_bps)
    # validate even when a contract object is supplied by a caller
    locked = validate_any_statistical_contract(
        contract if contract is not None else load_locked_contract(contract_path)
    )
    params = contract_parameters(locked)

    n = len(values)
    if n < params["block_length"]:
        raise H03InferenceError(
            f"H03_INFERENCE_INSUFFICIENT_OBSERVATIONS:{n}<{params['block_length']}"
        )
    if params["inference_family"] != "MOVING_BLOCK_BOOTSTRAP":
        raise H03InferenceError("H03_INFERENCE_FAMILY_UNSUPPORTED")
    if params["ci_construction"] != "PERCENTILE":
        raise H03InferenceError("H03_INFERENCE_CONSTRUCTION_UNSUPPORTED")
    if params["small_sample_correction"] != "NONE":
        raise H03InferenceError("H03_INFERENCE_CORRECTION_UNSUPPORTED")

    cost_bps = float(Decimal(str(params["cost_bps"])))
    net_values = [value - cost_bps for value in values]
    seed, material = derive_h03_seed(params)
    means = moving_block_bootstrap_means(
        net_values,
        block_length=params["block_length"],
        replicates=params["bootstrap_R"],
        seed=seed,
    )
    ci_low, ci_high = percentile_interval(
        means,
        lower_quantile=float(Decimal(str(params["lower_quantile"]))),
        upper_quantile=float(Decimal(str(params["upper_quantile"]))),
    )
    gross_mean = sum(values) / n
    net_mean = sum(net_values) / n
    content: dict[str, Any] = {
        "artifact_kind": "h03-statistical-inference-v1",
        "artifact_version": 1,
        "contract_fingerprint": params["contract_fingerprint"],
        "research_run_id": params["research_run_id"],
        "research_unit_ref": params["research_unit_ref"],
        "hypothesis_ref": params["hypothesis_ref"],
        "dataset_ref": params["dataset_ref"],
        "evidence_ref": params["evidence_ref"],
        "direction": direction,
        "n": n,
        "mean_observed": _stat_text(gross_mean),
        "net_mean_observed": _stat_text(net_mean),
        "returns_basis": RETURNS_BASIS,
        "returns_provenance": dict(returns_provenance),
        "cost_model": params["cost_model"],
        "cost_bps": params["cost_bps"],
        "cost_applied_count": 1,
        "cost_note": (
            "17 bps is a research CONSERVATIVE_MODEL assumption, not realized "
            "execution cost; applied exactly once to GROSS input."
        ),
        "observation_semantics": params["observation_semantics"],
        "observation_unit": params["observation_unit"],
        "horizon_bars": params["horizon_bars"],
        "overlap_policy": params["overlap_policy"],
        "inference_family": params["inference_family"],
        "block_length": params["block_length"],
        "block_length_rule": params["block_length_rule"],
        "bootstrap_R": params["bootstrap_R"],
        "seed": seed,
        "seed_discipline": params["seed_discipline"],
        "seed_material_definition": params["seed_material_definition"],
        "seed_material_reference": material,
        "ci_construction": params["ci_construction"],
        "tail_alpha": params["tail_alpha"],
        "lower_quantile": params["lower_quantile"],
        "upper_quantile": params["upper_quantile"],
        "ci_low": _stat_text(ci_low),
        "ci_high": _stat_text(ci_high),
        "bootstrap_means_fingerprint": bootstrap_means_fingerprint(means),
        "statistic_precision_bps": STATISTIC_PRECISION_BPS,
        "small_sample_correction": params["small_sample_correction"],
        "small_sample_limitation": True,
        "small_sample_note": (
            "small_sample_correction = NONE is a declared contract choice; it does "
            "NOT establish asymptotic validity at n = 13. The small-sample "
            "limitation is recorded provenance, not a correction."
        ),
        "producer": PRODUCER_REF,
        "created_at_utc": canonical_timestamp(
            created_at_utc or _utc_now(), field="created_at_utc"
        ),
    }
    artifact = dict(content)
    artifact["content_fingerprint"] = contract_fingerprint(content)
    return validate_inference_artifact(artifact, contract=locked)


INFERENCE_FIELDS: tuple[str, ...] = tuple(
    sorted(
        [
            "artifact_kind",
            "artifact_version",
            "contract_fingerprint",
            "research_run_id",
            "research_unit_ref",
            "hypothesis_ref",
            "dataset_ref",
            "evidence_ref",
            "direction",
            "n",
            "mean_observed",
            "net_mean_observed",
            "returns_basis",
            "returns_provenance",
            "cost_model",
            "cost_bps",
            "cost_applied_count",
            "cost_note",
            "observation_semantics",
            "observation_unit",
            "horizon_bars",
            "overlap_policy",
            "inference_family",
            "block_length",
            "block_length_rule",
            "bootstrap_R",
            "seed",
            "seed_discipline",
            "seed_material_definition",
            "seed_material_reference",
            "ci_construction",
            "tail_alpha",
            "lower_quantile",
            "upper_quantile",
            "ci_low",
            "ci_high",
            "bootstrap_means_fingerprint",
            "statistic_precision_bps",
            "small_sample_correction",
            "small_sample_limitation",
            "small_sample_note",
            "producer",
            "created_at_utc",
        ]
    )
)


def validate_inference_artifact(
    artifact: Mapping[str, Any],
    *,
    contract: Mapping[str, Any] | None = None,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
) -> dict[str, Any]:
    """Validate an inference artifact against the locked contract (fail-closed)."""
    if not isinstance(artifact, Mapping):
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_MALFORMED")
    payload = dict(artifact)
    given = payload.pop("content_fingerprint", None)
    if not isinstance(given, str) or not given:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_FINGERPRINT_MISSING")
    provided, expected = set(payload), set(INFERENCE_FIELDS)
    unknown, missing = sorted(provided - expected), sorted(expected - provided)
    if unknown:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_UNKNOWN_KEY:" + ",".join(unknown))
    if missing:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_FIELD_MISSING:" + ",".join(missing))

    locked = validate_any_statistical_contract(
        contract if contract is not None else load_locked_contract(contract_path)
    )
    params = contract_parameters(locked)
    if payload["contract_fingerprint"] != params["contract_fingerprint"]:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_CONTRACT_FINGERPRINT_MISMATCH")
    for field in (
        "research_run_id",
        "research_unit_ref",
        "hypothesis_ref",
        "dataset_ref",
        "evidence_ref",
        "observation_semantics",
        "observation_unit",
        "horizon_bars",
        "overlap_policy",
        "inference_family",
        "block_length",
        "block_length_rule",
        "bootstrap_R",
        "seed_discipline",
        "seed_material_definition",
        "small_sample_correction",
        "ci_construction",
        "tail_alpha",
        "lower_quantile",
        "upper_quantile",
        "cost_model",
        "cost_bps",
    ):
        if payload[field] != params[field]:
            raise H03InferenceError(f"H03_INFERENCE_ARTIFACT_CONTRACT_MISMATCH:{field}")
    _require_direction(str(payload["direction"]))
    if not isinstance(payload["n"], int) or payload["n"] < params["block_length"]:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_N_INVALID")
    if payload["cost_applied_count"] != 1:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_COST_APPLIED_COUNT_INVALID")
    if payload["returns_basis"] != RETURNS_BASIS:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_RETURNS_BASIS_INVALID")
    if float(Decimal(payload["ci_low"])) > float(Decimal(payload["ci_high"])):
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_CI_INVERTED")
    canonical_timestamp(payload["created_at_utc"], field="created_at_utc")
    if contract_fingerprint(payload) != given:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_FINGERPRINT_MISMATCH")
    return {**payload, "content_fingerprint": given}


def persist_inference_artifact(
    artifact: Mapping[str, Any],
    *,
    path: Path | str,
    contract_path: Path | str = DEFAULT_CONTRACT_PATH,
) -> str:
    """Persist with overwrite protection (CREATED / IDEMPOTENT / WRITE_CONFLICT)."""
    validated = validate_inference_artifact(artifact, contract_path=contract_path)
    target = Path(path)
    if target.exists():
        existing = load_inference_artifact(target, contract_path=contract_path)
        if existing == validated:
            return "IDEMPOTENT"
        raise H03InferenceError(
            "H03_INFERENCE_ARTIFACT_WRITE_CONFLICT:"
            f"existing={existing['content_fingerprint']}:"
            f"incoming={validated['content_fingerprint']}"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(validated, sort_keys=True, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return "CREATED"


def load_inference_artifact(
    path: Path | str, *, contract_path: Path | str = DEFAULT_CONTRACT_PATH
) -> dict[str, Any]:
    """Read + re-verify a persisted inference artifact."""
    target = Path(path)
    if not target.is_file():
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_MISSING")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError, OSError) as exc:
        raise H03InferenceError("H03_INFERENCE_ARTIFACT_UNREADABLE") from exc
    return validate_inference_artifact(payload, contract_path=contract_path)


def inference_artifact_path(direction: str, *, directory: Path | str = DEFAULT_INFERENCE_DIR) -> Path:
    """Canonical artifact path for one direction."""
    return Path(directory) / f"{_require_direction(direction)}.json"


# ---------------------------------------------------------------------------
# Multiplicity (mechanism only: m = 2 Holm-Bonferroni on supplied p-values)
# ---------------------------------------------------------------------------


def holm_rejections(p_values: Sequence[float], *, alpha: float = 0.05) -> list[bool]:
    """Holm step-down over m = 2 (reuses the existing pure primitive)."""
    values = [float(p) for p in p_values]
    if len(values) != 2:
        raise H03InferenceError(f"H03_INFERENCE_MULTIPLICITY_M_INVALID:{len(values)}")
    for value in values:
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise H03InferenceError("H03_INFERENCE_P_VALUE_INVALID")
    return holm_step_down(values, alpha=alpha)


def build_multiplicity_calculation(
    *, p_values: Mapping[str, float], created_at_utc: str | None = None
) -> dict[str, Any]:
    """m = 2 Holm-Bonferroni calculation record (NOT a Certification verdict).

    The p-value derivation is NOT defined by the locked contract and is therefore
    not implemented here: the caller supplies the two p-values and this function
    records the correction that the contract's multiplicity declaration requires.
    """
    if set(p_values) != set(DIRECTIONS):
        raise H03InferenceError("H03_INFERENCE_MULTIPLICITY_DIRECTIONS_INVALID")
    ordered = [float(p_values[d]) for d in DIRECTIONS]
    rejections = holm_rejections(ordered, alpha=float(MULTIPLICITY_ALPHA))
    content = {
        "artifact_kind": "h03-multiplicity-calculation-v1",
        "governing_plane": "CLAIM_PLANE",
        "m": 2,
        "method": MULTIPLICITY_METHOD,
        "alpha": MULTIPLICITY_ALPHA,
        "holm_thresholds": [_stat_text(0.025), _stat_text(0.05)],
        "directions": list(DIRECTIONS),
        "p_values": [_stat_text(value) for value in ordered],
        "rejections": rejections,
        "is_certification_verdict": False,
        "note": (
            "Holm-Bonferroni over m = 2 in the CLAIM_PLANE family. This is a "
            "multiplicity calculation record only; it is never a Certification "
            "verdict and it does not consume or replace the C1 percentile interval."
        ),
        "producer": PRODUCER_REF,
        "created_at_utc": canonical_timestamp(
            created_at_utc or _utc_now(), field="created_at_utc"
        ),
    }
    record = dict(content)
    record["content_fingerprint"] = contract_fingerprint(content)
    return record
