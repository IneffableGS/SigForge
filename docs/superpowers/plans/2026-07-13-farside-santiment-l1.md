# Farside ETF + Santiment L1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add CLI-synced Farside ETF flows (BTC/ETH/SOL/HYPE) and Santiment Free metrics (onchain + social) as disk-cached L1 inputs with lag-aware downweighting — no hot-path scraping.

**Architecture:** Two admin sync CLIs write JSON under `data/`; `EtfFlowSource` and new Santiment sources only read cache during analyze. CryptoQuant remains primary netflow; Santiment with `lag_days>0` is evidence-only with L4 confidence discount.

**Tech Stack:** Python 3.11+, httpx, html.parser / BeautifulSoup if already available else stdlib `html.parser`, GraphQL over httpx, pytest, existing DataHub / FreeOnChainStack / SocialStack.

**Spec:** `docs/superpowers/specs/2026-07-13-farside-santiment-l1-design.md`

---

## File map

| File | Responsibility |
|------|----------------|
| `src/sigforge/layer1_data/sources/etf_flow.py` | Extend: file/dir load, stale, symbol→asset; keep HTTP |
| `src/sigforge/layer1_data/sources/farside_etf.py` | Create: HTML parse + sync write (no analyze import of scrape) |
| `src/sigforge/layer1_data/sources/santiment/client.py` | Create: GraphQL getMetric helper |
| `src/sigforge/layer1_data/sources/santiment/sync.py` | Create: write `data/santiment/{slug}/{metric}.json` |
| `src/sigforge/layer1_data/sources/santiment/onchain.py` | Create: read cache → ONCHAIN fields |
| `src/sigforge/layer1_data/sources/santiment/social.py` | Create: read cache → SOCIAL fields |
| `src/sigforge/layer1_data/sources/santiment/lag.py` | Create: `lag_days`, confidence discount |
| `src/sigforge/layer1_data/sources/onchain/merge.py` | Modify: merge Santiment parts; CQ priority; lag gate |
| `src/sigforge/layer1_data/sources/social_stack.py` | Modify: merge Santiment social |
| `src/sigforge/layer1_data/sources/registry.py` | Modify: wire sources; `data_providers_status` |
| `src/sigforge/layer4_decision/agents/analysts.py` | Modify: OnChainAgent (+ social if needed) apply lag discount |
| `src/sigforge/core/config/settings.py` | Modify: `EtfFlowSettings` dir/max_age; `SantimentSettings`; ProviderEnv |
| `src/sigforge/cli/admin.py` | Modify: `etf-sync-farside`, `santiment-sync` |
| `src/sigforge/application/secrets_status.py` | Modify: `SANTIMENT_API_KEY` resolver |
| `config/sigforge.yaml` | Modify: etf_flow.dir / santiment block |
| `config/integrations.yaml` | Modify: SANTIMENT_API_KEY secret entry |
| `.env.example` | Modify: SANTIMENT_API_KEY= |
| `docs/ops/l1-crypto-data-providers.md` | Modify: Farside + Santiment ops |
| `tests/fixtures/farside_btc_sample.html` | Create: truncated real-shaped table |
| `tests/test_farside_etf.py` | Create |
| `tests/test_etf_flow_source.py` | Modify: file provider tests |
| `tests/test_santiment_*.py` | Create: lag, sync, onchain/social merge |
| `tests/test_onchain_agent_lag.py` or extend analysts tests | Create/Modify |

---

### Task 1: Farside HTML parser (TDD)

**Files:**
- Create: `tests/fixtures/farside_btc_sample.html`
- Create: `tests/test_farside_etf.py`
- Create: `src/sigforge/layer1_data/sources/farside_etf.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_farside_etf.py
from pathlib import Path
from sigforge.layer1_data.sources.farside_etf import parse_farside_html, latest_complete_total_usd

FIXTURE = Path(__file__).parent / "fixtures" / "farside_btc_sample.html"

def test_parse_skips_dash_row_and_returns_prior_total():
    html = FIXTURE.read_text(encoding="utf-8")
    rows = parse_farside_html(html)
    # fixture: last data row is dashes / incomplete; prior complete Total = 90.4
    as_of, total_m = latest_complete_total_usd(rows)
    assert as_of == "2026-07-10"
    assert total_m == 90.4

def test_millions_to_usd():
    assert abs(90.4 * 1_000_000 - 90_400_000.0) < 1e-6
```

Fixture HTML: minimal table with header tickers, one complete row `10 Jul 2026` Total `90.4`, one incomplete row `13 Jul 2026` with `-` cells.

