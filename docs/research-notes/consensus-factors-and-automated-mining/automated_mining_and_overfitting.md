# Automated and machine-learning factor mining, and statistical controls against overfitting (as of 2026-11)

Method note: ~22 tool calls, mostly search-engine summaries plus a few page fetches. Several full papers were NOT read (only abstracts or partial text); each such limit is stated in Gaps. No method is presented as profitable; "reported" means the authors' own claim.

## 1. Search over formulas: GP, RL, MCTS, LLM-driven

### Takeaway
Published formula-mining papers (AlphaGen, AlphaForge, AlphaAgent, RD-Agent(Q)) are almost all evaluated on Chinese A-share indices (CSI300/CSI500) with daily data, a few features (OHLCV+VWAP), and a single train/valid/test split. None of the fetched texts describes a multiple-testing correction or deflated trial count. Redundancy control is mostly pairwise-correlation caps or AST similarity.

### Cited Findings
- AlphaGen (KDD 2023, Yu et al.): uses RL to generate a synergistic alpha set; the reward is the contribution of the new alpha to a downstream combination model's performance, instead of single-alpha IC. Claimed better trend forecasting and simulated returns on real stock data. — [arXiv abstract](https://arxiv.org/abs/2306.12964); [repo](https://github.com/RL-MLDM/alphagen) (uses stable-baselines3, Qlib; alpha pools saved as JSON)
- AlphaGen data/setup from paper HTML: CSI300 and CSI500 constituents; six features (open, close, high, low, volume, VWAP); target is the 20-day return; train 2009-01-01 to 2018-12-31, valid 2019, test 2020-2021. Pool size chosen from {10,20,50,100}. Baselines GP_top, GP_filter, PPO_top, PPO_filter, MLP, XGBoost, LightGBM; "filter" variants reject alphas whose mutual IC with the set exceeds 0.7. Test CSI300 IC 0.0725 / RankIC 0.0806 vs best baseline XGBoost 0.0404 / 0.0576; CSI500 IC 0.0438 / RankIC 0.0727 vs XGBoost 0.0353 / 0.0639. 10 random seeds with mean +/- SD. Backtest top-50 with max 5 swaps per day; transaction cost rate NOT quantified; number of training steps NOT reported. Limitations implied: linear combiner, O(k^2) mutual-IC cost, some valid expressions fail semantically (reward -1). — [arXiv HTML v1](https://arxiv.org/html/2306.12964v1)
- AlphaForge (AAAI 2025): two stages, a generative-predictive network mines factors, then a composite model selects and dynamically re-weights them ("Mega-Alpha"). Data: CSI300, CSI500, daily, Qlib, six OHLCV+VWAP features; train 2010-2016, valid 2017, test 2018; test covers 2018-2022 with annual retraining; label is 21-day VWAP return. Mining objective is single-factor |IC| with admission only if max |corr| with the existing zoo is below a manually set threshold. Zoo of 100 factors, pool of 10 performed best (pool sizes 1/10/20/50/100, non-monotonic). Table 1 (IC/RankIC %): AlphaForge CSI300 4.40/5.89, CSI500 2.84/5.57; GP 1.29/2.72 and 0.37/2.34; RL 2.09/2.72 and 1.91/4.03; LightGBM 0.84/1.85 and 1.75/3.81. No cost model specified (only a 5-stock daily change cap). Real-money result is about 9 months on one account (about 21.68% excess over CSI500), no significance test shown. — [arXiv v5](https://arxiv.org/html/2406.18394v5); [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/33365) (DOI 10.1609/aaai.v39i12.33365)
- AlphaAgent (arXiv 2502.16789): LLM agents with three regularizers: AST-based originality check against existing alphas, hypothesis-factor alignment scored by an LLM, and AST-based complexity control. Claims GP is prone to rapid alpha decay mainly from overfitting. Tested on CSI500 and S&P500 over four years; reports 81% higher effective-factor ratio and 30% fewer tokens (authors' claim, not verified). — [arXiv HTML](https://arxiv.org/html/2502.16789v2)
- RD-Agent(Q) (Microsoft, NeurIPS 2025 Datasets & Benchmarks): research stage (hypothesis) plus development stage (Co-STEER code agent), a multi-armed-bandit scheduler between factor and model directions. CSI300 train 2008-2014, valid 2015-2016, test 2017-Aug 2020; CSI500 and NASDAQ100 train 2008-2021, valid 2022-2023, test 2024-2025. Starts from "Alpha 20" (20 factors). Example run (o3-mini): 44 loops, 24 valid, 8 selected into the SOTA set; another analysis 36 factor-hypothesis trials, 8 kept. Runtime 6 h per module, 12 h joint; stated cost under $10 per run. Walk-forward model training, factor de-dup (mean IC >= 0.99 vs library excluded), LLM sees only schema not raw data or split dates, median over 5 seeds. Paper uses "realistic transaction costs" (values in appendix, not read). The paper does not describe any multiple-testing correction. Claimed up to 2x annualized return with 70% fewer factors. — [arXiv HTML](https://arxiv.org/html/2505.15155v2); [NeurIPS](https://neurips.cc/virtual/2025/poster/121804)
- AlphaQCM (ICML 2025, Zhu & Zhu): distributional RL treating alpha discovery as a non-stationary, reward-sparse MDP; claims gains especially with many stocks. Only the abstract/summary was seen. — [ICML page](https://icml.cc/virtual/2025/poster/46517)
- MCTS: "Navigating the Alpha Jungle" (Shi, Duan, Li; AAAI) LLM inside MCTS with backtest feedback and frequent-subtree avoidance. RiskMiner (risk-seeking MCTS, arXiv 2402.07080) and AlphaCFG (grammar-aware MCTS, arXiv 2601.22119) exist; details not read. — [arXiv 2505.11122](https://arxiv.org/html/2505.11122v1); [AlphaCFG](https://www.arxiv.org/pdf/2601.22119)
- Alpha-GPT (Wang, Yuan, Zhou et al., arXiv 2308.00016): interactive human-AI alpha mining that turns quant ideas into formulas; described as a contrast to GP. — [IDEAS record](https://ideas.repec.org/p/arx/papers/2308.00016.html)
- Alpha2 (arXiv 2406.16505): deep RL building alphas as programs, reward includes performance and diversity. — [arXiv](https://arxiv.org/html/2406.16505v1)
- GP in these papers appears as a baseline (GPLearn, GP_top/GP_filter) and is reported to do worse than the new method, but baselines are set up by the same authors who propose the new method. AlphaAgent attributes GP's decay to overfitting. — sources above
- FactorMiner (arXiv 2602.14670): LLM agent with experience memory, "Correlation Red Sea" constraint for low redundancy; baselines Alpha101, GPLearn, AlphaForge, AlphaAgent; abstract mentions equities and (per a secondary summary) 64 Binance assets with 10-minute bars. Abstract gives no thresholds or trial counts. — [arXiv](https://arxiv.org/abs/2602.14670)

### Inferences
- Typical search budget is not a headline number in the papers: counts are either unreported (AlphaGen steps, AlphaForge zoo generation) or small for LLM loops (tens of loops, RD-Agent). RL/GP generate far more expressions than are reported; the "number of trials" for deflation must be taken from the platform's own logs of every evaluated expression.
- All reported out-of-sample numbers are one split of daily data with about 300-500 stocks and 10+ years; the user's ~300 weekly cross-sections correspond to far fewer independent time observations than the 2-year test windows used here (about 500 daily vs about 300 weekly, with larger overlap in 20-day labels).
- Redundancy control in the literature is a pairwise correlation cap (0.7 in AlphaGen filter baselines, a manual threshold in AlphaForge, IC 0.99 in RD-Agent, AST similarity in AlphaAgent); none of it is a statistical test of the survivors.

### Gaps
- Per-paper number of formulas actually evaluated, compute budgets (GPU hours) for AlphaGen/AlphaForge: not found in the text I could read.
- Independent replications or critiques of these papers: none found. No gplearn-specific critique found.
- MCTS, AlphaQCM, Alpha-GPT details (data, results): only abstracts seen.
- Whether any of these papers apply Deflated Sharpe, PBO, or FDR: not found in what was read (AlphaForge's checklist claims significance tests but none appear in the main text).

## 2. Learned factors without formulas (GKX, autoencoders, IPCA, Qlib zoo) and small-sample / crypto performance

### Takeaway
Gu-Kelly-Xiu-type ML needs large panels (about 30,000 US stocks, long monthly history). Evidence for small panels was not retrieved; the crypto ML cross-section evidence found says added model complexity gives limited incremental value.

### Cited Findings
- Gu, Kelly, Xiu (RFS 2020 / NBER w25398): reports high out-of-sample R2 relative to prior literature, with trees and neural nets best; all methods agree on a small dominant set of signals (momentum, liquidity, volatility). A secondary summary says a linear model with 900+ predictors overfits (negative OOS R2) and penalized/reduced versions give about 0.26% monthly R2; NN timing of S&P500 Sharpe 0.77 vs 0.51 static. A replication thesis notes about 30,000 US equities. — [NBER w25398](https://www.nber.org/papers/w25398.pdf); [AQR copy](https://www.aqr.com:443/-/media/AQR/Documents/Journal-Articles/Empirical-Asset-Pricing-in-Machine-Learning.pdf?sc_lang=en); [Mirova summary](https://www.research-center.mirova.com/en/research-library/Empirical-Asset-Pricing-via-Machine-Learning)
- Crypto: Cakici, Shahzad, Bedowska-Sojka, Zaremba (2024, Int. Rev. Financial Analysis): eight ML models on a large multi-coin, multi-exchange dataset; incremental value of complexity limited; most strategies remain profitable after costs; abnormal returns mainly from the long leg (per search summary). — [IDEAS](https://ideas.repec.org/a/eee/finana/v94y2024ics1057521924001765.html)
- Crypto asset-class paper (arXiv 2510.14435, data Jan 2015 to Mar 2025): argues a simple model with a few higher-order terms captures most of what black-box ML captures in the cross-section. — [arXiv](https://arxiv.org/pdf/2510.14435)
- EFMA 2022 characteristics paper: more than 4,000 crypto assets; momentum in largest-cap group, reversals in other size groups, plus value and network-adoption premia. — [EFMA PDF](https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2022-Rome/papers/EFMA%202022_stage-3032_question-Full%20Paper_id-231.pdf)
- Benchmark paper (found via search, arXiv 2408.01271) argues robust approaches are needed against overfitting in low signal-to-noise settings and that model ensembles help. — [arXiv](https://arxiv.org/pdf/2408.01271v1) (only a search snippet was read)

### Inferences
- With about 100 assets and about 300 weekly dates, a high-capacity learned model has very few independent observations; the cited crypto work supports preferring simple, regularized models, but this is an inference, not a tested result for that sample size.

### Gaps
- Not retrieved: Autoencoder Asset Pricing Models, IPCA, FactorVAE, AlphaNet, Qlib model zoo (LSTM, GRU, ALSTM, TRA, Transformer, TabNet, DoubleEnsemble) sample sizes and results; GKX's exact sample period and characteristic count (not confirmed in this session); published small-sample ML evidence.
- Sample sizes and exact findings of the crypto ML papers beyond the summaries above.

## 3. Automated feature engineering outside finance

### Takeaway
OpenFE bounds search with incremental-value estimation and coarse-to-fine pruning, i.e., candidates are scored and pruned, not statistically tested for multiplicity.

### Cited Findings
- OpenFE (ICML 2023): FeatureBoost estimates a new feature's incremental performance without retraining the model; a two-stage pruning (standalone, then interaction-based) cuts the candidate pool, justified by sparsity of effective features. Evaluated on ten benchmark datasets and two Kaggle competitions (features plus a simple model beat 99.3% and 99.6% of teams). — [PMLR](https://proceedings.mlr.press/v202/zhang23ay.html); [arXiv](https://arxiv.org/pdf/2211.12507)

### Inferences
- The transferable idea is evaluating a candidate by its incremental contribution to the existing set (as AlphaGen does) rather than standalone IC.

### Gaps
- featuretools and AutoFeat not searched.

## 4. Overfitting and multiple testing

### Takeaway
The sourced anchors: t > 3.0 for new factors (Harvey-Liu-Zhu), FWER bootstrap (Lucky Factors), PBO via CSCV, DSR where N must be the effective number of independent trials (clustering), and Thresholdout for holdout reuse. Search-based mining makes the trial count enormous and correlated, so it should be taken from logs and reduced by clustering.

### Cited Findings
- Harvey, Liu, Zhu (RFS 2016, 29(1) 5-68): multiple-testing framework; a newly discovered factor needs t > 3.0 rather than 2.0; based on 316 factors (counts vary by source; one gives 296). Considers correlation among tests and missing data; theory-backed factors may deserve leniency. — [NBER w20592](https://www.nber.org/papers/w20592.pdf); [CXO summary](https://www.cxoadvisory.com/big-ideas/taming-the-factor-zoo/)
- Harvey and Liu, "Lucky Factors" (JFE 2021, 141(2) 413-435, DOI 10.1016/j.jfineco.2021.04.014): bootstrap imposing the null of no cross-sectional explanatory power, controls family-wise error, sequentially identifies "true" factors, handles dependence. — [EconPapers](https://econpapers.repec.org/RePEc:eee:jfinec:v:141:y:2021:i:2:p:413-435)
- Bailey, Borwein, Lopez de Prado, Zhu, "The Probability of Backtest Overfitting" (J. Computational Finance 2017): CSCV splits the sample into equal blocks and evaluates all symmetric in-sample/out-of-sample block assignments; argues standard hold-out is unreliable for backtests. — [SSRN 2326253](https://papers.ssrn.com/abstract=2326253); [Risk.net](https://www.risk.net/journal-of-computational-finance/2471206/the-probability-of-backtest-overfitting)
- Bailey and Lopez de Prado, Deflated Sharpe Ratio (J. Portfolio Management 2014): corrects selection bias under multiple testing and non-normality; needs the number of trials and cross-trial Sharpe variance; trials overlap so raw counts overstate independence; Lopez de Prado (2018) proposes clustering strategies (e.g., ONC algorithm) and using the number of clusters as the estimate of independent trials. — [SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [Wikipedia](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio) (secondary)
- Dwork et al., reusable holdout (NeurIPS 2015, arXiv 1506.02629): Thresholdout lets the analyst query the holdout only through a noisy comparison of training and holdout means (differential privacy); the number of answerable queries grows exponentially in holdout size n while overfitting events stay at most quadratic in n. — [arXiv](https://arxiv.org/pdf/1506.02629); [NeurIPS](https://papers.neurips.cc/paper_files/paper/2015/file/bad5f33780c42f2588878a9d07405083-Paper.pdf)
- A 2026 crypto audit paper keeps proposal, deterministic audit, evaluation and holdout access separate and uses a one-time historical holdout; auditing lowered mean false-pass rate on null-signal paths from 0.2910 to 0.0625 (ten null paths). — [arXiv 2608.25348](https://arxiv.org/abs/2608.25348)

### Inferences
- For a GP/RL/LLM search, N for DSR/FDR should count every distinct expression scored (including those rejected by correlation filters and syntax-invalid ones that reached evaluation), then be reduced by clustering on realized factor-return or IC time series to an effective N, reporting both raw and effective counts. Parameter variants (windows) of one formula are correlated and cluster together.
- A holdout consulted after each search round is reused adaptively; treat it as spent once it influenced any decision, or use a query-limited protocol.
- With about 300 weekly dates the t > 3 hurdle is demanding: with an annualized IC-based Sharpe-like statistic, most candidates will not clear it, which is an honest outcome.

### Gaps
- White's Reality Check, Hansen's SPA, Romano-Wolf stepdown, Benjamini-Hochberg in factor discovery, Harvey-Liu "False (and Missed) Discoveries": no sources retrieved this session. DSR formula details and CSCV parameters (number of blocks) not verified. Purged/embargoed CV and CPCV from Lopez de Prado's book not retrieved. "Garden of forking paths" not sourced.

## 5. Practical protocols for small samples

### Takeaway
The sourced practice comes from the recent agent papers: freeze the protocol, split in time, bar the agent from touching gates, and confirm on data the search never saw. Practitioner guidance specific to short histories was not found.

### Cited Findings
- Constrained-LLM crypto paper (arXiv 2604.26747): candidate factors confined to a domain-specific language of point-in-time variables; the agent cannot change evaluation rules, data splits, or gate thresholds; deterministic engine enforces splits, selection gates, costs and portfolio tests; combined portfolio trained on 2020-2022 only and evaluated on 2024-2026 as pure out-of-sample; reports 44.55% annualized return, Sharpe 1.55 with 5 bps one-way cost; the number of candidates and any multiple-testing control were not stated in the abstract; market-cap-weighted version performs poorly, authors read the alpha as sitting in smaller, capacity-constrained tokens. — [arXiv](https://arxiv.org/abs/2604.26747) (abstract only)
- Point-in-time audit paper: pre-registered gapless data requirement failed (longest unrepaired intersection about 304.6 days), forcing a disclosed revision; 727 complete days split 436/145/146 train/validation/holdout; under matched budgets of valid candidates the audited adaptive agent matched random search; in the single holdout run every configuration had positive IC but negative net Sharpe after costs; authors explicitly claim no profitability. — [arXiv 2608.25348](https://arxiv.org/abs/2608.25348)
- AlphaAgent complexity/originality controls and RD-Agent's schema-only LLM view and de-duplication are the published economic/structural constraints on search. — [AlphaAgent](https://arxiv.org/html/2502.16789v2); [RD-Agent(Q)](https://arxiv.org/html/2505.15155v2)

### Inferences
- A matched-budget random-search baseline is a cheap, informative control: if the smart search does not beat random search at equal valid-candidate budget, the search machinery adds nothing (as that paper found).
- Pre-commit: search budget (max expressions), number of survivors, correlation cap, turnover/breadth minimums, DSL/operator set, split dates; log all evaluations; confirm survivors only on later data (forward/live), which for this platform means waiting for new weekly cross-sections.

### Gaps
- No practitioner source found that quantifies minimum history length, minimum breadth, or turnover limits for short samples.

## 6. Published evidence on automated alpha mining for crypto

### Takeaway
Few papers, all recent preprints or 2026 journal articles, unreplicated; the one with an explicit matched-budget design and holdout reports a negative result.

### Cited Findings
- 2604.26747 (daily crypto, 2020-2025 per search summary; OOS 2024-2026; Sharpe 1.55, 5 bps one-way) — see section 5. — [arXiv](https://arxiv.org/abs/2604.26747)
- FactorMiner (A-share plus 64 Binance assets, 10-minute bars, per search summary) — details unverified. — [arXiv](https://arxiv.org/abs/2602.14670)
- Chen and Qi, Applied Sciences 2026, DOI 10.3390/app16126231: LLM reviews GP expression trees to prune redundant or implausible branches; high-frequency crypto data; reports simpler factors with higher information ratio than baselines. — [CiteDrive](https://www.citedrive.com/en/discovery/llm-assisted-semantic-pruning-for-genetic-programming-based-alpha-factor-discovery/) (summary only)
- BTCUSDT perpetual-futures matched-budget study: no superiority over random search; positive IC but negative net Sharpe in holdout. — [arXiv 2608.25348](https://arxiv.org/abs/2608.25348)

### Inferences
- The two crypto studies point in opposite directions on net profitability; they differ in universe, frequency (daily cross-section vs 5-minute single asset) and design, so they are not directly comparable.

### Gaps
- Full texts, trial counts, and multiple-testing handling of the crypto papers not read; no independent replication found; no result tables retrieved for FactorMiner or the GP pruning paper.
