"""MAINNET alpha decision-chain preflight (read-only, fail-closed).

Additive checks on top of the existing live-path gate (``live_preflight.py``
stays untouched). Every check reads real evidence (profile settings, H1
registry, EvaluationLedger, DecisionLedger) and fails closed when evidence is
missing or degraded. Never writes, never enables anything, never touches execution layer.

Check list mirrors the takeover audit 搂8 P0-H:
  alpha_runtime_ready / alpha_registry_ready / measured_edge_present /
  authority=enhance_active / alpha_ref_present / decision_id_present /
  strategy_id_present / hypothesis_id_present / candidate_rank_present /
  direction_reason_present / sizing_rationale_present /
  data_provenance_present / force_open=false / universe_scan_completed /
  candidate_selection_completed / decision_provenance_completed /
  sizing_provenance_completed / attribution_readiness_completed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.application.live_preflight import PreflightCheck, _check
from sigforge.core.config.settings import load_sigforge_settings


@dataclass(frozen=True)
class AlphaPreflightResult:
    passed: bool
    checks: tuple[PreflightCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": [c.to_dict() for c in self.checks],
        }


def _strategy_source(payload: dict[str, Any]) -> dict[str, Any]:
    return dict(payload.get("strategy_source") or {})


def _alpha_authority(payload: dict[str, Any]) -> dict[str, Any]:
    return dict(_strategy_source(payload).get("alpha_authority") or {})


def _field_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    if isinstance(value, (dict, list)) and not value:
        return False
    return True


def run_alpha_preflight(
    *,
    config_dir: str | Path,
    data_dir: str | Path,
    settings: Any | None = None,
    profile: str | None = None,
) -> AlphaPreflightResult:
    """Run the alpha decision-chain preflight. Pass only when every check
    passes; any missing / unreadable evidence fails closed."""
    checks: list[PreflightCheck] = []
    data_dir = Path(data_dir)

    try:
        settings = settings or load_sigforge_settings(config_dir)
    except Exception as exc:  # noqa: BLE001 - fail-closed on unreadable config
        return AlphaPreflightResult(
            passed=False,
            checks=(
                _check(
                    "alpha_config_load",
                    False,
                    f"{config_dir!r}: {exc}",
                ),
            ),
        )

    checks.append(
        _check(
            "alpha_runtime_ready",
            bool(getattr(settings.alpha, "enabled", False)),
            f"alpha.enabled={getattr(settings.alpha, 'enabled', None)!r}",
        )
    )
    checks.append(
        _check(
            "force_open_false",
            getattr(settings.alpha.ops_gate, "force_open", None) is False,
            f"alpha.ops_gate.force_open="
            f"{getattr(settings.alpha.ops_gate, 'force_open', None)!r}",
        )
    )

    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    registry = None
    if registry_db.exists():
        try:
            from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
                AlphaLifecycleRegistry,
            )

            registry = AlphaLifecycleRegistry(registry_db)
        except Exception as exc:  # noqa: BLE001 - corrupt registry fails closed
            checks.append(
                _check(
                    "alpha_registry_ready",
                    False,
                    f"alpha_registry.db unreadable: {exc}",
                )
            )
    if registry is not None:
        try:
            refs = registry.all_refs()
            live_refs = [r for r in refs if registry.effective_state(r) == "live"]
            checks.append(
                _check(
                    "alpha_registry_ready",
                    bool(live_refs),
                    f"live refs={live_refs}",
                )
            )
        except Exception as exc:  # noqa: BLE001
            checks.append(
                _check(
                    "alpha_registry_ready",
                    False,
                    f"registry read failed: {exc}",
                )
            )
    else:
        checks.append(
            _check(
                "alpha_registry_ready",
                False,
                "no alpha_registry.db for profile (fail-closed)",
            )
        )

    eval_ledger = None
    eval_db = data_dir / "sigforge_evaluation.db"
    if eval_db.exists():
        try:
            from sigforge.layer7_evolution.ledger import EvaluationLedger

            eval_ledger = EvaluationLedger(eval_db)
        except Exception:  # noqa: BLE001
            eval_ledger = None

    dec_ledger = None
    dec_db = data_dir / "sigforge_decision_ledger.db"
    if dec_db.exists():
        try:
            from sigforge.persistence.decision_ledger import DecisionLedger

            dec_ledger = DecisionLedger(dec_db)
        except Exception:  # noqa: BLE001
            dec_ledger = None

    authority_record = None
    if dec_ledger is not None:
        try:
            records = dec_ledger.latest_by_stage("ALPHA_AUTHORITY", limit=1)
            authority_record = records[0] if records else None
        except Exception:  # noqa: BLE001
            authority_record = None

    authority_payload = (
        dict(authority_record.get("payload") or {}) if authority_record else {}
    )
    checks.append(
        _check(
            "authority_enhance_active",
            authority_payload.get("state") == "enhance_active"
            and authority_payload.get("allowed") is True,
            f"latest ALPHA_AUTHORITY state="
            f"{authority_payload.get('state')!r} allowed="
            f"{authority_payload.get('allowed')!r}",
        )
    )

    edge_bps = authority_payload.get("edge_bps")
    checks.append(
        _check(
            "measured_edge_present",
            isinstance(edge_bps, (int, float))
            and not isinstance(edge_bps, bool)
            and float(edge_bps) > 0,
            f"expected_edge_bps={edge_bps!r} (must be a real measured edge)",
        )
    )

    intent_record = None
    if dec_ledger is not None:
        try:
            records = dec_ledger.latest_by_stage("TRADE_INTENT", limit=1)
            intent_record = records[0] if records else None
        except Exception:  # noqa: BLE001
            intent_record = None
    intent_payload = dict(intent_record.get("payload") or {}) if intent_record else {}
    strategy_source = _strategy_source(intent_payload)
    alpha_authority = _alpha_authority(intent_payload)

    checks.append(
        _check(
            "alpha_ref_present",
            _field_present(intent_payload.get("alpha_ref"))
            or _field_present(alpha_authority.get("alpha_ref")),
            f"alpha_ref={intent_payload.get('alpha_ref')!r}",
        )
    )
    checks.append(
        _check(
            "decision_id_present",
            _field_present(strategy_source.get("decision_id")),
            f"decision_id={strategy_source.get('decision_id')!r}",
        )
    )
    checks.append(
        _check(
            "strategy_id_present",
            _field_present(strategy_source.get("strategy_id")),
            f"strategy_id={strategy_source.get('strategy_id')!r}",
        )
    )
    checks.append(
        _check(
            "hypothesis_id_present",
            _field_present(strategy_source.get("hypothesis_id")),
            f"hypothesis_id={strategy_source.get('hypothesis_id')!r}",
        )
    )
    checks.append(
        _check(
            "candidate_rank_present",
            strategy_source.get("candidate_rank") is not None,
            f"candidate_rank={strategy_source.get('candidate_rank')!r}",
        )
    )
    checks.append(
        _check(
            "direction_reason_present",
            _field_present(strategy_source.get("direction_reason")),
            f"direction_reason={strategy_source.get('direction_reason')!r}",
        )
    )
    checks.append(
        _check(
            "sizing_rationale_present",
            _field_present(strategy_source.get("sizing_rationale")),
            f"sizing_rationale={strategy_source.get('sizing_rationale')!r}",
        )
    )
    checks.append(
        _check(
            "data_provenance_present",
            _field_present(
                strategy_source.get("data_provenance")
                or intent_payload.get("data_provenance")
            ),
            "data_provenance missing (fail-closed)",
        )
    )
    checks.append(
        _check(
            "universe_scan_completed",
            _field_present(strategy_source.get("universe_provenance")),
            "universe_provenance missing (fail-closed)",
        )
    )
    checks.append(
        _check(
            "candidate_selection_completed",
            strategy_source.get("candidate_rank") is not None
            and _field_present(strategy_source.get("selection_reason")),
            "candidate_rank/selection_reason missing (fail-closed)",
        )
    )
    checks.append(
        _check(
            "decision_provenance_completed",
            _field_present(strategy_source.get("direction_reason"))
            and _field_present(strategy_source.get("confidence")),
            "direction_reason/confidence missing (fail-closed)",
        )
    )
    checks.append(
        _check(
            "sizing_provenance_completed",
            _field_present(strategy_source.get("sizing_rationale"))
            and isinstance(edge_bps, (int, float))
            and not isinstance(edge_bps, bool)
            and float(edge_bps) > 0,
            "sizing_rationale/edge missing (fail-closed)",
        )
    )

    attribution_ok = False
    if eval_ledger is not None and registry is not None:
        try:
            from sigforge.layer7_evolution.alpha.attribution import (
                build_alpha_attribution,
                evaluate_attribution_coverage,
            )
            from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver

            resolver = AlphaTraceResolver(
                events_provider=(
                    (lambda cid: dec_ledger.get_chain(cid))
                    if dec_ledger is not None
                    else (lambda cid: [])
                )
            )
            records: list[dict] = []
            for kind in ("live_alpha", "paper_alpha"):
                records.extend(eval_ledger.by_kind(kind) or [])
            report = build_alpha_attribution(
                records,
                alpha_refs=set(registry.all_refs()),
                alpha_ref_resolver=resolver.resolve,
            )
            attribution_ok = evaluate_attribution_coverage(report).passed
        except Exception:  # noqa: BLE001 - fail-closed on attribution errors
            attribution_ok = False
    checks.append(
        _check(
            "attribution_readiness_completed",
            attribution_ok,
            "attribution coverage gate not passed (fail-closed)",
        )
    )

    return AlphaPreflightResult(
        passed=all(c.ok for c in checks),
        checks=tuple(checks),
    )