- [ ] **Step 2: Run test — expect FAIL**

```powershell
.venv\Scripts\pytest.exe tests/test_farside_etf.py -v
```

Expected: import/error not found.

- [ ] **Step 3: Implement parser**

```python
# farside_etf.py — key API
ASSET_URLS = {
    "btc": "https://farside.co.uk/btc/",
    "eth": "https://farside.co.uk/eth/",
    "sol": "https://farside.co.uk/sol/",
    "hype": "https://farside.co.uk/hyperliquid/",  # verify on first sync; allow override
}

def parse_farside_html(html: str) -> list[dict]:
    """Return rows: {as_of: 'YYYY-MM-DD', total_usd_millions: float|None, complete: bool}."""
    ...

def latest_complete_total_usd(rows: list[dict]) -> tuple[str, float]:
    """Raise ValueError if no complete row."""
    ...

def build_etf_payload(*, asset: str, as_of: str, total_usd_millions: float, lead_ticker: str = "") -> dict:
    return {
        "etf_flow_24h_usd": float(total_usd_millions) * 1_000_000.0,
        "as_of": as_of,
        "unit_source": "usd_millions",
        "source": "farside",
        "asset": asset,
        "synced_at": ...,  # utc iso
        "lead_ticker": lead_ticker,
        "total_usd_millions": float(total_usd_millions),
    }
```

Prefer stdlib `html.parser` or `html.parser` via BeautifulSoup only if already a dependency; do not add heavy deps.

- [ ] **Step 4: Run tests — expect PASS**

```powershell
.venv\Scripts\pytest.exe tests/test_farside_etf.py -v
```

- [ ] **Step 5: Commit**

```powershell
git add tests/fixtures/farside_btc_sample.html tests/test_farside_etf.py src/sigforge/layer1_data/sources/farside_etf.py
git commit -m "feat(l1): parse Farside ETF HTML tables"
```

---

### Task 2: Farside sync write (last-good) + unit test

**Files:**
- Modify: `src/sigforge/layer1_data/sources/farside_etf.py`
- Modify: `tests/test_farside_etf.py`

- [ ] **Step 1: Failing test for atomic write / no overwrite on failure**

```python
def test_sync_asset_writes_json(tmp_path, monkeypatch):
    html = FIXTURE.read_text(encoding="utf-8")
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.farside_etf.fetch_farside_html",
        lambda asset: html,
    )
    out = sync_farside_asset("btc", out_dir=tmp_path)
    path = tmp_path / "btc.json"
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["etf_flow_24h_usd"] == 90_400_000.0
    assert data["asset"] == "btc"

def test_sync_failure_keeps_last_good(tmp_path, monkeypatch):
    good = {"etf_flow_24h_usd": 1.0, "as_of": "2026-01-01", "asset": "btc", "source": "farside"}
    (tmp_path / "btc.json").write_text(json.dumps(good), encoding="utf-8")
    def boom(asset):
        raise RuntimeError("network")
    monkeypatch.setattr("sigforge.layer1_data.sources.farside_etf.fetch_farside_html", boom)
    with pytest.raises(RuntimeError):
        sync_farside_asset("btc", out_dir=tmp_path)
    assert json.loads((tmp_path / "btc.json").read_text())["etf_flow_24h_usd"] == 1.0
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Implement `fetch_farside_html` (httpx) + `sync_farside_asset` + `sync_farside_all`**

Write via temp file + `replace` only after successful parse. `sync_farside_all(assets, out_dir) -> dict` summarizing ok/fail per asset (partial success allowed for CLI exit code policy: any failure → exit 1 but write successes).

- [ ] **Step 4: PASS + Commit**

```powershell
git commit -m "feat(l1): Farside ETF sync write with last-good retention"
```

---

### Task 3: EtfFlowSource file provider + settings

**Files:**
- Modify: `src/sigforge/core/config/settings.py` (`EtfFlowSettings`)
- Modify: `src/sigforge/layer1_data/sources/etf_flow.py`
- Modify: `tests/test_etf_flow_source.py`
- Modify: `src/sigforge/layer1_data/sources/registry.py` (construct source with dir)
- Modify: `src/sigforge/layer1_data/sources/derivatives_stack.py` if ctor changes

- [ ] **Step 1: Failing tests**

```python
@pytest.mark.asyncio
async def test_etf_flow_reads_local_file(tmp_path):
    (tmp_path / "btc.json").write_text(
        json.dumps({
            "etf_flow_24h_usd": 5_000_000.0,
            "as_of": "2026-07-10",
            "source": "farside",
            "asset": "btc",
        }),
        encoding="utf-8",
    )
    src = EtfFlowSource(enabled=True, provider="auto", dir_path=str(tmp_path), max_age_days=30)
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["etf_flow_24h_usd"] == 5_000_000.0
    assert result["status"] == "available"

