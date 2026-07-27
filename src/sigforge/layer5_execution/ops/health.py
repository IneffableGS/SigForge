from __future__ import annotations

from dataclasses import dataclass, field

_DEFAULT_THRESHOLDS = {
    "heartbeat_warn_sec": 45.0,
    "heartbeat_critical_sec": 120.0,
    "api_failure_critical": 5,
}

_BLOCK_OPEN_STATES = frozenset({"halted", "emergency", "reducing"})


@dataclass(frozen=True)
class OpsCheck:
    name: str
    ok: bool
    severity: str  # "info" | "warn" | "critical"
    detail: str = ""


@dataclass(frozen=True)
class OpsHealthReport:
    ok: bool
    score: str  # "healthy" | "degraded" | "critical"
    block_open: bool
    checks: list = field(default_factory=list)

    def to_report(self) -> dict:
        return {
            "ok": self.ok,
            "score": self.score,
            "block_open": self.block_open,
            "checks": [
                {
                    "name": c.name,
                    "ok": c.ok,
                    "severity": c.severity,
                    "detail": c.detail,
                }
                for c in self.checks
            ],
        }


class OpsHealth:
    """Execution-plane operational health scorer (advisory to opens; never HALTs)."""

    def evaluate(
        self,
        *,
        truth_verified,
        safety_state: str,
        heartbeat_age_sec,
        api_failure_count: int,
        last_order_age_sec=None,
        thresholds: dict | None = None,
    ) -> OpsHealthReport:
        thr = dict(_DEFAULT_THRESHOLDS)
        if thresholds:
            thr.update(thresholds)

        checks: list[OpsCheck] = []

        # Truth
        if truth_verified is True:
            checks.append(OpsCheck("truth", True, "info", "execution truth verified"))
        else:
            checks.append(
                OpsCheck("truth", False, "critical", "execution truth not verified")
            )

        # Safety state (informational; drives block_open, not a failure by itself)
        state = (safety_state or "").strip().lower()
        safe_ok = state == "normal"
        checks.append(
            OpsCheck(
                "safety",
                True,
                "info" if safe_ok else "warn",
                f"safety state = {state or 'unknown'}",
            )
        )

        # Heartbeat age
        if heartbeat_age_sec is not None:
            crit = float(thr["heartbeat_critical_sec"])
            warn = float(thr["heartbeat_warn_sec"])
            age = float(heartbeat_age_sec)
            if age >= crit:
                checks.append(
                    OpsCheck("heartbeat", False, "critical", f"heartbeat stale {age:.0f}s")
                )
            elif age >= warn:
                checks.append(
                    OpsCheck("heartbeat", True, "warn", f"heartbeat aging {age:.0f}s")
                )
            else:
                checks.append(OpsCheck("heartbeat", True, "info", f"heartbeat {age:.0f}s"))

        # API failure count
        api_crit = int(thr["api_failure_critical"])
        n = int(api_failure_count)
        if n >= api_crit:
            checks.append(
                OpsCheck("api_failures", False, "critical", f"api failures {n}")
            )
        else:
            checks.append(OpsCheck("api_failures", True, "info", f"api failures {n}"))

        # Optional stale-order (None-safe; no source => skip)
        if last_order_age_sec is not None and thr.get("order_stale_warn_sec"):
            oage = float(last_order_age_sec)
            if oage >= float(thr["order_stale_warn_sec"]):
                checks.append(
                    OpsCheck("order_stale", True, "warn", f"last order {oage:.0f}s ago")
                )

        has_critical = any((not c.ok) and c.severity == "critical" for c in checks)
        has_warn = any(c.severity == "warn" for c in checks)
        if has_critical:
            score = "critical"
        elif has_warn:
            score = "degraded"
        else:
            score = "healthy"

        block_open = has_critical or state in _BLOCK_OPEN_STATES
        return OpsHealthReport(
            ok=(score == "healthy"),
            score=score,
            block_open=block_open,
            checks=checks,
        )
