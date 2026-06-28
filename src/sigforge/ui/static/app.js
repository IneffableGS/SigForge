(() => {
  const state = {
    symbol: "BTC/USDT",
    timeframe: "1h",
    timeframes: ["1m", "5m", "15m", "1h", "4h", "1d"],
    debounceMs: 2000,
    debounceTimer: null,
    chart: null,
    series: null,
    listMode: "watchlist",
    universeStats: null,
    view: "chart",
    factorProfile: "universe_momentum",
    selectedFactor: null,
  };

  const el = (id) => document.getElementById(id);

  async function api(path, options = {}) {
    const resp = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!resp.ok) {
      const detail = await resp.json().catch(() => ({}));
      throw new Error(detail.detail?.error || detail.error || resp.statusText);
    }
    if (resp.headers.get("content-type")?.includes("application/json")) {
      return resp.json();
    }
    return resp.text();
  }

  function setStatus(text) {
    el("status").textContent = text;
  }

  function renderTimeframeTabs() {
    const container = el("tf-tabs");
    container.innerHTML = "";
    state.timeframes.forEach((tf) => {
      const btn = document.createElement("button");
      btn.textContent = tf;
      btn.className = tf === state.timeframe ? "active" : "";
      btn.onclick = () => selectTimeframe(tf);
      container.appendChild(btn);
    });
  }

  async function loadSymbolList(search = "") {
    const mode = state.listMode;
    const q = search.trim();
    const path = `/universe/symbols?mode=${encodeURIComponent(mode)}&limit=80&search=${encodeURIComponent(q)}`;
    const data = await api(path);
    window._symbols = data.symbols || [];
    renderSymbolList(window._symbols);
    if (el("universe-stats") && data.total != null) {
      el("universe-stats").textContent = `${data.total} 币 · ${mode}`;
    }
  }

  async function loadUniverseStats() {
    try {
      const stats = await api("/universe/stats");
      state.universeStats = stats;
      if (el("universe-stats") && stats.after_filters != null) {
        el("universe-stats").textContent = `全市场 ${stats.after_filters} 币`;
      }
    } catch {
      /* optional */
    }
  }

  function setupViewTabs() {
    const container = el("view-tabs");
    if (!container) return;
    container.querySelectorAll("button").forEach((btn) => {
      btn.onclick = () => {
        const view = btn.getAttribute("data-view") || "chart";
        state.view = view;
        container.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        el("chart-view").hidden = view !== "chart";
        el("factor-view").hidden = view !== "factor";
        if (view === "factor") {
          loadFactorLab().catch((err) => {
            el("factor-status").textContent = String(err.message || err);
          });
        }
      };
    });
  }

  function fmtNum(v, digits = 4) {
    if (v == null || Number.isNaN(v)) return "—";
    return Number(v).toFixed(digits);
  }

  function topFactorSnippet(factors) {
    if (!factors || typeof factors !== "object") return "—";
    const entries = Object.entries(factors)
      .filter(([k]) => k !== "composite_score")
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
      .slice(0, 3);
    return entries.map(([k, v]) => `${k}:${fmtNum(v, 3)}`).join(" · ") || "—";
  }

  function renderQuintileChart(quintiles) {
    const box = el("factor-quintile-chart");
    if (!box || !quintiles) return;
    const vals = [1, 2, 3, 4, 5].map((q) => quintiles[`q${q}_mean`]);
    const numeric = vals.filter((v) => v != null && !Number.isNaN(v));
    const maxAbs = Math.max(...numeric.map((v) => Math.abs(v)), 1e-6);
    box.innerHTML = vals
      .map((v, i) => {
        const q = i + 1;
        const h = v == null ? 4 : Math.max(4, (Math.abs(v) / maxAbs) * 90);
        const sign = v != null && v < 0 ? "negative" : "";
        return `<div class="quintile-bar-wrap">
          <div class="quintile-bar ${sign}" style="height:${h}px" title="${fmtNum(v, 4)}"></div>
          <label>Q${q}</label>
        </div>`;
      })
      .join("");
  }

  function renderSpreadSeries(points) {
    const box = el("factor-spread-series");
    if (!box) return;
    if (!points?.length) {
      box.innerHTML = "<p class=\"muted\">五分位 spread 时序样本不足</p>";
      return;
    }
    const maxAbs = Math.max(...points.map((p) => Math.abs(p.long_short_spread || 0)), 1e-6);
    box.innerHTML = points
      .map((p) => {
        const v = p.long_short_spread || 0;
        const h = Math.max(2, (Math.abs(v) / maxAbs) * 70);
        const color = v >= 0 ? "#6366f1" : "#ef4444";
        return `<div class="spread-bar" style="height:${h}px;background:${color}" title="${p.ts}: ${fmtNum(v, 4)}"></div>`;
      })
      .join("");
  }

  function renderICHeatmap(heatmap) {
    const wrap = el("factor-heatmap-wrap");
    if (!wrap || !heatmap?.factor_ids?.length) {
      if (wrap) wrap.innerHTML = "<p class=\"muted\">IC 热力图样本不足</p>";
      return;
    }
    const ts = heatmap.timestamps || [];
    const showTs = ts.slice(-12);
    const start = Math.max(0, ts.length - showTs.length);
    const headers = showTs.map((t) => t.slice(5, 16));
    const rows = (heatmap.factor_ids || []).map((fid, fi) => {
      const vals = (heatmap.values[fi] || []).slice(start);
      const cells = vals
        .map((v) => {
          if (v == null) return "<td class=\"muted\">—</td>";
          const intensity = Math.min(1, Math.abs(v));
          const bg = v >= 0 ? `rgba(34,197,94,${intensity})` : `rgba(239,68,68,${intensity})`;
          return `<td class="heatmap-cell" style="background:${bg}">${fmtNum(v, 2)}</td>`;
        })
        .join("");
      return `<tr><th>${fid}</th>${cells}</tr>`;
    });
    wrap.innerHTML = `<table class="factor-table heatmap-table"><thead><tr><th>factor</th>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
  }

  async function loadFactorReport(factorId) {
    const profile = el("factor-profile")?.value || state.factorProfile;
    state.selectedFactor = factorId;
    const qs = new URLSearchParams({
      factor_id: factorId,
      horizon: "4h",
      window: "30d",
    });
    const report = await api(`/factor/report?${qs}`);
    const qSeries = await api(
      `/factor/quintile-series?factor_id=${encodeURIComponent(factorId)}&horizon=4h&window=30d`,
    );
    const section = el("factor-detail-section");
    const title = el("factor-detail-title");
    const metrics = el("factor-detail-metrics");
    const note = el("factor-detail-note");
    if (!section || !metrics) return;
    section.hidden = false;
    if (title) title.textContent = factorId;
    const ic = report.ic || {};
    const q = report.quintiles || {};
    const d = report.decay || {};
    metrics.innerHTML = `
      <div class="factor-metric"><span>IC mean</span>${fmtNum(ic.ic_mean)}</div>
      <div class="factor-metric"><span>IC IR</span>${fmtNum(ic.ic_ir)}</div>
      <div class="factor-metric"><span>Hit rate</span>${fmtNum(ic.hit_rate)}</div>
      <div class="factor-metric"><span>Q5−Q1</span>${fmtNum(q.long_short_spread)}</div>
      <div class="factor-metric"><span>Decay Δ</span>${fmtNum(d.decay_delta)}</div>
      <div class="factor-metric"><span>样本 ts</span>${q.ts_count ?? "—"}</div>`;
    renderQuintileChart(q);
    renderSpreadSeries(qSeries.points || []);
    if (note) {
      note.textContent = report.message || "";
      note.hidden = !report.message;
    }
    section.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function bindFactorDrilldown(container) {
    if (!container) return;
    container.querySelectorAll(".btn-factor-drill").forEach((btn) => {
      btn.onclick = () => {
        const fid = btn.getAttribute("data-factor");
        if (fid) {
          loadFactorReport(fid).catch((err) => {
            el("factor-status").textContent = String(err.message || err);
          });
        }
      };
    });
  }

  async function loadFactorLab() {
    const profile = el("factor-profile")?.value || state.factorProfile;
    const withDaily = el("factor-with-daily")?.checked;
    el("factor-status").textContent = "计算中…";
    const rankQs = new URLSearchParams({
      profile,
      top: "25",
      limit: "40",
      timeframe: state.timeframe,
    });
    if (withDaily) rankQs.set("with_daily", "true");
    const lbQs = new URLSearchParams({ profile, horizon: "4h", window: "30d", top: "15" });
    const corrQs = new URLSearchParams({ profile, window: "30d", threshold: "0.7" });
    const heatQs = new URLSearchParams({ profile, horizon: "4h", window: "30d", limit: "10" });
    const [ranked, icSummary, leaderboard, correlate, heatmap] = await Promise.all([
      api(`/factor/rank?${rankQs}`),
      api(`/factor/ic/summary?profile=${encodeURIComponent(profile)}&horizon=4h&window=30d`),
      api(`/factor/leaderboard?${lbQs}`),
      api(`/factor/correlate?${corrQs}`),
      api(`/factor/ic/heatmap?${heatQs}`),
    ]);

    const rankBody = el("factor-rank-table")?.querySelector("tbody");
    if (rankBody) {
      rankBody.innerHTML = (ranked.rows || [])
        .map(
          (row, i) => `<tr>
            <td>${i + 1}</td>
            <td>${row.symbol}</td>
            <td>${fmtNum(row.composite_score)}</td>
            <td class="muted">${topFactorSnippet(row.factors)}</td>
            <td><button type="button" class="btn-deep" data-sym="${row.symbol}">深分析</button></td>
          </tr>`,
        )
        .join("");
      rankBody.querySelectorAll(".btn-deep").forEach((btn) => {
        btn.onclick = () => {
          state.view = "chart";
          el("chart-view").hidden = false;
          el("factor-view").hidden = true;
          el("view-tabs")?.querySelectorAll("button").forEach((b) => {
            b.classList.toggle("active", b.getAttribute("data-view") === "chart");
          });
          selectSymbol(btn.getAttribute("data-sym"));
        };
      });
    }

    const lbBody = el("factor-leaderboard-table")?.querySelector("tbody");
    if (lbBody) {
      lbBody.innerHTML = (leaderboard.rows || [])
        .map(
          (row) => `<tr>
            <td>${row.factor_id}</td>
            <td>${fmtNum(row.ic_ir)}</td>
            <td>${fmtNum(row.long_short_spread)}</td>
            <td>${fmtNum(row.decay_delta)}</td>
            <td><button type="button" class="btn-factor-drill btn-link" data-factor="${row.factor_id}">详报</button></td>
          </tr>`,
        )
        .join("");
      bindFactorDrilldown(lbBody);
    }

    const icBody = el("factor-ic-table")?.querySelector("tbody");
    if (icBody) {
      icBody.innerHTML = (icSummary.factors || [])
        .map(
          (f) => `<tr>
            <td>${f.factor_id}</td>
            <td>${fmtNum(f.ic_mean)}</td>
            <td>${fmtNum(f.ic_ir)}</td>
            <td>${f.sample_n ?? "—"}</td>
            <td><button type="button" class="btn-factor-drill btn-link" data-factor="${f.factor_id}">详报</button></td>
          </tr>`,
        )
        .join("");
      bindFactorDrilldown(icBody);
    }

    const corrBody = el("factor-corr-table")?.querySelector("tbody");
    if (corrBody) {
      const pairs = correlate.redundant_pairs || [];
      corrBody.innerHTML = pairs.length
        ? pairs
            .map(
              (p) => `<tr>
                <td>${p.factor_a}</td>
                <td>${p.factor_b}</td>
                <td>${fmtNum(p.correlation, 3)}</td>
              </tr>`,
            )
            .join("")
        : `<tr><td colspan="3" class="muted">无高相关因子对</td></tr>`;
    }

    renderICHeatmap(heatmap);

    if (state.selectedFactor) {
      await loadFactorReport(state.selectedFactor);
    } else if ((leaderboard.rows || [])[0]?.factor_id) {
      await loadFactorReport(leaderboard.rows[0].factor_id);
    }

    el("factor-status").textContent = `更新 ${new Date().toLocaleTimeString()} · ${ranked.ts || ""}`;
  }

  function setupModeTabs() {
    const container = el("mode-tabs");
    if (!container) return;
    container.querySelectorAll("button").forEach((btn) => {
      btn.onclick = async () => {
        state.listMode = btn.getAttribute("data-mode") || "watchlist";
        container.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        await loadSymbolList(el("symbol-search")?.value || "");
        if (state.listMode === "universe") {
          await loadUniverseStats();
        }
      };
    });
  }

  function renderSymbolList(symbols) {
    const box = el("symbol-items");
    box.innerHTML = "";
    symbols.forEach((sym) => {
      const btn = document.createElement("button");
      btn.className = "symbol-item" + (sym === state.symbol ? " active" : "");
      btn.textContent = sym;
      btn.onclick = () => selectSymbol(sym);
      box.appendChild(btn);
    });
  }

  function initChart() {
    const container = el("chart");
    container.innerHTML = "";
    state.chart = LightweightCharts.createChart(container, {
      layout: { background: { color: "#0f1419" }, textColor: "#e7ecf3" },
      grid: { vertLines: { color: "#2a3544" }, horzLines: { color: "#2a3544" } },
      timeScale: { timeVisible: true, secondsVisible: false },
      rightPriceScale: { borderColor: "#2a3544" },
    });
    state.series = state.chart.addCandlestickSeries({
      upColor: "#22c55e",
      downColor: "#ef4444",
      borderVisible: false,
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
    });
    new ResizeObserver(() => {
      state.chart.applyOptions({ width: container.clientWidth, height: container.clientHeight });
    }).observe(container);
  }

  function barsToChart(bars) {
    return bars.map((b) => ({
      time: Math.floor(b.timestamp / 1000),
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }));
  }

  async function loadOhlcv() {
    const data = await api(
      `/ohlcv?symbol=${encodeURIComponent(state.symbol)}&timeframe=${encodeURIComponent(state.timeframe)}&limit=120`,
    );
    const candles = barsToChart(data.bars || []);
    state.series.setData(candles);
    state.chart.timeScale().fitContent();
    if (candles.length >= 2) {
      const last = candles[candles.length - 1];
      const prev = candles[candles.length - 2];
      const chg = ((last.close - prev.close) / prev.close) * 100;
      el("hdr-symbol").textContent = `${state.symbol} · ${state.timeframe}`;
      el("hdr-price").textContent = last.close.toFixed(2);
      el("hdr-change").textContent = `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`;
      el("hdr-change").style.color = chg >= 0 ? "#22c55e" : "#ef4444";
    }
  }

  async function loadAlpha() {
    try {
      const report = await api("/alpha/report");
      if (report.error) {
        el("alpha-summary").textContent = report.error;
        return;
      }
      const layers = report.layers || {};
      const live = layers.live_alpha || {};
      const signal = layers.signal_alpha || {};
      const bench = report.benchmark || {};
      const portfolio = report.portfolio_alpha || {};
      const samples = report.sample_progress || {};
      const decay = (report.decay_snapshots || [])[0];
      el("alpha-summary").innerHTML = `
        <div class="metric-row"><span>Live α</span><span>${fmtBps(live.mean_alpha_bps)} (${live.count || 0})</span></div>
        <div class="metric-row"><span>Signal</span><span>${signal.count || 0} rejected=${signal.rejected_count || 0}</span></div>
        <div class="metric-row"><span>Excess vs BTC</span><span>${fmtBps(bench.excess_alpha_bps)}</span></div>
        <div class="metric-row"><span>Portfolio excess</span><span>${fmtBps(portfolio.excess_alpha_bps)} (${portfolio.symbol_count || 0} sym)</span></div>
        <div class="metric-row"><span>样本进度</span><span>${samples.live_count ?? 0}/${samples.min_samples ?? 50} (${samples.progress_pct != null ? samples.progress_pct.toFixed(0) : 0}%)</span></div>
        <div class="metric-row"><span>Decay (${decay?.metric || "—"})</span><span>${decay ? decay.decay.toFixed(3) : "—"}</span></div>`;
      const gap = await api("/alpha/execution-gap?limit=5");
      if (gap.error) {
        el("alpha-gap").textContent = gap.error;
        return;
      }
      el("alpha-gap").innerHTML = `
        <div class="metric-row"><span>Gap p50</span><span>${fmtBps(gap.p50_gap_bps)}</span></div>
        <div class="metric-row"><span>Gap mean</span><span>${fmtBps(gap.mean_gap_bps)}</span></div>
        <p class="muted">samples=${gap.count || 0}</p>`;
    } catch {
      el("alpha-summary").textContent = "—";
      el("alpha-gap").textContent = "—";
    }
  }

  function fmtBps(v) {
    if (v == null || Number.isNaN(v)) return "n/a";
    return `${Number(v).toFixed(1)} bps`;
  }

  async function loadPnl() {
    try {
      const data = await api("/pnl/summary");
      if (data.error) {
        el("pnl-summary").textContent = data.error;
        return;
      }
      el("pnl-summary").innerHTML = `
        <div class="metric-row"><span>余额</span><span>${data.balance_usdt ?? "—"} USDT</span></div>
        <div class="metric-row"><span>已实现盈亏</span><span>${data.realized_pnl_usdt ?? "0"} USDT</span></div>
        <div class="metric-row"><span>持仓/已平</span><span>${data.open_positions}/${data.closed_positions}</span></div>`;
    } catch {
      el("pnl-summary").textContent = "—";
    }
  }

  async function loadPositions() {
    const data = await api("/positions");
    const rows = data.positions || [];
    el("positions-list").innerHTML = rows.length
      ? rows
          .map(
            (p) =>
              `<div class="metric-row"><span>${p.symbol} ${p.side}</span><span>${p.size} @ ${p.entry_price}</span></div>`,
          )
          .join("")
      : "<p>无持仓</p>";
    const pending = await api("/trade/pending");
    const items = pending.pending || [];
    el("pending-list").innerHTML = items.length
      ? items
          .map(
            (a) =>
              `<div class="metric-row"><span>${a.symbol} ${a.intent_type}</span><button data-aid="${a.approval_id}" class="btn-confirm">确认</button></div>`,
          )
          .join("")
      : "<p>无待确认</p>";
    document.querySelectorAll(".btn-confirm").forEach((btn) => {
      btn.onclick = async () => {
        const aid = btn.getAttribute("data-aid");
        await api("/trade/confirm", { method: "POST", body: JSON.stringify({ approval_id: aid }) });
        await loadPositions();
      };
    });
  }

  async function submitTrade() {
    setStatus("提交交易…");
    const result = await api("/trade", {
      method: "POST",
      body: JSON.stringify({ symbol: state.symbol, mode: "paper", dry_run: false }),
    });
    setStatus(result.message || "已提交");
    await loadPositions();
  }

  function renderAnalysis(payload) {
    const report = payload.report;
    if (!report) {
      el("panel-content").innerHTML = "<p>无报告数据</p>";
      return;
    }
    const c = report.core_conclusion;
    const d = report.data_perspective;
    const wp = report.watch_plan;
    const biasClass =
      c.bias === "bullish" ? "bias-bullish" : c.bias === "bearish" ? "bias-bearish" : "";
    const supports = (wp.support_levels || []).map((x) => x.toFixed(2)).join(", ") || "—";
    const resistances = (wp.resistance_levels || []).map((x) => x.toFixed(2)).join(", ") || "—";
    const prov = report.provenance;
    const provHtml =
      prov && prov.lines && prov.lines.length
        ? `<div class="panel-section"><h3>数据来源 / 降级</h3>${prov.lines
            .map((line) => `<p style="font-size:0.85rem;margin:0.25rem 0">${line}</p>`)
            .join("")}</div>`
        : "";
    el("panel-content").innerHTML = `
      <div class="panel-section">
        <h3>核心结论</h3>
        <p class="${biasClass}"><strong>${c.bias}</strong> · ${c.trend} · ${(c.confidence * 100).toFixed(0)}%</p>
        <p>${c.one_liner}</p>
      </div>
      <div class="panel-section">
        <h3>指标</h3>
        <div class="metric-row"><span>RSI</span><span>${d.rsi ?? "—"}</span></div>
        <div class="metric-row"><span>MA20</span><span>${d.vs_ma20 ?? "—"}</span></div>
        <div class="metric-row"><span>布林带</span><span>${d.bb_position ?? "—"}</span></div>
        <div class="metric-row"><span>Forecast</span><span>${d.forecast_trend ?? "—"} ${d.forecast_return != null ? (d.forecast_return * 100).toFixed(2) + "%" : ""}</span></div>
        <div class="metric-row"><span>FGI</span><span>${d.fear_greed_index ?? "—"}</span></div>
      </div>
      <div class="panel-section">
        <h3>观察清单</h3>
        <div class="metric-row"><span>支撑</span><span>${supports}</span></div>
        <div class="metric-row"><span>阻力</span><span>${resistances}</span></div>
        <p>${wp.invalidation || ""}</p>
      </div>
      <div class="panel-section">
        <h3>决策</h3>
        <div class="metric-row"><span>Action</span><span>${payload.decision_action || "hold"}</span></div>
        <div class="metric-row"><span>Regime</span><span>${payload.regime}</span></div>
        <div class="metric-row"><span>Trace</span><span style="font-size:0.75rem">${payload.trace_id}</span></div>
      </div>${provHtml}`;
  }

  async function loadAnalysis() {
    setStatus("分析中…");
    el("panel-error").hidden = true;
    const payload = await api("/analyze", {
      method: "POST",
      body: JSON.stringify({
        symbol: state.symbol,
        timeframe: state.timeframe,
        format: "json",
      }),
    });
    renderAnalysis(payload);
    setStatus(`已更新 ${new Date().toLocaleTimeString()}`);
  }

  async function refreshAll() {
    try {
      await loadOhlcv();
      await loadAnalysis();
    } catch (err) {
      el("panel-error").hidden = false;
      el("panel-error").textContent = String(err.message || err);
      setStatus("错误");
    }
  }

  function scheduleRefresh() {
    clearTimeout(state.debounceTimer);
    setStatus(`等待 ${state.debounceMs / 1000}s…`);
    state.debounceTimer = setTimeout(refreshAll, state.debounceMs);
  }

  function selectSymbol(sym) {
    state.symbol = sym;
    renderSymbolList(window._symbols || [sym]);
    scheduleRefresh();
  }

  function selectTimeframe(tf) {
    state.timeframe = tf;
    renderTimeframeTabs();
    scheduleRefresh();
  }

  async function init() {
    initChart();
    const cfg = await api("/ui/config");
    state.timeframes = cfg.timeframes || state.timeframes;
    state.debounceMs = cfg.debounce_ms || 2000;
    state.symbol = cfg.default_symbol || state.symbol;
    state.timeframe = cfg.default_timeframe || state.timeframe;
    if (cfg.universe?.mode) {
      state.listMode = cfg.universe.mode === "universe" ? "universe" : "watchlist";
    }
    renderTimeframeTabs();
    setupModeTabs();
    setupViewTabs();

    const fp = el("factor-profile");
    if (fp) {
      fp.value = state.factorProfile;
      fp.addEventListener("change", () => {
        state.factorProfile = fp.value;
      });
    }
    el("btn-factor-refresh")?.addEventListener("click", () => {
      loadFactorLab().catch((err) => {
        el("factor-status").textContent = String(err.message || err);
      });
    });

    try {
      const profiles = await api("/analysis/profiles");
      if (fp && profiles.profiles) {
        fp.innerHTML = Object.keys(profiles.profiles)
          .map(
            (name) =>
              `<option value="${name}"${name === profiles.default_profile ? " selected" : ""}>${name}</option>`,
          )
          .join("");
        state.factorProfile = profiles.default_profile || state.factorProfile;
      }
    } catch {
      /* keep static options */
    }

    await loadSymbolList();

    el("symbol-search").addEventListener("input", async (ev) => {
      const q = ev.target.value.trim();
      await loadSymbolList(q);
    });

    el("btn-trade").addEventListener("click", () => submitTrade().catch((err) => {
      el("panel-error").hidden = false;
      el("panel-error").textContent = String(err.message || err);
    }));
    el("btn-refresh-pos").addEventListener("click", () => {
      loadPositions().catch(() => {});
      loadPnl().catch(() => {});
    });

    await refreshAll();
    await loadPositions();
    await loadPnl();
    await loadAlpha();
  }

  init().catch((err) => {
    setStatus("初始化失败");
    el("panel-error").hidden = false;
    el("panel-error").textContent = String(err.message || err);
  });
})();