@pytest.mark.asyncio
async def test_etf_flow_stale_is_degraded(tmp_path):
    (tmp_path / "btc.json").write_text(
        json.dumps({
            "etf_flow_24h_usd": 5_000_000.0,
            "as_of": "2020-01-01",
            "source": "farside",
            "asset": "btc",
        }),
        encoding="utf-8",
    )
    src = EtfFlowSource(enabled=True, provider="auto", dir_path=str(tmp_path), max_age_days=3)
    result = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["etf_flow_24h_usd"] == 5_000_000.0
    assert result["status"] == "degraded"
    assert result.get("reason") == "stale"
```

- [ ] **Step 2: Run — FAIL**

- [ ] **Step 3: Extend settings + source**

```python
class EtfFlowSettings(BaseModel):
    enabled: bool = True
    provider: Literal["auto", "http", "disabled", "farside_file"] = "auto"
    url: str = ""
    api_key: str = ""
    api_key_header: str = "x-soso-api-key"
    dir: str = "etf_flow"          # relative to data_dir
    max_age_days: int = Field(default=3, ge=1, le=30)
```

`EtfFlowSource.__init__`: add `dir_path: str = ""`, `max_age_days: int = 3`.

`fetch` order for `auto`:
1. If `dir_path` and mapped file exists → load file (apply stale)
2. Else if `url` → existing HTTP path
3. Else → degraded `no_url`

Symbol map helper:

```python
def symbol_to_etf_asset(symbol: str) -> str | None:
    base = symbol.split(":")[0].split("/")[0].upper()
    return {"BTC": "btc", "ETH": "eth", "SOL": "sol", "HYPE": "hype"}.get(base)
```

Update `data_providers_status` etf row: `configured` if url **or** dir has any `*.json`.

- [ ] **Step 4: PASS + Commit**

```powershell
git commit -m "feat(l1): EtfFlowSource reads Farside cache files"
```

---

### Task 4: CLI `etf-sync-farside` + yaml + ops note

**Files:**
- Modify: `src/sigforge/cli/admin.py`
- Modify: `config/sigforge.yaml`
- Modify: `docs/ops/l1-crypto-data-providers.md`
- Optional: `scripts/p0_cron_etf_farside.ps1` (thin wrapper)

- [ ] **Step 1: Register CLI**

```python
etf_sync = _add("etf-sync-farside", help="Scrape Farside ETF tables → data/etf_flow/*.json")
etf_sync.add_argument("--asset", choices=["btc", "eth", "sol", "hype", "all"], default="all")
etf_sync.add_argument("--json", action="store_true")
```

Dispatch → `cmd_etf_sync_farside`: resolve `data_dir / settings.data_providers.etf_flow.dir`, call `sync_farside_all`, print summary, return 0 iff all requested assets ok.

- [ ] **Step 2: Update yaml**

```yaml
  etf_flow:
    enabled: true
    provider: auto
    dir: etf_flow
    max_age_days: 3
    url: ""
```

- [ ] **Step 3: Ops doc paragraph** — schedule daily sync after US market close; map HYPE; units millions→USD.

- [ ] **Step 4: Manual smoke (optional network)**

```powershell
.venv\Scripts\sig-forge.exe admin etf-sync-farside --json
```

- [ ] **Step 5: Commit**

```powershell
git commit -m "feat(cli): admin etf-sync-farside and etf_flow file config"
```

---

### Task 5: Santiment lag helpers (TDD)

**Files:**
- Create: `src/sigforge/layer1_data/sources/santiment/__init__.py`
- Create: `src/sigforge/layer1_data/sources/santiment/lag.py`
- Create: `tests/test_santiment_lag.py`

- [ ] **Step 1: Failing tests**

```python
from datetime import date
from sigforge.layer1_data.sources.santiment.lag import compute_lag_days, lag_confidence_multiplier

def test_compute_lag_days():
    assert compute_lag_days(date(2026, 6, 13), today=date(2026, 7, 13)) == 30

def test_lag_confidence_multiplier():
    assert lag_confidence_multiplier(0, floor=0.25) == 1.0
    assert lag_confidence_multiplier(30, floor=0.25) == max(0.25, 1 - 30 / 60)
    assert lag_confidence_multiplier(100, floor=0.25) == 0.25
