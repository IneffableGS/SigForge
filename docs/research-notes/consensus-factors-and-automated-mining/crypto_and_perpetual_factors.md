# Cross-sectional crypto factors and perpetual-futures signals (catalog as of 2026-11)

Evidence labels: [VERIFIED-WEB] = seen in a search result or page fetched this session; [RECALLED] = from model memory of the paper, NOT re-verified this session (the PDFs were compressed/403; treat exact windows as "check against paper"); [PRACTITIONER] = non-peer-reviewed.
Note: a few titles/authors given in the assignment could not be matched (see Gaps).

## Q1. What the main academic papers establish (constructions, horizons)

### Takeaway
The consensus academic factor set is market, size, short-horizon momentum (1-4 weeks, not 12 months), plus volume/volatility/lottery/liquidity characteristics; most effects are strongest in small, illiquid coins and weaken after 2020. Only a "trend factor" (CTREND) and short-term momentum in large coins are claimed to survive costs, each from a single or a few papers.

### Cited Findings
Core papers:
- Liu, Tsyvinski, Wu (2022), "Common Risk Factors in Cryptocurrency", Journal of Finance 77(2):1133-1177 (DOI believed 10.1111/jofi.13119, not verified). Weekly data, 1,707 coins, market-cap-weighted; keeps stock factors built only from price/market data in four groups (size, momentum, volume, volatility); a 3-factor model (market, size, momentum) captures the cross-section; size is more persistent than momentum; momentum stronger among large-cap coins; long-short size strategy earned >3% weekly. Commentary warns of data-snooping. — [Cowles PDF](https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf), [NBER w25882](https://www.nber.org/papers/w25882.pdf), [EconPapers JF](https://econpapers.repec.org/RePEc:bla:jfinan:v:77:y:2022:i:2:p:1133-1177), [Alpha Architect summary](https://alphaarchitect.com/2022/06/factors-investing-in-cryptocurrency) (summary seen via search snippet only)
- Borri, Liu, Tsyvinski, Wu (2026), "Cryptocurrency as an Investable Asset Class: Coming of Age", Annual Review of Financial Economics 18 (arXiv 2510.14435v4): CoinGecko 2013-12-31 to 2025-09-06, 16,468 coins, stablecoins/wrapped excluded, coins <$1m market cap dropped, winsorized, weekly quintile sorts, value-weighted. Long-short (Q5-Q1) weekly mean excess returns: CSIZE (market cap) -2.3% (t=-2.66), post-2020 -0.9% (t=-1.69); CMOM (past two-week return) +2.6% (t=3.89), post-2020 +2.1% (t=3.70); CVALUE (price / new-address ratio) -3.5% (t=-3.50), post-2020 -2.3% (t=-2.32). Longer momentum (MOM12, MOM24) not significant post-2020. No cost-adjusted results reported. — [arXiv](https://arxiv.org/html/2510.14435)
- Cong, Karolyi, Tang, Zhao: working paper "Value Premium, Network Adoption, and Factor Pricing of Crypto Assets" (draft July 2022; >4,000 assets); C-5 model = market, size, momentum + value + network; published as "Crypto Value, Factor Pricing, and Market Segmentation", Management Science, DOI 10.1287/mnsc.2024.05875; value = active-addresses-to-market-cap ratio. — [ACFR PDF](https://acfr.aut.ac.nz/__data/assets/pdf_file/0008/690326/CKTZ_CryptoFactors_0907_RoF-format.pdf), [Mgmt Sci](https://pubsonline.informs.org/doi/10.1287/mnsc.2024.05875) (on-chain, see Q4)
- Fieberg, Liedtke, Poddig, Walker, Zaremba (2025), "A Trend Factor for the Cross-Section of Cryptocurrency Returns", JFQA 60(7):3116-3153, DOI 10.1017/S0022109024000747: CTREND combines price and volume signals (28 technical indicators) via machine learning, >3,000 coins; reported to survive transaction costs, hold in large liquid coins, and a 3-factor model (market, size, CTREND) beats LTW. Exact indicator list and rolling-window length not obtained (PDF URL 404 on one host). — [Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/trend-factor-for-the-cross-section-of-cryptocurrency-returns/4C1509ACBA33D5DCAF0AC24379148178), [JFQA](https://jfqa.org/?p=9800), [Bremen repo](https://media.suub.uni-bremen.de/handle/elib/23893)
- Fieberg, Liedtke, Metko, Zaremba (2023), "Cryptocurrency factor momentum", Quantitative Finance 23(12):1853-1869: >3,900 coins, 2014-2022, replicates 34 cross-sectional anomalies; factor momentum exists, driven by size and volatility anomalies. — [IDEAS](https://ideas.repec.org/a/taf/quantf/v23y2023i12p1853-1869.html), [EconPapers](https://econpapers.repec.org/RePEc:taf:quantf:v:23:y:2023:i:12:p:1853-1869)
- Bianchi and Babiak: CERGE-EI WP 710 (Nov 2021) "A Factor Model for Cryptocurrency Returns" (instrumented PCA, daily data, 3 latent factors with time-varying loadings); later JFQA 2025 as "Mispricing and Risk Compensation in Cryptocurrency Returns"; alphas conditional on speculative demand, liquidity, reversal remain significant with up to 8 latent factors. — [CERGE WP710](https://ei.cerge-ei.cz/pdf/wp/Wp710.pdf), [Lancaster eprint](https://eprints.lancs.ac.uk/233575/1/mispricing-and-risk-compensation-in-cryptocurrency-returns.pdf)
- Zaremba, Bilgin, Long, Mercik, Szczygielski (2021), "Up or down? Short-term reversal, momentum, and liquidity effects in cryptocurrency markets", Int. Rev. Financial Analysis 78, DOI 10.1016/j.irfa.2021.101908: >3,600 coins daily; prior-day return predicts negatively (reversal) across the broad universe, tied to illiquidity; the largest, most liquid coins show daily momentum; not subsumed by other predictors. — [IDEAS](https://ideas.repec.org/a/eee/finana/v78y2021ics1057521921002349.html)
- Momentum horizons: one study of the 2,000 largest coins 2014-2020 reports momentum at 2-4 weeks and reversal beyond 1 month (authors not identified in the result; likely the Fičura 2023 FFA WP "Impact of size and volume on cryptocurrency momentum and reversal"); Grobys and Sapkota (2019): short-run momentum only for the largest ~12 coins; Shen et al. (2020): weekly data 2013-2019 insignificant negative momentum returns (reversal-style factor instead). — [search results via Springer](https://link.springer.com/article/10.1007/s11408-025-00474-9), [FFA WP](https://wp.ffu.vse.cz/artkey/wps-202301-0003_impact-of-size-and-volume-on-cryptocurrency-momentum-and-reversal.php)
- Han, Kang, Ryu, "Time-Series and Cross-Sectional Momentum in the Cryptocurrency Market: A Comprehensive Analysis under Realistic Assumptions": strong time-series momentum, weak cross-sectional momentum; with transaction costs many momentum portfolios are liquidated or insignificant. — [ACFR PDF](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf)
- MAX effect: Özdamar, Akdeniz, Şensoy (2021), "Lottery-like preferences and the MAX effect in the cryptocurrency market", Financial Innovation 7, DOI 10.1186/s40854-021-00291-9: weekly cross-sectional regressions; MAX = max daily return in the previous month; reported POSITIVE significant relation with expected returns, volatility insignificant (sign opposite to stocks; note the abstract-level evidence conflicts with Yadav 2025, below). Yadav (2025), Studies in Economics and Finance, intraday top-100 coins: one-s.d. rise in MAX associated with -0.043% subsequent return. — [Springer](https://link.springer.com/10.1186/s40854-021-00291-9), [IDEAS Yadav](https://ideas.repec.org/a/eme/sefpps/sef-07-2024-0461.html). Contradicted across sources, so MAX sign is DISPUTED.
- Jump/diffusive risk pricing in the cross-section: J. Empirical Finance 74 (2023). — [IDEAS](https://ideas.repec.org/a/eee/empfin/v74y2023ics0927539823000786.html) (abstract not read)

Factor catalog (price/volume only; weekly hold, ~100 USDT perps). Formulas under [RECALLED] are the standard LTW-style definitions; verify windows against the paper before implementing.

| Factor | Family | Formula (daily data, day t) | Inputs | Documented sign | Source / sample | Evidence |
|---|---|---|---|---|---|---|
| Size (CSIZE) | size | ln(market cap_t) | market cap (not in perp data; proxy = rank of 30d avg quote volume) | Small coins outperform in LTW; flips/weakens post-2020 (Borri et al. 2026) | LTW 2022; Borri et al. 2026 | Replicated; unstable post-2020; concentrated in tiny coins |
| Momentum 1-4w | momentum | R_{t-k..t-1}: cumulative return over 7, 14, 21, 28 days [RECALLED LTW r1_0..r4_0]; Borri: 2-week return | close | + (positive) | LTW; Borri 2026 (t=3.7 post-2020) | Replicated, strongest in large coins; weak after costs (Han et al.) |
| Long momentum | momentum | 12-month / 24-month return | close | none post-2020 | Borri 2026 | Not significant |
| Short-term reversal 1d | reversal | -R_{t} (prior-day return); sort low-minus-high | close | - (reversal) in broad universe; + in largest coins | Zaremba et al. 2021 | Single paper; liquidity-driven; fails in large liquid coins and after costs likely |
| CTREND | momentum/other | Cross-sectional ML combination of 28 technical indicators (MA ratios at several lags, volume/price indicators); exact spec not obtained | OHLC, volume | + | Fieberg et al. 2025 | Single paper; claims survives costs |
| Volume (prcvol / volscaled) | volume | ln(sum over 7d of price x volume) [RECALLED LTW prcvol]; volscaled = volume scaled by its trailing std | close, quote volume | Low-volume coins earn more (LTW) | LTW 2022 | Replicated within LTW; small-coin concentrated |
| Volatility | volatility | std of daily returns over trailing window (LTW: 7d / 30d variants [RECALLED]) | close | High vol coins earn more (LTW); negative in later stocks-like samples (unverified) | LTW | Unstable |
| Idiosyncratic vol | volatility | std of residuals from regression of coin return on market return over trailing window [RECALLED] | close, market index | Mixed | LTW; Özdamar et al. (insignificant) | Disputed |
| Beta | volatility | slope of coin excess return on market return (trailing window) [RECALLED] | close | Weak | LTW | Weak |
| MAX | other (lottery) | max daily return over past 30 days (Özdamar); LTW maxret = max daily return over past week [RECALLED] | close | + (Özdamar) vs - (Yadav) | see above | Disputed |
| Skewness | other | skewness of daily returns over trailing window [RECALLED LTW] | close | Not established here | LTW | Unknown from this session |
| Amihud illiquidity | liquidity | mean over window of abs(r_d)/quote volume_d | close, quote volume | + (illiquid earn more); reversal tied to illiquidity | LTW; Zaremba 2021 | Replicated; illiquid-coin concentrated, costs kill it |
| Price level (prc) | other | ln(close_t) [RECALLED LTW prc] | close | Low-price coins earn more [RECALLED] | LTW | Not verified |
| Seasonality (day-of-week / intraday) | other | not covered by any verified source in this session | | | | GAP |
| Factor momentum | other | sign/average of factors' past returns | factor returns | + | Fieberg et al. 2023 | Single paper (34 anomalies) |

### Inferences
- With ~100 liquid perps, size via market cap is not available from perp data; any "size" signal must be a proxy (e.g. trailing quote volume), which is a different factor from LTW's.
- Momentum at 1-2 weeks and reversal at 1 day are both defensible for a 1-week hold; use returns skipping the most recent day to avoid mixing the two (design choice, not sourced).

### Gaps
- Exact LTW formulas/windows, Dobrynskaya, "Borri conditional tail-risk" (no matching title found; Borri, Massacci, Rubin, Ruzzi 2022 on latent risk factors exists but was not retrieved), seasonality papers, price-level paper were not verified. NBER PDF was compressed and unreadable; fetch it manually.

## Q2. Funding-rate carry, futures basis, cross-sectional carry

### Takeaway
Time-series crypto carry (spot long / perp short) earned very high Sharpe in 2020-2024 but decayed and turned negative in 2025; cross-sectional basis sorts have peer-reviewed support (Chi et al.) and practitioner support (funding as the strongest next-day signal).

### Cited Findings
- Schmeling, Schrimpf, Todorov, "Crypto Carry", BIS WP 1087 (April 2023, rev. Oct 2025; CEPR DP 20719): carry = futures-spot gap; averages >10% p.a., up to 60%; driven by volatile convenience yield (leveraged retail trend chasing + limited arbitrage capital), not interest differentials; high carry predicts future price crashes. A Management Science DOI mnsc.2024.05069 is listed but unconfirmed as the same paper. — [BIS](https://www.bis.org/publ/work1087.pdf), [EconPapers](https://econpapers.repec.org/RePEc:bis:biswps:1087)
- He, Manela, Ross, von Wachter, "Fundamentals of Perpetual Futures", arXiv 2212.06888 (v6 Aug 2024): no-arbitrage price and bounds for perps; deviations larger than in FX, comove across coins, shrink over time; a bound-based strategy has high Sharpe even at Binance's highest cost tier. Pricing paper, not a return-prediction paper. — [arXiv](https://arxiv.org/abs/2212.06888)
- Koijen, Moskowitz, Pedersen, Vrugt (2018), "Carry", JFE 127(2):197-225, DOI 10.1016/j.jfineco.2017.11.002: carry = ex-ante, model-free component of expected return (expected return with no price change); predicts returns cross-sectionally and in time series in many asset classes (crypto not covered). — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:127:y:2018:i:2:p:197-225)
- Borri, Liu, Tsyvinski, Wu (2026): BTC Binance perp carry, 8h data 2020-08-01 to 2025-05-31: annualized Sharpe 6.45, 4.06 from 2024, negative in 2025; funding averages ~8% with ~0.8% volatility; "neither guaranteed nor permanent". — [arXiv](https://arxiv.org/html/2510.14435)
- Chi, Hao, Hu, Ran (J. Futures Markets 43(8):1161-1180, 2023), "An empirical investigation on risk factors in cryptocurrency futures": 2017-2021, OKEx futures; basis, momentum and basis-momentum factors earn significant excess returns; basis strongest; long-side driven. Exact basis and basis-momentum definitions not obtained (PDF 403). — [IDEAS](https://ideas.repec.org/a/wly/jfutmk/v43y2023i8p1161-1180.html)
- [PRACTITIONER] Robot Wealth: cross-sectional carry = funding rate summed over the last 24 hours, the strongest next-day signal (highest IC, slow decay) across perps; 10-day momentum showed slightly NEGATIVE day-1 IC (reversal); breakout = 9.5 minus days since 20-day high; universe excludes the bottom 20% by trailing 30-day dollar volume; explicitly not a backtest (no costs/turnover); momentum code possibly mis-specified. — [Robot Wealth](https://robot-wealth.github.io/stat-arb-book/quantifying_and_combining_alphas.html)
- [PRACTITIONER] Presto Research: funding rate changes explain ~12.5% of 7-day price change variation initially, decaying; suggests cross-sectional use. — [Presto](https://prestolabs.io/research/can-funding-rate-predict-price-change)
- A secondary page claims a 134-signal study found 48 significant cross-sectional spreads all spanned by a basis factor plus a price-volume factor; I could NOT identify authors/venue. Do not cite as established.

Carry/basis catalog:

| Factor | Family | Formula | Inputs | Sign | Evidence |
|---|---|---|---|---|---|
| Funding carry (24h-7d) | carry | sum of realized funding over last N days (N=1 practitioner; 7 natural for weekly hold, not sourced); annualize x(365/N) | funding history | Sign for returns UNCLEAR: high funding = long-crowded; peer-reviewed crash-prediction (SST) implies negative price drift; practitioner IC positive for funding vs next-day relative return in Robot Wealth wording (direction not clearly stated; read source) | Practitioner; SST for time series |
| Perp basis | basis | (perp price - index price)/index price, e.g. mean over 7d | perp close, index/spot close | Per Chi et al., basis sorts earn premia (direction: verify) | Chi et al. 2023 single paper |
| Basis-momentum | basis | difference in momentum between near/far futures (Chi et al.); perps have no term structure, so definition not directly transferable | futures curve | + per source | single paper, not computable from perps alone |
| Carry-net-of-spot return | carry | funding earned minus basis change on a delta-neutral hedge | funding, perp, spot | + historically, decaying | Borri 2026; SST |

### Inferences
- Funding itself is a (cash-flow) carry; if a long-short portfolio is built on perps alone, the funding received/paid is part of P&L and must be included, not just the price return.
- Direction of the cross-sectional funding to price relation is not cleanly established by a peer-reviewed source; treat as hypothesis with both signs.

### Gaps
- Christin et al. not found. Exact Chi et al. definitions and a peer-reviewed cross-sectional funding-rate sort were not found.

## Q3. Open interest, long/short ratios, top-trader positioning, taker flow, liquidations, funding extremes

### Takeaway
I found no peer-reviewed or working-paper study that tests these as cross-sectional predictors of weekly returns. Evidence is practitioner or about event dynamics, not return prediction.

### Cited Findings
- arXiv 2607.27070: seven BTCUSDT liquidation cascades 2022-2025; uses OI, top-trader and global long/short ratios and taker buy/sell flow at 5-minute resolution as leverage-state proxies; finds early-warning signals are event-heterogeneous (a working paper about cascades, not weekly cross-sectional prediction). — [arXiv](https://arxiv.org/pdf/2607.27070)
- arXiv 2608.03616: cascade mechanics on Binance USDT perps and Hyperliquid across seven event windows (Oct 2025 event as case study). — [arXiv](https://arxiv.org/pdf/2608.03616)
- Liquidation, Leverage and Optimal Margin in Bitcoin Futures Markets (BitMEX): daily forced liquidations ~3.51% of long OI and ~1.89% of short OI estimated via extreme value theory. — [arXiv 2102.04591](https://arxiv.org/pdf/2102.04591)
- Data quality: Giagkiozis and Said (2024, Ledger) report open interest for BTC perpetual swaps misquoted by some major exchanges. — [Pitt Ledger](https://ledger.pitt.edu/ojs/ledger/article/download/325/265?inline=1)
- [PRACTITIONER] Glassnode liquidation heatmaps (market bias), Amberdata deleveraging note: descriptive, no tested cross-sectional premium. — [Glassnode](https://research.glassnode.com/liquidation-heatmaps/), [Amberdata](https://blog.amberdata.io/leverage-liquidations-the-31b-deleveraging)
- Schmeling et al. (above): high carry predicts crashes, a link to leverage/positioning at the asset level.

Candidate signals (hypotheses; NO verified premium):

| Signal | Family | Formula | Inputs | Status |
|---|---|---|---|---|
| OI change | positioning | OI_t / OI_{t-7} - 1 (or ln); optionally OI in USD / market cap | daily OI | no source with return test |
| OI / volume ratio | positioning | OI_t / quote volume (7d avg) | OI, volume | no source |
| Global long/short account ratio | positioning | L/S ratio_t, z-scored or 7d mean | exchange L/S ratio (Binance; accounts, not dollars) | no source |
| Top-trader L/S (positions/accounts) | positioning | same, top-trader series | Binance top-trader ratio | no source |
| Taker buy/sell imbalance | flow | (taker buy vol - taker sell vol)/(total taker vol), summed 7d | taker buy volume | no source |
| Liquidation imbalance | flow | (long liq - short liq)/(total) over 7d | liquidation feed (history not reliably public) | no source |
| Funding extreme | carry | z-score of funding vs own trailing history; top/bottom decile | funding | no peer-reviewed test found |

### Inferences
- These signals should be classed as untested hypotheses requiring pre-registration, not as documented factors. OI data quality problems add measurement risk.

### Gaps
- No search result gave a return-prediction test for OI, L/S ratios, taker flow or liquidations. Binance history limits for these endpoints (typically recent windows only) were not checked.

## Q4. Factors needing non-price/non-perp data (exclusion list)

### Takeaway
Market-cap size, on-chain value/network and attention factors are documented but cannot be computed from price/volume/perp data.

### Cited Findings
- Market cap size (LTW 2022; Borri 2026): needs circulating supply/market cap. — see Q1
- CVALUE / network adoption (Cong, Karolyi, Tang, Zhao; Borri 2026): active addresses / market cap or price-to-new-address ratio; needs on-chain data. Borri 2026 weekly spread -3.5% (t=-3.50). — [Mgmt Sci](https://pubsonline.informs.org/doi/10.1287/mnsc.2024.05875), [arXiv](https://arxiv.org/html/2510.14435)
- Developer activity, social/attention factors: LTW-style literature includes them but I did not verify a specific source this session.

### Inferences
- Market cap can be sourced from CoinGecko-type feeds (the data source used by Borri et al.), but supply data revisions can cause look-ahead.

### Gaps
- No verified citations for developer or social attention premia.

## Q5. What fails after costs or is concentrated in tiny coins

### Takeaway
Reversal and illiquidity effects live in illiquid coins; cross-sectional momentum is weak after realistic costs; carry decayed; CTREND is the one claimed survivor (single paper).

### Cited Findings
- Reversal tied to illiquidity; largest coins show daily momentum instead. — [IDEAS Zaremba](https://ideas.repec.org/a/eee/finana/v78y2021ics1057521921002349.html)
- Cross-sectional momentum weak after costs; many portfolios liquidated. — [Han et al.](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf)
- Short-term momentum concentrated in largest ~12 coins (Grobys-Sapkota) and linked to high market cap (Fičura 2023). — see Q1
- Size premium weakens post-2020; long momentum insignificant post-2020. — [Borri 2026](https://arxiv.org/html/2510.14435)
- Carry Sharpe falling post-2024, negative 2025. — same.
- Perp bound strategy remained profitable at highest Binance cost tier (He et al.). — [arXiv](https://arxiv.org/abs/2212.06888)
- Data snooping warning on many-factor testing. — [Alpha Architect summary](https://alphaarchitect.com/2022/06/factors-investing-in-cryptocurrency)
- Practitioner Robot Wealth analysis ignores costs/turnover. — [Robot Wealth](https://robot-wealth.github.io/stat-arb-book/quantifying_and_combining_alphas.html)

### Inferences
- Restricting to ~100 liquid perps removes the tiny-coin source of most documented premia, so expect effects far smaller than headline LTW numbers (3% weekly).

### Gaps
- No source quantified per-factor break-even costs for liquid perps; Fieberg et al. CTREND cost numbers not retrieved.
