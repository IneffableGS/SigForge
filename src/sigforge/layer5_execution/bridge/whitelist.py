from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp
    from sigforge.layer2_factor.schema import FactorRow


_OPEN_INTENT_TYPES = frozenset({"open_long", "open_short", "add"})


@dataclass
class WhitelistEntry:
    symbol: str
    pair: str
    composite_score: float | None = None


@dataclass
class WhitelistSnapshot:
    updated_at: str
    profile: str
    timeframe: str
    max_positions: int
    entries: list[WhitelistEntry]

    @property
    def symbols(self) -> list[str]:
        return [e.symbol for e in self.entries]

    def to_dict(self) -> dict[str, Any]:
        return {
            "updated_at": self.updated_at,
            "profile": self.profile,
            "timeframe": self.timeframe,
            "max_positions": self.max_positions,
            "symbols": [
                {
                    "symbol": e.symbol,
                    "pair": e.pair,
                    "composite_score": e.composite_score,
                }
                for e in self.entries
            ],
        }


def symbol_to_ft_pair(symbol: str, *, market_type: str = "swap") -> str:
    if market_type == "spot":
        return symbol
    if ":" in symbol:
        return symbol
    base, quote = symbol.split("/", 1)
    return f"{base}/{quote}:{quote}"


def whitelist_path(app: SigForgeApp) -> Path:
    rel = app.settings.execution.freqtrade.whitelist_path
    p = Path(rel)
    if p.is_absolute():
        return p
    return app.data_dir / rel


def load_whitelist(path: str | Path) -> WhitelistSnapshot | None:
    p = Path(path)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    entries = [
        WhitelistEntry(
            symbol=str(row["symbol"]),
            pair=str(row.get("pair") or symbol_to_ft_pair(str(row["symbol"]))),
            composite_score=row.get("composite_score"),
        )
        for row in data.get("symbols") or []
    ]
    return WhitelistSnapshot(
        updated_at=str(data.get("updated_at") or ""),
        profile=str(data.get("profile") or ""),
        timeframe=str(data.get("timeframe") or ""),
        max_positions=int(data.get("max_positions") or len(entries)),
        entries=entries,
    )


def save_whitelist(path: str | Path, snapshot: WhitelistSnapshot) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def build_whitelist_snapshot(
    rows: list[FactorRow],
    *,
    profile: str,
    timeframe: str,
    max_positions: int,
    market_type: str = "swap",
) -> WhitelistSnapshot:
    top = rows[:max_positions]
    now = datetime.now(timezone.utc).isoformat()
    entries = [
        WhitelistEntry(
            symbol=row.symbol,
            pair=symbol_to_ft_pair(row.symbol, market_type=market_type),
            composite_score=row.composite_score,
        )
        for row in top
    ]
    return WhitelistSnapshot(
        updated_at=now,
        profile=profile,
        timeframe=timeframe,
        max_positions=max_positions,
        entries=entries,
    )


def resolve_max_positions(app: SigForgeApp, *, override: int | None = None) -> int:
    if override is not None and override > 0:
        return override
    ft = app.settings.execution.freqtrade
    if ft.max_open_trades is not None and ft.max_open_trades > 0:
        return ft.max_open_trades
    cfg_path = Path(ft.config_path)
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            val = int(cfg.get("max_open_trades") or 3)
            if val > 0:
                return val
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    return 3


def sync_whitelist_from_rows(
    app: SigForgeApp,
    rows: list[FactorRow],
    *,
    profile: str,
    timeframe: str,
    max_positions: int | None = None,
) -> WhitelistSnapshot:
    limit = resolve_max_positions(app, override=max_positions)
    market_type = app.settings.universe.market_type
    snapshot = build_whitelist_snapshot(
        rows,
        profile=profile,
        timeframe=timeframe,
        max_positions=limit,
        market_type=market_type,
    )
    save_whitelist(whitelist_path(app), snapshot)
    return snapshot


def sync_freqtrade_config_pairs(
    app: SigForgeApp,
    snapshot: WhitelistSnapshot,
    *,
    config_path: str | Path | None = None,
) -> Path:
    cfg_path = Path(config_path or app.settings.execution.freqtrade.config_path)
    pairs = [e.pair for e in snapshot.entries]
    if not pairs:
        raise ValueError("whitelist is empty; refusing to patch freqtrade config")
    if not cfg_path.exists():
        raise FileNotFoundError(f"freqtrade config not found: {cfg_path}")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    exchange = cfg.setdefault("exchange", {})
    exchange["pair_whitelist"] = pairs
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8")
    return cfg_path


def is_symbol_whitelisted(
    symbol: str,
    snapshot: WhitelistSnapshot | None,
    *,
    enabled: bool,
) -> bool:
    if not enabled or snapshot is None or not snapshot.entries:
        return True
    allowed = {e.symbol for e in snapshot.entries}
    return symbol in allowed


def intent_allowed_by_whitelist(
    intent_type: str,
    symbol: str,
    snapshot: WhitelistSnapshot | None,
    *,
    enabled: bool,
) -> bool:
    if intent_type not in _OPEN_INTENT_TYPES:
        return True
    return is_symbol_whitelisted(symbol, snapshot, enabled=enabled)


def load_app_whitelist(app: SigForgeApp) -> WhitelistSnapshot | None:
    if not app.settings.execution.freqtrade.whitelist_enabled:
        return None
    return load_whitelist(whitelist_path(app))