```

- [ ] **Step 2–4: Implement, PASS, Commit**

```powershell
git commit -m "feat(l1): Santiment lag_days and confidence discount helpers"
```

---

### Task 6: Santiment GraphQL client + sync write

**Files:**
- Create: `src/sigforge/layer1_data/sources/santiment/client.py`
- Create: `src/sigforge/layer1_data/sources/santiment/sync.py`
- Create: `tests/test_santiment_sync.py`
- Modify: `settings.py` — `SantimentSettings` under `data_providers`
- Modify: `ProviderEnvSettings` — `santiment_api_key`
- Modify: `.env.example`, `config/integrations.yaml`, `secrets_status.py`

- [ ] **Step 1: Failing test with mocked httpx**

```python
@pytest.mark.asyncio
async def test_sync_metric_writes_cache(tmp_path, monkeypatch):
    async def fake_get_metric(metric, slug, **kwargs):
        return [{"datetime": "2026-06-13T00:00:00Z", "value": 42.0}]
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.santiment.sync.fetch_metric_timeseries",
        fake_get_metric,
    )
    path = await sync_santiment_metric(
        slug="bitcoin",
        metric="exchange_inflow",
        cache_dir=tmp_path,
        api_key="test",
        today=date(2026, 7, 13),
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["value"] == 42.0
    assert data["lag_days"] == 30
    assert data["as_of"].startswith("2026-06-13")
```

- [ ] **Step 2: Implement client**

```python
# POST https://api.santiment.net/graphql
# Authorization: Apikey <key>  (confirm header from Santiment docs during impl)
QUERY = """
query($metric: String!, $slug: String!, $from: DateTime!, $to: DateTime!, $interval: interval!) {
  getMetric(metric: $metric) {
    timeseriesDataJson(slug: $slug, from: $from, to: $to, interval: $interval)
  }
}
"""
```

Parse `timeseriesDataJson` (may be JSON string); take last point as `as_of`/`value`. On empty → raise. Write last-good policy same as Farside.

Settings:

```python
class SantimentSettings(BaseModel):
    enabled: bool = True
    cache_dir: str = "santiment"
    slugs: list[str] = Field(default_factory=lambda: ["bitcoin", "ethereum", "solana"])
    metrics: list[str] = Field(default_factory=lambda: [
        "exchange_inflow",
        "exchange_outflow",
        "whale_transaction_volume_100k_usd_to_inf",
        "social_volume_total",
    ])
    max_lag_days_for_primary: int = 0
    lag_confidence_floor: float = 0.25
```

- [ ] **Step 3: Wire secrets** — `SANTIMENT_API_KEY`, resolver `provider.santiment_api_key` or `env.SANTIMENT_API_KEY`.

- [ ] **Step 4: PASS + Commit**

```powershell
git commit -m "feat(l1): Santiment GraphQL sync to disk cache"
```

---

### Task 7: Santiment onchain/social readers + merge

**Files:**
- Create: `src/sigforge/layer1_data/sources/santiment/onchain.py`
- Create: `src/sigforge/layer1_data/sources/santiment/social.py`
- Modify: `onchain/merge.py` + `build_free_onchain_stack`
- Modify: `social_stack.py`
- Modify: `registry.py`
- Create: `tests/test_santiment_sources.py`

- [ ] **Step 1: Failing merge tests**

```python
def test_merge_cq_beats_santiment_netflow():
    merged = merge_onchain([
        {"exchange_netflow_proxy": 10.0, "source": "cryptoquant_onchain", "status": "available"},
        {
            "santiment_exchange_inflow": 5.0,
            "santiment_exchange_outflow": 8.0,
            "exchange_netflow_proxy": 3.0,
            "lag_days": 0,
            "source": "santiment_onchain",
            "status": "available",
        },
    ])
    assert merged["exchange_netflow_proxy"] == 10.0
    assert merged.get("netflow_quality") != "santiment"  # CQ wins

def test_lagged_santiment_does_not_set_primary_netflow_quality():
    # when only Santiment present with lag_days=30
    ...
    assert merged.get("netflow_quality") != "santiment"
    assert merged.get("santiment_exchange_inflow") is not None
```

- [ ] **Step 2: Implement readers**

Symbol→slug: `BTC→bitcoin`, `ETH→ethereum`, `SOL→solana` (HYPE skip if no slug).

Onchain fetch reads inflow/outflow/whale files; sets `lag_days` to max of loaded metrics; if `lag_days > max_lag_days_for_primary`, do **not** set `exchange_netflow_proxy` from Santiment (still set `santiment_*` fields).

Social fetch reads `social_volume_total` → `santiment_social_volume`.

SocialStack: after panic, merge santiment fields if provided (inject optional `SantimentSocialSource` into stack ctor).

- [ ] **Step 3: Registry** — if `santiment.enabled`, pass cache_dir under data_dir into stack builders.

- [ ] **Step 4: PASS + Commit**

```powershell
git commit -m "feat(l1): wire Santiment cache into onchain and social stacks"
```

---

### Task 8: L4 lag confidence discount

**Files:**
- Modify: `src/sigforge/layer4_decision/agents/analysts.py` (`OnChainAgent`; optional social consumer)
- Create: `tests/test_onchain_agent_santiment_lag.py`

- [ ] **Step 1: Failing test**

```python
def test_onchain_agent_discounts_confidence_when_lagged():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[...minimal...],
        onchain={
            "santiment_exchange_inflow": 1.0,
            "lag_days": 30,
            "status": "degraded",
            "source": "santiment_onchain",
        },
    )
    report = OnChainAgent().analyze(snap)
    # With lag, confidence should be lower than identical payload with lag_days=0
    ...
