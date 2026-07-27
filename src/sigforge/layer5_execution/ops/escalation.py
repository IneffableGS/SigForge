from __future__ import annotations

from dataclasses import dataclass, field

_OPS_SOURCE = "auto:ops"


@dataclass(frozen=True)
class OpsEscalationResult:
    actions: list = field(default_factory=list)

    def to_report(self) -> list:
        return list(self.actions)


def ops_escalate(
    *,
    reason: str,
    kill_switch,
    emergency_flatten=None,
    flatten: bool = False,
) -> OpsEscalationResult:
    """The ONLY ops-plane caller of Kill/Flatten.

    Mirrors risk/actions.py and protector_escalation.py: requests Safety via the
    auto:ops source (skips confirm), never raises out, always returns a report.
    """
    actions: list[dict] = []
    if kill_switch is None:
        return OpsEscalationResult(actions=actions)

    try:
        kill_switch.trigger(reason=reason, source=_OPS_SOURCE)
        ok = True
    except Exception:  # noqa: BLE001
        ok = False
    actions.append({"action": "kill", "ok": ok, "source": _OPS_SOURCE})

    if flatten and emergency_flatten is not None:
        try:
            emergency_flatten.request(reason=reason, source=_OPS_SOURCE)
            fok = True
        except Exception:  # noqa: BLE001
            fok = False
        actions.append({"action": "flatten", "ok": fok, "source": _OPS_SOURCE})

    return OpsEscalationResult(actions=actions)