```

- [ ] **Step 2: Implement** — after computing confidence, if `oc.get("lag_days", 0) > 0`, multiply by `lag_confidence_multiplier(lag_days, floor=settings_or_0.25)`. Put floor constant matching settings default; prefer reading from app settings if agent has access, else default 0.25 in agent.

- [ ] **Step 3: PASS + Commit**

```powershell
git commit -m "feat(l4): downweight onchain confidence when Santiment data is lagged"
```

---

### Task 9: CLI `santiment-sync` + doctor status + yaml

**Files:**
- Modify: `cli/admin.py`
- Modify: `config/sigforge.yaml`
- Modify: `registry.data_providers_status`
- Modify: `docs/ops/l1-crypto-data-providers.md`
- Modify: design spec status → 实现中/已实现 when done

- [ ] **Step 1: CLI**

```python
san = _add("santiment-sync", help="Pull Santiment metrics → data/santiment cache")
san.add_argument("--slug", default=None)
san.add_argument("--json", action="store_true")
```

Require key; exit 1 if missing. Sync configured slugs×metrics; partial failures summarized.

- [ ] **Step 2: yaml santiment block** (as in spec §4)

- [ ] **Step 3: doctor status** — `santiment: {enabled, configured: bool(key), cache_files: N}`

- [ ] **Step 4: Commit**

```powershell
git commit -m "feat(cli): admin santiment-sync and provider status"
```

---

### Task 10: End-to-end verification

- [ ] **Step 1: Unit suite**

```powershell
.venv\Scripts\pytest.exe tests/test_farside_etf.py tests/test_etf_flow_source.py tests/test_santiment_lag.py tests/test_santiment_sync.py tests/test_santiment_sources.py tests/test_onchain_agent_santiment_lag.py -q
```

Expected: all pass.

- [ ] **Step 2: Optional live sync** (needs network + key)

```powershell
.venv\Scripts\sig-forge.exe admin etf-sync-farside --json
.venv\Scripts\sig-forge.exe admin santiment-sync --json
.venv\Scripts\sig-forge.exe admin doctor --secrets
```

- [ ] **Step 3: Update spec status to 已实现**; commit docs

```powershell
git commit -m "docs: mark Farside+Santiment L1 design implemented"
```

---

## Spec coverage checklist

| Spec requirement | Task |
|------------------|------|
| Farside CLI sync BTC/ETH/SOL/HYPE | 1–4 |
| Local JSON ×1e6 USD | 1–2 |
| EtfFlowSource file + stale | 3 |
| last-good on scrape fail | 2 |
| Santiment CLI sync | 6, 9 |
| Cache JSON + lag_days | 5–6 |
| ONCHAIN/SOCIAL merge, CQ priority | 7 |
| lag not primary netflow | 7 |
| L4 confidence discount | 8 |
| secrets / integrations / .env.example | 6 |
| ops docs | 4, 9 |
| No hot-path scrape/API | 3, 7 (read-only) |

## Placeholder / consistency self-check

- No TBD steps; APIs named consistently (`sync_farside_asset`, `lag_confidence_multiplier`, `max_lag_days_for_primary`).
- Hyperliquid URL verified at first live sync; override map allowed in `ASSET_URLS`.
- Santiment auth header confirmed against live docs during Task 6 (Apikey vs Bearer).
