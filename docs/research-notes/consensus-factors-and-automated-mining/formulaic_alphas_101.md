# 101 Formulaic Alphas (Kakushadze 2016), Qlib Alpha158/Alpha360, Alpha191: operator vocabulary, per-alpha classification, empirical claims

Method note: the formulas below were extracted programmatically from the arXiv PDF text (https://arxiv.org/pdf/1601.00991, text dated December 9, 2015; arXiv lists v1 5 Jan 2016, v2 15 Mar 2016, v3 18 Mar 2016; Wilmott Magazine 2016(84) pp. 72-80). I did NOT diff v1/v2/v3. The input, operator, flag and lookback columns in the table were computed by script from those verbatim formula strings (lookback by a nested-window parser; see caveats in the table section). The "plain description" column is my own reading, not from the paper. Second-source cross-check was only partial (see "Transcription disagreements").

## Q1. What are the inputs and operators, and the paper's own definitions?

### Takeaway
The paper uses 7 data inputs (returns, open, close, high, low, volume, vwap) plus cap, adv{d} (average daily DOLLAR volume) and IndClass (binary industry classification), and a small operator set of roughly 25 functions/operators. The paper's definitions are given verbatim below; note a few quirks (adv is dollar volume; min/max with a window arg are ts_min/ts_max; non-integer windows are floored).

### Cited Findings
Source for everything in this section: [arXiv 1601.00991 PDF, Appendix A.1 "Functions and Operators" and A.2 "Input Data"](https://arxiv.org/pdf/1601.00991). The paper says "All expressions are case insensitive."

Operators (paper's wording, near-verbatim):
- abs(x), log(x), sign(x) = standard definitions; same for "+", "-", "*", "/", ">", "<", "==", "||", "x ? y : z".
- rank(x) = cross-sectional rank.
- delay(x, d) = value of x d days ago.
- correlation(x, y, d) = time-serial correlation of x and y for the past d days.
- covariance(x, y, d) = time-serial covariance of x and y for the past d days.
- scale(x, a) = rescaled x such that sum(abs(x)) = a (the default is a = 1).
- delta(x, d) = today's value of x minus the value of x d days ago.
- signedpower(x, a) = x^a (paper's definition; the name implies sign(x)*|x|^a in other libraries, but the paper writes plainly x^a).
- decay_linear(x, d) = weighted moving average over the past d days with linearly decaying weights d, d-1, ..., 1 (rescaled to sum up to 1).
- indneutralize(x, g) = x cross-sectionally neutralized against groups g (subindustries, industries, sectors, etc.), i.e., x is cross-sectionally demeaned within each group g.
- ts_{O}(x, d) = operator O applied across the time-series for the past d days; non-integer number of days d is converted to floor(d).
- ts_min(x, d), ts_max(x, d) = time-series min / max over the past d days.
- ts_argmax(x, d), ts_argmin(x, d) = which day ts_max(x, d) / ts_min(x, d) occurred on.
- ts_rank(x, d) = time-series rank in the past d days.
- min(x, d) = ts_min(x, d); max(x, d) = ts_max(x, d) (two-argument time-series versions).
- sum(x, d) = time-series sum over the past d days; product(x, d) = time-series product over the past d days; stddev(x, d) = moving time-series standard deviation over the past d days.
- Also used in formulas but not separately defined: "^" (power), "-1*" negation, "Sign" (capitalised variant), Ts_Rank/Ts_ArgMax/Ts_ArgMin capitalisation variants.

Inputs (paper's wording):
- returns = daily close-to-close returns; open, close, high, low, volume = standard definitions for daily price and volume data; vwap = daily volume-weighted average price; cap = market cap.
- adv{d} = average daily dollar volume for the past d days. (Dollar volume, not share volume.)
- IndClass = a generic placeholder for a binary industry classification such as GICS, BICS, NAICS, SIC, etc., in indneutralize(x, IndClass.level), where level = sector, industry, subindustry, etc. Multiple IndClass in the same alpha need not correspond to the same industry classification.
- The paper describes the alphas as mostly "price-volume" (daily close-to-close returns, open, close, high, low, volume and vwap) based, with "fundamental" input in some, including one alpha utilizing market cap, and a number of alphas employing some kind of a binary industry classification. Neutralization can be w.r.t. sectors, industries, subindustries, etc.
- The alphas are proprietary to WorldQuant LLC and used with permission; "delay-0" vs "delay-1" definitions: delay-0 means the time of the data used coincides with the time the alpha is traded; delay-1 means it is traded the day after the most recent data used. Only Alphas 42, 48, 53 and 54 are delay-0 (assumed traded at/near the close of the day computed); the rest are delay-1. ([arXiv PDF](https://arxiv.org/pdf/1601.00991), Section 2, footnote 11)
- An independent summary notes that many open-source versions use share volume rather than dollar volume for adv, contrary to the paper's definition — [coriva alpha101 overview](https://coriva.eu.org/en/alpha101-overview/).

### Inferences
- A "restricted daily expression language" needs at minimum: arithmetic and comparison, ternary, ts_* family (min, max, argmax, argmin, rank, sum, product, stddev, delay, delta, correlation, covariance, decay_linear), cross-sectional rank and scale, signedpower/^, abs/log/sign. indneutralize and cap are the only ones needing external reference data.
- Non-integer windows (e.g., 3.92795) must be floored per the paper's own rule; the many-decimal constants look machine-tuned (see Q2 counts).

### Gaps
- The paper does not define precisely how ts_rank is normalised (percentile vs integer rank), how rank ties are handled, whether rank is percentile in (0,1], or whether signedpower is sign-preserving. These are implementation choices left open.

## Q2. Per-alpha table (all 101) and summary counts

### Takeaway
Of the 101 alphas, 39 need nothing beyond OHLCV (+returns); 43 use vwap, 45 use adv{d}, 18 use indneutralize, exactly 1 (Alpha#56) uses cap. Only 13 are pure OHLCV with no cross-sectional rank/scale at all (the easiest to express in a per-asset time-series language); most require cross-sectional rank across a universe.

### Cited Findings
- Formulas: [arXiv 1601.00991 PDF, Appendix A.1](https://arxiv.org/pdf/1601.00991) (verbatim extract). Counts and column values (inputs/operators/flags/lookback) below are computed by me from those strings; they are derived facts, not claims by the paper.
- The paper states 80 of the 101 alphas are in production (not which) and that the alphas "are not toy alphas but real-life trading alphas used in production" ([arXiv PDF](https://arxiv.org/pdf/1601.00991), Section 4).
- Paper-stated classification examples only: Alpha#101 is a delay-1 momentum alpha; Alpha#42 is essentially a delay-0 mean-reversion alpha; Alphas 42, 48, 53, 54 are delay-0. The paper does NOT classify the other alphas as mean-reversion vs momentum and gives no counts; it says "In complex alphas elements of mean-reversion and momentum can be mixed, making them less distinct" ([arXiv PDF](https://arxiv.org/pdf/1601.00991), Section 2).

Column notes: "Cross-sec" = uses rank/scale/indneutralize (needs the whole universe on each date). "Cond/cmp" = contains ?:, <, >, == or ||. "Lookback d (approx)" = script-computed cumulative lookback, where nested windows add (delay/delta add d; other windowed ops add floor(d)-1; adv{d} counts as d-1); it is a conservative upper-ish estimate, treat as +-1-2 days. Alpha#1 uses `close` in the ternary branch with `stddev(returns,20)`, so lookback 20+5-ish. "Inputs" lists fields appearing in the formula; adv{d} implies volume*price history of d days.

Summary counts (computed):

| Category | Count | Alpha numbers |
|---|---|---|
| only close/returns (no volume/OHL/vwap/adv/cap/ind) | 10 | 1, 9, 10, 19, 24, 29, 34, 46, 49, 51 |
| close/returns + volume only (volume used; no OHL/vwap/adv/cap/ind) | 4 | 12, 13, 30, 45 |
| uses open/high/low (any) | 62 | 2, 3, 4, 5, 6, 8, 14, 15, 16, 18, 20, 22, 23, 25, 26, 28, 31, 33, 35, 36, 37, 38, 40, 41, 44, 47, 52, 53, 54, 55, 60, 62, 63, 64, 65, 66, 67, 68, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 82, 83, 85, 86, 88, 89, 90, 92, 95, 97, 98, 99, 100, 101 |
| pure OHLCV: no vwap/adv/cap/IndClass | 39 | 1, 2, 3, 4, 6, 8, 9, 10, 12, 13, 14, 15, 16, 18, 19, 20, 22, 23, 24, 26, 29, 30, 33, 34, 35, 37, 38, 40, 44, 45, 46, 49, 51, 52, 53, 54, 55, 60, 101 |
| pure OHLCV and no cross-sectional op (no rank/scale) | 13 | 6, 9, 12, 23, 24, 26, 35, 46, 49, 51, 53, 54, 101 |
| uses vwap | 43 | 5, 11, 25, 27, 32, 36, 41, 42, 47, 50, 57, 58, 59, 61, 62, 63, 64, 65, 66, 67, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 81, 83, 84, 86, 87, 89, 91, 93, 94, 96, 97, 98 |
| uses adv{d} | 45 | 7, 17, 21, 25, 28, 31, 36, 39, 43, 47, 61, 62, 63, 64, 65, 67, 68, 69, 70, 71, 72, 74, 75, 76, 77, 78, 79, 80, 81, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100 |
| uses cap | 1 | 56 |
| uses indneutralize (IndClass) | 18 | 48, 58, 59, 63, 67, 69, 70, 76, 79, 80, 82, 87, 89, 90, 91, 93, 97, 100 |
| uses volume field | 42 | 2, 3, 6, 7, 11, 12, 13, 14, 15, 16, 17, 21, 22, 26, 27, 30, 35, 36, 39, 40, 43, 44, 45, 47, 50, 52, 55, 58, 59, 60, 72, 74, 75, 78, 81, 82, 83, 85, 91, 96, 99, 100 |
| uses conditional or comparison operator | 24 | 1, 7, 9, 10, 21, 23, 24, 27, 46, 49, 51, 61, 62, 64, 65, 68, 74, 75, 79, 81, 86, 92, 95, 99 |
| needs vwap, adv, cap or IndClass (not pure OHLCV) | 62 | 5, 7, 11, 17, 21, 25, 27, 28, 31, 32, 36, 39, 41, 42, 43, 47, 48, 50, 56, 57, 58, 59, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100 |
| lookback >= 100d | 18 | 19, 24, 32, 36, 37, 39, 48, 52, 61, 63, 64, 71, 76, 79, 87, 93, 96, 97 |
| lookback <= 20d | 47 | 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 21, 22, 23, 25, 26, 27, 29, 30, 33, 34, 38, 40, 41, 42, 44, 46, 47, 49, 50, 51, 53, 54, 55, 56, 58, 60, 66, 73, 80, 83, 101 |
| non-integer / many-decimal window or weight constants | 40 | 58, 59, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99 |

Per-alpha table (101 rows):

| # | Formula (verbatim, arXiv PDF) | Inputs | Operators | IndNeut | cap | vwap | Cond/cmp | Cross-sec | Lookback d (approx) | Plain description (my reading) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `(rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) - 0.5)` | close,returns | rank, signedpower, ts_argmax, stddev |  |  |  | Y | Y | 23 | Rank of argmax position (5d) of squared (stddev-if-down-else-close); regime-conditioned recency of extremes |
| 2 | `(-1 * correlation(rank(delta(log(volume), 2)), rank(((close - open) / open)), 6))` | open,close,volume | rank, delta, correlation, log |  |  |  |  | Y | 7 | Negative 6d corr of ranked volume-change and ranked intraday return |
| 3 | `(-1 * correlation(rank(open), rank(volume), 10))` | open,volume | rank, correlation |  |  |  |  | Y | 9 | Negative 10d corr of ranked open and ranked volume |
| 4 | `(-1 * Ts_Rank(rank(low), 9))` | low | rank, ts_rank |  |  |  |  | Y | 8 | Negative ts-rank of cross-sectional rank of low (9d); reversal on lows |
| 5 | `(rank((open - (sum(vwap, 10) / 10))) * (-1 * abs(rank((close - vwap)))))` | open,close,vwap | rank, sum, abs |  |  | Y |  | Y | 9 | Open vs 10d mean vwap, scaled by -|rank(close-vwap)|; short-term reversion |
| 6 | `(-1 * correlation(open, volume, 10))` | open,volume | correlation |  |  |  |  |  | 9 | Negative 10d corr of open and volume |
| 7 | `((adv20 < volume) ? ((-1 * ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7))) : (-1 * 1))` | close,volume,adv20 | delta, ts_rank, abs, sign |  |  |  | Y |  | 66 | If volume>adv20: reversal on 7d change scaled by ts-rank of its magnitude, else -1 |
| 8 | `(-1 * rank(((sum(open, 5) * sum(returns, 5)) - delay((sum(open, 5) * sum(returns, 5)), 10))))` | open,returns | rank, delay, sum |  |  |  |  | Y | 14 | Negative rank of 10d change in (5d sum open x 5d sum returns); reversal |
| 9 | `((0 < ts_min(delta(close, 1), 5)) ? delta(close, 1) : ((ts_max(delta(close, 1), 5) < 0) ? delta(close, 1) : (-1 * delta(close, 1))))` | close | delta, ts_min, ts_max |  |  |  | Y |  | 5 | Conditional on 5d monotonicity of 1d price change: trend-follow if all up/all down, else reverse |
| 10 | `rank(((0 < ts_min(delta(close, 1), 4)) ? delta(close, 1) : ((ts_max(delta(close, 1), 4) < 0) ? delta(close, 1) : (-1 * delta(close, 1)))))` | close | rank, delta, ts_min, ts_max |  |  |  | Y | Y | 4 | Same as 9 with 4d window, cross-sectionally ranked |
| 11 | `((rank(ts_max((vwap - close), 3)) + rank(ts_min((vwap - close), 3))) * rank(delta(volume, 3)))` | close,volume,vwap | rank, delta, ts_min, ts_max |  |  | Y |  | Y | 3 | (rank 3d max + rank 3d min of vwap-close) x rank of 3d volume change; vwap/close reversion with volume |
| 12 | `(sign(delta(volume, 1)) * (-1 * delta(close, 1)))` | close,volume | delta, sign |  |  |  |  |  | 1 | Sign of volume change x negative price change; volume-conditioned reversal |
| 13 | `(-1 * rank(covariance(rank(close), rank(volume), 5)))` | close,volume | rank, covariance |  |  |  |  | Y | 4 | Negative rank of 5d covariance of ranked close and ranked volume |
| 14 | `((-1 * rank(delta(returns, 3))) * correlation(open, volume, 10))` | open,volume,returns | rank, delta, correlation |  |  |  |  | Y | 9 | Negative rank of 3d change in returns x 10d corr(open, volume) |
| 15 | `(-1 * sum(rank(correlation(rank(high), rank(volume), 3)), 3))` | high,volume | rank, correlation, sum |  |  |  |  | Y | 4 | Negative 3d sum of rank of 3d corr(rank high, rank volume) |
| 16 | `(-1 * rank(covariance(rank(high), rank(volume), 5)))` | high,volume | rank, covariance |  |  |  |  | Y | 4 | Negative rank of 5d covariance of ranked high and ranked volume |
| 17 | `(((-1 * rank(ts_rank(close, 10))) * rank(delta(delta(close, 1), 1))) * rank(ts_rank((volume / adv20), 5)))` | close,volume,adv20 | rank, delta, ts_rank |  |  |  |  | Y | 23 | Reversal: low ts-rank of close x acceleration (2nd diff) x volume-surge ts-rank |
| 18 | `(-1 * rank(((stddev(abs((close - open)), 5) + (close - open)) + correlation(close, open, 10))))` | open,close | rank, correlation, stddev, abs |  |  |  |  | Y | 9 | Negative rank of intraday-range vol + intraday return + 10d corr(close,open) |
| 19 | `((-1 * sign(((close - delay(close, 7)) + delta(close, 7)))) * (1 + rank((1 + sum(returns, 250)))))` | close,returns | rank, delay, delta, sum, sign |  |  |  |  | Y | 249 | Negative sign of 7d return x (1+rank of 250d cumulative return); reversal weighted by long-term performance |
| 20 | `(((-1 * rank((open - delay(high, 1)))) * rank((open - delay(close, 1)))) * rank((open - delay(low, 1))))` | open,high,low,close | rank, delay |  |  |  |  | Y | 1 | Product of ranked opening gaps vs prior high, close, low; gap reversal |
| 21 | `((((sum(close, 8) / 8) + stddev(close, 8)) < (sum(close, 2) / 2)) ? (-1 * 1) : (((sum(close, 2) / 2) < ((sum(close, 8) / 8) - stddev(close, 8))) ? 1 : (((1 < (volume / adv20)) \|\| ((volume / adv20) == 1)) ? 1 : (-1 * 1))))` | close,volume,adv20 | sum, stddev |  |  |  | Y |  | 19 | Piecewise +/-1 signal: 8d mean+-std band vs 2d mean, volume>=adv20 test |
| 22 | `(-1 * (delta(correlation(high, volume, 5), 5) * rank(stddev(close, 20))))` | high,close,volume | rank, delta, correlation, stddev |  |  |  |  | Y | 19 | Negative 5d change in 5d corr(high, volume) x rank of 20d close stddev |
| 23 | `(((sum(high, 20) / 20) < high) ? (-1 * delta(high, 2)) : 0)` | high | delta, sum |  |  |  | Y |  | 19 | If high above its 20d mean: negative 2d change in high, else 0 |
| 24 | `((((delta((sum(close, 100) / 100), 100) / delay(close, 100)) < 0.05) \|\| ((delta((sum(close, 100) / 100), 100) / delay(close, 100)) == 0.05)) ? (-1 * (close - ts_min(close, 100))) : (-1 * delta(close, 3)))` | close | delay, delta, ts_min, sum |  |  |  | Y |  | 199 | If 100d MA trend slow: negative distance from 100d low, else negative 3d change |
| 25 | `rank(((((-1 * returns) * adv20) * vwap) * (high - close)))` | high,close,returns,vwap,adv20 | rank |  |  | Y |  | Y | 19 | Rank of (-returns x adv20 x vwap x (high-close)); reversal scaled by dollar volume |
| 26 | `(-1 * ts_max(correlation(ts_rank(volume, 5), ts_rank(high, 5), 5), 3))` | high,volume | correlation, ts_max, ts_rank |  |  |  |  |  | 10 | Negative 3d max of 5d corr(ts-rank volume, ts-rank high) |
| 27 | `((0.5 < rank((sum(correlation(rank(volume), rank(vwap), 6), 2) / 2.0))) ? (-1 * 1) : 1)` | volume,vwap | rank, correlation, sum |  |  | Y | Y | Y | 6 | +/-1 flip on rank of 2d avg of 6d corr(rank volume, rank vwap) > 0.5 (output is binary) |
| 28 | `scale(((correlation(adv20, low, 5) + ((high + low) / 2)) - close))` | high,low,close,adv20 | correlation, scale |  |  |  |  | Y | 23 | Scaled (corr(adv20, low) + mid-price - close); intraday mean reversion |
| 29 | `(min(product(rank(rank(scale(log(sum(ts_min(rank(rank((-1 * rank(delta((close - 1), 5))))), 2), 1))))), 1), 5) + ts_rank(delay((-1 * returns), 6), 5))` | close,returns | rank, delay, delta, scale, ts_min, ts_rank, min, sum, product, log |  |  |  |  | Y | 10 | Nested rank/scale/log of delta(close,5) path, min(...,5) + ts-rank of lagged negative returns |
| 30 | `(((1.0 - rank(((sign((close - delay(close, 1))) + sign((delay(close, 1) - delay(close, 2)))) + sign((delay(close, 2) - delay(close, 3)))))) * sum(volume, 5)) / sum(volume, 20))` | close,volume | rank, delay, sum, sign |  |  |  |  | Y | 19 | (1 - rank of 3-day return-sign streak) x short/long volume ratio; reversal |
| 31 | `((rank(rank(rank(decay_linear((-1 * rank(rank(delta(close, 10)))), 10)))) + rank((-1 * delta(close, 3)))) + sign(scale(correlation(adv20, low, 12))))` | low,close,adv20 | rank, delta, correlation, scale, decay_linear, sign |  |  |  |  | Y | 30 | Decayed ranked 10d change + 3d reversal + sign of scaled corr(adv20, low, 12) |
| 32 | `(scale(((sum(close, 7) / 7) - close)) + (20 * scale(correlation(vwap, delay(close, 5), 230))))` | close,vwap | delay, correlation, scale, sum |  |  | Y |  | Y | 234 | Scaled (7d mean - close) + 20 x scaled 230d corr(vwap, close lagged 5) |
| 33 | `rank((-1 * ((1 - (open / close))^1)))` | open,close | rank, ^ |  |  |  |  | Y | 0 | Rank of -(1 - open/close); intraday reversal |
| 34 | `rank(((1 - rank((stddev(returns, 2) / stddev(returns, 5)))) + (1 - rank(delta(close, 1)))))` | close,returns | rank, delta, stddev |  |  |  |  | Y | 4 | Ranks of vol ratio (2d/5d stddev of returns) and 1d price change; vol contraction + reversal |
| 35 | `((Ts_Rank(volume, 32) * (1 - Ts_Rank(((close + high) - low), 16))) * (1 - Ts_Rank(returns, 32)))` | high,low,close,volume,returns | ts_rank |  |  |  |  |  | 31 | Volume ts-rank x (1 - ts-rank of close+high-low) x (1 - ts-rank of returns) |
| 36 | `(((((2.21 * rank(correlation((close - open), delay(volume, 1), 15))) + (0.7 * rank((open - close)))) + (0.73 * rank(Ts_Rank(delay((-1 * returns), 6), 5)))) + rank(abs(correlation(vwap, adv20, 6)))) + (0.6 * rank((((sum(close, 200) / 200) - open) * (close - open)))))` | open,close,volume,returns,vwap,adv20 | rank, delay, correlation, ts_rank, sum, abs |  |  | Y |  | Y | 199 | Weighted sum of 5 ranked components (corr, intraday return, lagged returns ts-rank, corr(vwap,adv20), distance from 200d mean) |
| 37 | `(rank(correlation(delay((open - close), 1), close, 200)) + rank((open - close)))` | open,close | rank, delay, correlation |  |  |  |  | Y | 200 | Rank 200d corr(lagged open-close, close) + rank(open-close) |
| 38 | `((-1 * rank(Ts_Rank(close, 10))) * rank((close / open)))` | open,close | rank, ts_rank |  |  |  |  | Y | 9 | Negative ts-rank of close (10d) x rank(close/open) |
| 39 | `((-1 * rank((delta(close, 7) * (1 - rank(decay_linear((volume / adv20), 9)))))) * (1 + rank(sum(returns, 250))))` | close,volume,returns,adv20 | rank, delta, decay_linear, sum |  |  |  |  | Y | 249 | Negative 7d change x (1 - decayed volume-surge rank) x (1 + rank 250d return) |
| 40 | `((-1 * rank(stddev(high, 10))) * correlation(high, volume, 10))` | high,volume | rank, correlation, stddev |  |  |  |  | Y | 9 | Negative rank of 10d stddev of high x 10d corr(high, volume) |
| 41 | `(((high * low)^0.5) - vwap)` | high,low,vwap | ^ |  |  | Y |  |  | 0 | Geometric mean of high and low minus vwap |
| 42 | `(rank((vwap - close)) / rank((vwap + close)))` | close,vwap | rank |  |  | Y |  | Y | 0 | rank(vwap-close)/rank(vwap+close); delay-0 mean reversion near close (paper) |
| 43 | `(ts_rank((volume / adv20), 20) * ts_rank((-1 * delta(close, 7)), 8))` | close,volume,adv20 | delta, ts_rank |  |  |  |  |  | 38 | Volume-surge ts-rank x ts-rank of negative 7d change |
| 44 | `(-1 * correlation(high, rank(volume), 5))` | high,volume | rank, correlation |  |  |  |  | Y | 4 | Negative 5d corr(high, rank volume) |
| 45 | `(-1 * ((rank((sum(delay(close, 5), 20) / 20)) * correlation(close, volume, 2)) * rank(correlation(sum(close, 5), sum(close, 20), 2))))` | close,volume | rank, delay, correlation, sum |  |  |  |  | Y | 24 | Negative rank(lagged 20d mean) x 2d corr(close, volume) x rank of 2d corr(sum5,sum20) |
| 46 | `((0.25 < (((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10))) ? (-1 * 1) : (((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < 0) ? 1 : ((-1 * 1) * (close - delay(close, 1)))))` | close | delay |  |  |  | Y |  | 20 | Piecewise on price curvature (20-10-0 days): +/-1 or negative 1d change |
| 47 | `((((rank((1 / close)) * volume) / adv20) * ((high * rank((high - close))) / (sum(high, 5) / 5))) - rank((vwap - delay(vwap, 5))))` | high,close,volume,vwap,adv20 | rank, delay, sum |  |  | Y |  | Y | 19 | Rank(1/close) x volume/adv20 x high-rank/avg-high minus rank of 5d vwap change |
| 48 | `(indneutralize(((correlation(delta(close, 1), delta(delay(close, 1), 1), 250) * delta(close, 1)) / close), IndClass.subindustry) / sum(((delta(close, 1) / delay(close, 1))^2), 250))` | close | delay, delta, correlation, indneutralize, sum, ^ | Y |  |  |  | Y | 251 | Subindustry-neutralized autocorr-weighted 1d change normalized by 250d sum of squared returns (delay-0, paper) |
| 49 | `(((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < (-1 * 0.1)) ? 1 : ((-1 * 1) * (close - delay(close, 1))))` | close | delay |  |  |  | Y |  | 20 | Curvature (as 46) < -0.1 then 1 else negative 1d change |
| 50 | `(-1 * ts_max(rank(correlation(rank(volume), rank(vwap), 5)), 5))` | volume,vwap | rank, correlation, ts_max |  |  | Y |  | Y | 8 | Negative 5d max of rank of 5d corr(rank volume, rank vwap) |
| 51 | `(((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < (-1 * 0.05)) ? 1 : ((-1 * 1) * (close - delay(close, 1))))` | close | delay |  |  |  | Y |  | 20 | As 49 with threshold -0.05 |
| 52 | `((((-1 * ts_min(low, 5)) + delay(ts_min(low, 5), 5)) * rank(((sum(returns, 240) - sum(returns, 20)) / 220))) * ts_rank(volume, 5))` | low,volume,returns | rank, delay, ts_min, ts_rank, sum |  |  |  |  | Y | 239 | Change in 5d low-min x rank of (240d - 20d return) x volume ts-rank |
| 53 | `(-1 * delta((((close - low) - (high - close)) / (close - low)), 9))` | high,low,close | delta |  |  |  |  |  | 9 | Negative 9d change of close-location value ((c-l)-(h-c))/(c-l) (delay-0, paper) |
| 54 | `((-1 * ((low - close) * (open^5))) / ((low - high) * (close^5)))` | open,high,low,close | ^ |  |  |  |  |  | 0 | -(low-close)*open^5 / ((low-high)*close^5); intraday structure (delay-0, paper) |
| 55 | `(-1 * correlation(rank(((close - ts_min(low, 12)) / (ts_max(high, 12) - ts_min(low, 12)))), rank(volume), 6))` | high,low,close,volume | rank, correlation, ts_min, ts_max |  |  |  |  | Y | 16 | Negative 6d corr of rank of stochastic %K (12d) and rank volume |
| 56 | `(0 - (1 * (rank((sum(returns, 10) / sum(sum(returns, 2), 3))) * rank((returns * cap)))))` | returns,cap | rank, sum |  | Y |  |  | Y | 9 | Rank of 10d return ratio x rank of (returns x market cap) |
| 57 | `(0 - (1 * ((close - vwap) / decay_linear(rank(ts_argmax(close, 30)), 2))))` | close,vwap | rank, decay_linear, ts_argmax |  |  | Y |  | Y | 30 | -(close-vwap)/decay_linear(rank(argmax close 30d), 2) |
| 58 | `(-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, IndClass.sector), volume, 3.92795), 7.89291), 5.50322))` | volume,vwap | correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 12 | Negative ts-rank of decayed corr(sector-neutral vwap, volume) |
| 59 | `(-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(((vwap * 0.728317) + (vwap * (1 - 0.728317))), IndClass.industry), volume, 4.25197), 16.2289), 8.19648))` | volume,vwap | correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 25 | As 58 with industry neutralization (vwap blend degenerates to vwap as published) |
| 60 | `(0 - (1 * ((2 * scale(rank(((((close - low) - (high - close)) / (high - low)) * volume)))) - scale(rank(ts_argmax(close, 10))))))` | high,low,close,volume | rank, scale, ts_argmax |  |  |  |  | Y | 9 | -(2 x scaled rank of close-location x volume - scaled rank of 10d argmax close) |
| 61 | `(rank((vwap - ts_min(vwap, 16.1219))) < rank(correlation(vwap, adv180, 17.9282)))` | ,vwap,adv180 | rank, correlation, ts_min |  |  | Y | Y | Y | 195 | Boolean: rank(vwap - 16d min vwap) < rank corr(vwap, adv180, 18) |
| 62 | `((rank(correlation(vwap, sum(adv20, 22.4101), 9.91009)) < rank(((rank(open) + rank(open)) < (rank(((high + low) / 2)) + rank(high))))) * -1)` | open,high,low,vwap,adv20 | rank, correlation, sum |  |  | Y | Y | Y | 48 | Boolean compare of rank corr(vwap, sum adv20) with open/mid/high rank structure, negated |
| 63 | `((rank(decay_linear(delta(IndNeutralize(close, IndClass.industry), 2.25164), 8.22237)) - rank(decay_linear(correlation(((vwap * 0.318108) + (open * (1 - 0.318108))), sum(adv180, 37.2467), 13.557), 12.2883))) * -1)` | open,close,vwap,adv180 | rank, delta, correlation, decay_linear, indneutralize, sum | Y |  | Y |  | Y | 238 | Industry-neutral close change decay minus corr(vwap/open blend, adv180 sum) decay, negated |
| 64 | `((rank(correlation(sum(((open * 0.178404) + (low * (1 - 0.178404))), 12.7054), sum(adv120, 12.7054), 16.6208)) < rank(delta(((((high + low) / 2) * 0.178404) + (vwap * (1 - 0.178404))), 3.69741))) * -1)` | open,high,low,vwap,adv120 | rank, delta, correlation, sum |  |  | Y | Y | Y | 145 | Boolean: rank corr(open/low blend sums, adv120 sums) vs rank of mid/vwap blend change, negated |
| 65 | `((rank(correlation(((open * 0.00817205) + (vwap * (1 - 0.00817205))), sum(adv60, 8.6911), 6.40374)) < rank((open - ts_min(open, 13.635)))) * -1)` | open,vwap,adv60 | rank, correlation, ts_min, sum |  |  | Y | Y | Y | 71 | Boolean: rank corr(open/vwap blend, adv60 sum) vs rank(open - 13d min open), negated |
| 66 | `((rank(decay_linear(delta(vwap, 3.51013), 7.23052)) + Ts_Rank(decay_linear(((((low * 0.96633) + (low * (1 - 0.96633))) - vwap) / (open - ((high + low) / 2))), 11.4157), 6.72611)) * -1)` | open,high,low,vwap | rank, delta, decay_linear, ts_rank |  |  | Y |  | Y | 15 | Decay of vwap change + ts-rank decayed (low - vwap)/(open - mid), negated (low blend degenerates) |
| 67 | `((rank((high - ts_min(high, 2.14593)))^rank(correlation(IndNeutralize(vwap, IndClass.sector), IndNeutralize(adv20, IndClass.subindustry), 6.02936))) * -1)` | high,vwap,adv20 | rank, correlation, indneutralize, ts_min, ^ | Y |  | Y |  | Y | 24 | Rank(high - 2d min high)^rank corr(sector-neutral vwap, subindustry-neutral adv20), negated |
| 68 | `((Ts_Rank(correlation(rank(high), rank(adv15), 8.91644), 13.9333) < rank(delta(((close * 0.518371) + (low * (1 - 0.518371))), 1.06157))) * -1)` | high,low,close,adv15 | rank, delta, correlation, ts_rank |  |  |  | Y | Y | 33 | Boolean: ts-rank corr(rank high, rank adv15) vs rank change of close/low blend, negated |
| 69 | `((rank(ts_max(delta(IndNeutralize(vwap, IndClass.industry), 2.72412), 4.79344))^Ts_Rank(correlation(((close * 0.490655) + (vwap * (1 - 0.490655))), adv20, 4.92416), 9.0615)) * -1)` | close,vwap,adv20 | rank, delta, correlation, indneutralize, ts_max, ts_rank, ^ | Y |  | Y |  | Y | 30 | Rank of max of industry-neutral vwap change ^ ts-rank corr(close/vwap blend, adv20), negated |
| 70 | `((rank(delta(vwap, 1.29456))^Ts_Rank(correlation(IndNeutralize(close, IndClass.industry), adv50, 17.8256), 17.9171)) * -1)` | close,vwap,adv50 | rank, delta, correlation, indneutralize, ts_rank, ^ | Y |  | Y |  | Y | 81 | Rank(vwap change)^ts-rank corr(industry-neutral close, adv50), negated |
| 71 | `max(Ts_Rank(decay_linear(correlation(Ts_Rank(close, 3.43976), Ts_Rank(adv180, 12.0647), 18.0175), 4.20501), 15.6948), Ts_Rank(decay_linear((rank(((low + open) - (vwap + vwap)))^2), 16.4662), 4.4388))` | open,low,close,vwap,adv180 | rank, correlation, decay_linear, ts_rank, max, ^ |  |  | Y |  | Y | 224 | Max of ts-rank decayed corr(ts-rank close, ts-rank adv180) and decayed squared rank of (low+open-2 vwap) |
| 72 | `(rank(decay_linear(correlation(((high + low) / 2), adv40, 8.93345), 10.1519)) / rank(decay_linear(correlation(Ts_Rank(vwap, 3.72469), Ts_Rank(volume, 18.5188), 6.86671), 2.95011)))` | high,low,volume,vwap,adv40 | rank, correlation, decay_linear, ts_rank |  |  | Y |  | Y | 55 | Rank decayed corr(mid, adv40) / rank decayed corr(ts-rank vwap, ts-rank volume) |
| 73 | `(max(rank(decay_linear(delta(vwap, 4.72775), 2.91864)), Ts_Rank(decay_linear(((delta(((open * 0.147155) + (low * (1 - 0.147155))), 2.03608) / ((open * 0.147155) + (low * (1 - 0.147155)))) * -1), 3.33829), 16.7411)) * -1)` | open,low,vwap | rank, delta, decay_linear, ts_rank, max |  |  | Y |  | Y | 19 | Max of decayed vwap-change rank and ts-rank decayed negative relative change of open/low blend, negated |
| 74 | `((rank(correlation(close, sum(adv30, 37.4843), 15.1365)) < rank(correlation(rank(((high * 0.0261661) + (vwap * (1 - 0.0261661)))), rank(volume), 11.4791))) * -1)` | high,close,volume,vwap,adv30 | rank, correlation, sum |  |  | Y | Y | Y | 79 | Boolean: rank corr(close, adv30 sum) vs rank corr(rank high/vwap blend, rank volume), negated |
| 75 | `(rank(correlation(vwap, volume, 4.24304)) < rank(correlation(rank(low), rank(adv50), 12.4413)))` | low,volume,vwap,adv50 | rank, correlation |  |  | Y | Y | Y | 60 | Boolean: rank corr(vwap, volume) < rank corr(rank low, rank adv50) |
| 76 | `(max(rank(decay_linear(delta(vwap, 1.24383), 11.8259)), Ts_Rank(decay_linear(Ts_Rank(correlation(IndNeutralize(low, IndClass.sector), adv81, 8.14941), 19.569), 17.1543), 19.383)) * -1)` | low,vwap,adv81 | rank, delta, correlation, decay_linear, indneutralize, ts_rank, max | Y |  | Y |  | Y | 139 | Max of decayed vwap change and ts-rank decayed ts-rank corr(sector-neutral low, adv81), negated |
| 77 | `min(rank(decay_linear(((((high + low) / 2) + high) - (vwap + high)), 20.0451)), rank(decay_linear(correlation(((high + low) / 2), adv40, 3.1614), 5.64125)))` | high,low,vwap,adv40 | rank, correlation, decay_linear, min |  |  | Y |  | Y | 45 | Min of rank decayed (mid+high-vwap-high) and rank decayed corr(mid, adv40) |
| 78 | `(rank(correlation(sum(((low * 0.352233) + (vwap * (1 - 0.352233))), 19.7428), sum(adv40, 19.7428), 6.83313))^rank(correlation(rank(vwap), rank(volume), 5.77492)))` | low,volume,vwap,adv40 | rank, correlation, sum, ^ |  |  | Y |  | Y | 62 | Rank corr(low/vwap blend sum, adv40 sum) ^ rank corr(rank vwap, rank volume) |
| 79 | `(rank(delta(IndNeutralize(((close * 0.60733) + (open * (1 - 0.60733))), IndClass.sector), 1.23438)) < rank(correlation(Ts_Rank(vwap, 3.60973), Ts_Rank(adv150, 9.18637), 14.6644)))` | open,close,vwap,adv150 | rank, delta, correlation, indneutralize, ts_rank | Y |  | Y | Y | Y | 170 | Boolean: rank change of sector-neutral close/open blend vs rank corr(ts-rank vwap, ts-rank adv150) |
| 80 | `((rank(Sign(delta(IndNeutralize(((open * 0.868128) + (high * (1 - 0.868128))), IndClass.industry), 4.04545)))^Ts_Rank(correlation(high, adv10, 5.11456), 5.53756)) * -1)` | open,high,adv10 | rank, delta, correlation, indneutralize, ts_rank, sign, ^ | Y |  |  |  | Y | 17 | Rank sign of industry-neutral open/high blend change ^ ts-rank corr(high, adv10), negated |
| 81 | `((rank(Log(product(rank((rank(correlation(vwap, sum(adv10, 49.6054), 8.47743))^4)), 14.9655))) < rank(correlation(rank(vwap), rank(volume), 5.07914))) * -1)` | volume,vwap,adv10 | rank, correlation, sum, product, log, ^ |  |  | Y | Y | Y | 77 | Boolean: rank log product of rank^4 corr(vwap, sum adv10) vs rank corr(rank vwap, rank volume), negated |
| 82 | `(min(rank(decay_linear(delta(open, 1.46063), 14.8717)), Ts_Rank(decay_linear(correlation(IndNeutralize(volume, IndClass.sector), ((open * 0.634196) + (open * (1 - 0.634196))), 17.4842), 6.92131), 13.4283)) * -1)` | open,volume | rank, delta, correlation, decay_linear, indneutralize, ts_rank, min | Y |  |  |  | Y | 33 | Min of decayed open change and ts-rank decayed corr(sector-neutral volume, open), negated |
| 83 | `((rank(delay(((high - low) / (sum(close, 5) / 5)), 2)) * rank(rank(volume))) / (((high - low) / (sum(close, 5) / 5)) / (vwap - close)))` | high,low,close,volume,vwap | rank, delay, sum |  |  | Y |  | Y | 6 | Rank delayed range/MA5 x rank rank volume / ((range/MA5)/(vwap-close)) |
| 84 | `SignedPower(Ts_Rank((vwap - ts_max(vwap, 15.3217)), 20.7127), delta(close, 4.96796))` | close,vwap | delta, signedpower, ts_max, ts_rank |  |  | Y |  |  | 33 | SignedPower of ts-rank(vwap - 15d max vwap, 21) with exponent delta(close,5) |
| 85 | `(rank(correlation(((high * 0.876703) + (close * (1 - 0.876703))), adv30, 9.61331))^rank(correlation(Ts_Rank(((high + low) / 2), 3.70596), Ts_Rank(volume, 10.1595), 7.11408)))` | high,low,close,volume,adv30 | rank, correlation, ts_rank, ^ |  |  |  |  | Y | 37 | Rank corr(high/close blend, adv30) ^ rank corr(ts-rank mid, ts-rank volume) |
| 86 | `((Ts_Rank(correlation(close, sum(adv20, 14.7444), 6.00049), 20.4195) < rank(((open + close) - (vwap + open)))) * -1)` | open,close,vwap,adv20 | rank, correlation, ts_rank, sum |  |  | Y | Y | Y | 56 | Boolean: ts-rank corr(close, sum adv20) vs rank(close - vwap), negated |
| 87 | `(max(rank(decay_linear(delta(((close * 0.369701) + (vwap * (1 - 0.369701))), 1.91233), 2.65461)), Ts_Rank(decay_linear(abs(correlation(IndNeutralize(adv81, IndClass.industry), close, 13.4132)), 4.89768), 14.4535)) * -1)` | close,vwap,adv81 | rank, delta, correlation, decay_linear, indneutralize, ts_rank, max, abs | Y |  | Y |  | Y | 108 | Max of decayed vwap/close blend change rank and ts-rank decayed |corr(industry-neutral adv81, close)|, negated |
| 88 | `min(rank(decay_linear(((rank(open) + rank(low)) - (rank(high) + rank(close))), 8.06882)), Ts_Rank(decay_linear(correlation(Ts_Rank(close, 8.44728), Ts_Rank(adv60, 20.6966), 8.01266), 6.65053), 2.61957))` | open,high,low,close,adv60 | rank, correlation, decay_linear, ts_rank, min |  |  |  |  | Y | 91 | Min of decayed rank(open)+rank(low)-rank(high)-rank(close) and ts-rank decayed corr(ts-rank close, ts-rank adv60) |
| 89 | `(Ts_Rank(decay_linear(correlation(((low * 0.967285) + (low * (1 - 0.967285))), adv10, 6.94279), 5.51607), 3.79744) - Ts_Rank(decay_linear(delta(IndNeutralize(vwap, IndClass.industry), 3.48158), 10.1466), 15.3012))` | low,vwap,adv10 | delta, correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 26 | Ts-rank decayed corr(low, adv10) minus ts-rank decayed industry-neutral vwap change |
| 90 | `((rank((close - ts_max(close, 4.66719)))^Ts_Rank(correlation(IndNeutralize(adv40, IndClass.subindustry), low, 5.38375), 3.21856)) * -1)` | low,close,adv40 | rank, correlation, indneutralize, ts_max, ts_rank, ^ | Y |  |  |  | Y | 45 | Rank(close - 5d max close) ^ ts-rank corr(subindustry-neutral adv40, low), negated |
| 91 | `((Ts_Rank(decay_linear(decay_linear(correlation(IndNeutralize(close, IndClass.industry), volume, 9.74928), 16.398), 3.83219), 4.8667) - rank(decay_linear(correlation(vwap, adv30, 4.01303), 2.6809))) * -1)` | close,volume,vwap,adv30 | rank, correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 33 | Ts-rank double-decayed corr(industry-neutral close, volume) minus rank decayed corr(vwap, adv30), negated |
| 92 | `min(Ts_Rank(decay_linear(((((high + low) / 2) + close) < (low + open)), 14.7221), 18.8683), Ts_Rank(decay_linear(correlation(rank(low), rank(adv30), 7.58555), 6.94024), 6.80584))` | open,high,low,close,adv30 | rank, correlation, decay_linear, ts_rank, min |  |  |  | Y | Y | 45 | Min of ts-rank decayed boolean (mid+close < low+open) and ts-rank decayed corr(rank low, rank adv30) |
| 93 | `(Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, IndClass.industry), adv81, 17.4193), 19.848), 7.54455) / rank(decay_linear(delta(((close * 0.524434) + (vwap * (1 - 0.524434))), 2.77377), 16.2664)))` | close,vwap,adv81 | rank, delta, correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 120 | Ts-rank decayed corr(industry-neutral vwap, adv81) / rank decayed change of close/vwap blend |
| 94 | `((rank((vwap - ts_min(vwap, 11.5783)))^Ts_Rank(correlation(Ts_Rank(vwap, 19.6462), Ts_Rank(adv60, 4.02992), 18.0926), 2.70756)) * -1)` | ,vwap,adv60 | rank, correlation, ts_min, ts_rank, ^ |  |  | Y |  | Y | 80 | Rank(vwap - 12d min vwap) ^ ts-rank corr(ts-rank vwap, ts-rank adv60), negated |
| 95 | `(rank((open - ts_min(open, 12.4105))) < Ts_Rank((rank(correlation(sum(((high + low) / 2), 19.1351), sum(adv40, 19.1351), 12.8742))^5), 11.7584))` | open,high,low,adv40 | rank, correlation, ts_min, ts_rank, sum, ^ |  |  |  | Y | Y | 78 | Boolean: rank(open - 12d min open) < ts-rank of rank^5 corr(mid sum, adv40 sum) |
| 96 | `(max(Ts_Rank(decay_linear(correlation(rank(vwap), rank(volume), 3.83878), 4.16783), 8.38151), Ts_Rank(decay_linear(Ts_ArgMax(correlation(Ts_Rank(close, 7.45404), Ts_Rank(adv60, 4.13242), 3.65459), 12.6556), 14.0365), 13.4143)) * -1)` | close,volume,vwap,adv60 | rank, correlation, decay_linear, ts_argmax, ts_rank, max |  |  | Y |  | Y | 100 | Max of ts-rank decayed corr(rank vwap, rank volume) and ts-rank decayed argmax of corr, negated |
| 97 | `((rank(decay_linear(delta(IndNeutralize(((low * 0.721001) + (vwap * (1 - 0.721001))), IndClass.industry), 3.3705), 20.4523)) - Ts_Rank(decay_linear(Ts_Rank(correlation(Ts_Rank(low, 7.87871), Ts_Rank(adv60, 17.255), 4.97547), 18.5925), 15.7152), 6.71659)) * -1)` | low,vwap,adv60 | rank, delta, correlation, decay_linear, indneutralize, ts_rank | Y |  | Y |  | Y | 114 | Rank decayed industry-neutral low/vwap change minus ts-rank decayed ts-rank corr, negated |
| 98 | `(rank(decay_linear(correlation(vwap, sum(adv5, 26.4719), 4.58418), 7.18088)) - rank(decay_linear(Ts_Rank(Ts_ArgMin(correlation(rank(open), rank(adv15), 20.8187), 8.62571), 6.95668), 8.07206)))` | open,vwap,adv5,adv15 | rank, correlation, decay_linear, ts_argmin, ts_rank, sum |  |  | Y |  | Y | 52 | Rank decayed corr(vwap, adv5 sum) minus rank decayed ts-rank argmin of corr(rank open, rank adv15) |
| 99 | `((rank(correlation(sum(((high + low) / 2), 19.8975), sum(adv60, 19.8975), 8.8136)) < rank(correlation(low, volume, 6.28259))) * -1)` | high,low,volume,adv60 | rank, correlation, sum |  |  |  | Y | Y | 84 | Boolean: rank corr(mid sum, adv60 sum) < rank corr(low, volume), negated |
| 100 | `(0 - (1 * (((1.5 * scale(indneutralize(indneutralize(rank(((((close - low) - (high - close)) / (high - low)) * volume)), IndClass.subindustry), IndClass.subindustry))) - scale(indneutralize((correlation(close, rank(adv20), 5) - rank(ts_argmin(close, 30))), IndClass.subindustry))) * (volume / adv20))))` | high,low,close,volume,adv20 | rank, correlation, scale, indneutralize, ts_argmin | Y |  |  |  | Y | 29 | Industry-neutralized scaled close-location x volume rank minus scaled corr/argmin term, x volume/adv20, negated |
| 101 | `((close - open) / ((high - low) + .001))` | open,high,low,close |  |  |  |  |  |  | 0 | (close-open)/((high-low)+.001); intraday momentum (delay-1, paper) |

### Inferences
- Expressibility in a restricted daily expression language (my analysis): (a) trivially expressible per-asset, no cross-section: 6, 9, 12, 23, 24, 26, 35, 46, 49, 51, 53, 54, 101 (13 alphas). (b) pure OHLCV but needs cross-sectional rank/scale over a universe (26 more; 39 total pure OHLCV). (c) need vwap but no adv/cap/IndClass: 5, 11, 32, 41, 42, 50, 57, 83, 84 etc. (derivable from quote_volume/volume; see Q6). (d) need adv{d} (45, mostly the 61-99 block): expressible if adv = rolling mean of dollar volume. (e) need IndClass (18: 48, 58, 59, 63, 67, 69, 70, 76, 79, 80, 82, 87, 89, 90, 91, 93, 97, 100): not expressible without a sector/industry map; neutralization could be replaced by a crude substitute (e.g., demean over the whole universe or over a crypto sector tagging) but that is a different alpha. (f) need cap: only 56 (market cap; crypto circulating-supply data would be a separate source).
- The 61-99 block (machine-looking decimals: 3.92795, 0.728317, ...) has 40 alphas with many-decimal constants; the author gives no rationale, so they look like numerically tuned parameters; after flooring they become ordinary integer windows.
- Several alphas are logically degenerate as published (verified from the verbatim text): in 59 `(vwap*0.728317)+(vwap*(1-0.728317))` = vwap; in 66 and 89 `(low*w)+(low*(1-w))` = low; in 82 `(open*w)+(open*(1-w))` = open. Alpha#27 returns only +1/-1.
- Delay-0 alphas (42, 48, 53, 54) need same-day close data and execution at the close; in a daily-bar backtest they are look-ahead unless the signal is traded at the same bar's close.

### Gaps
- No independent per-alpha momentum vs mean-reversion count exists in the paper; I did not find an authoritative one. A coarse count would have to be my own judgement (most formulas are negated returns/correlations, i.e., reversal-leaning, but this is not sourced).
- Lookback values are script estimates, not from the paper.

## Q2b. Transcription disagreements between sources

### Takeaway
The primary source is the arXiv PDF; no formula-level disagreement was found between it and the comment lines of the one public transcription I could inspect (yli188), but my cross-check was only done on a subset (1, 9, 10, 21, 27, 29, 48, 56, 58, 59, 66, 73, 82, 89, 92, 100) via a summarising fetch, not a full byte diff. Public CODE implementations deviate from the paper in several places.

### Cited Findings
- yli188 `101Alpha_code_1.py` (comment lines = paper formulas): implements 81 of 101; 20 are stubs/comments (48, 56, 58, 59, 63, 67, 69, 70, 76, 79, 80, 82, 87, 89, 90, 91, 93, 97, 100 etc.) because they need IndNeutralize or cap. Its code deviates from the paper in: Alpha#1 (drops the "-0.5"), #10 (drops outer rank), #21 (second condition inverted, middle branch missing), #27 (all outputs become 1), #29 (ts_sum/ts_min substitution), #56 (commented out; uses cap), #66/#73/#92 (windows rounded to integers differently), and its `rank()` uses per-column time-series ranking rather than cross-sectional unless the axis=1 variant is used — [yli188 code](https://raw.githubusercontent.com/yli188/WorldQuant_alpha101_code/master/101Alpha_code_1.py) (via summarising fetch; not independently diffed by me).
- coriva.eu.org's overview table lists IndNeutralize in 25 alphas (and text says 26), vwap in 23, and says Alpha#9's two trend branches "use ts_rank"; these conflict with the verbatim paper text, in which IndNeutralize appears in 18 alphas (my count), vwap in 43, and Alpha#9 uses delta(close,1) in all three branches — [coriva overview](https://coriva.eu.org/en/alpha101-overview/) vs [arXiv PDF](https://arxiv.org/pdf/1601.00991). I judge the paper text authoritative; coriva's table is unreliable.
- No page I fetched reproduced a different formula text for any alpha from the paper's PDF. Not found: a Wilmott-print vs arXiv diff.

### Inferences
- When porting, derive the formula from the paper (not from code repos) and test on synthetic data for alphas 1, 10, 21, 27, 29, 56.

### Gaps
- Full formula-by-formula diff against a second independent transcription (e.g., DolphinDB wq101alpha, Jansen's ML4T library) was not completed within budget (a Jansen notebook URL guess returned 404). v1/v2/v3 differences of the arXiv paper were not checked.

## Q3. What does the paper report about holding period, correlations, turnover, volatility, and caveats?

### Takeaway
Average holding period (1/turnover) is about 0.6 to 6.4 days; average pairwise correlation is 15.9% (median 14.3%); returns scale with volatility (exponent about 0.76) but show no significant dependence on turnover; performance figures are gross of costs.

### Cited Findings
All from [arXiv PDF](https://arxiv.org/pdf/1601.00991) Sections 1-4, Tables 1-5:
- Data: proprietary WorldQuant data, Jan 4, 2010 to Dec 31, 2013; 1,006 daily observations; Sharpe ratio annualised from daily; turnover = daily dollar volume traded / book.
- Table 1: annualized Sharpe min 1.238, median 2.224, mean 2.265, max 4.162; daily turnover min 0.1571, median 0.4752, mean 0.5456, max 1.604; holding period 1/turnover min 0.6235, 1st quartile 1.545, median 2.104, mean 2.391, max 6.365 days. Statement: "The performance figures are exclusive of any trading or transaction costs, price impact, etc."
- Average (median) pairwise correlation 15.9% (14.3%).
- Return vs volatility: ln(R) regressed on ln(sigma): slope 0.761 (s.e. 0.046, t = 16.65), R^2 0.737 (Table 2). Adding ln(turnover): turnover coefficient -0.023 (s.e. 0.040, t = -0.57), i.e., not significant (Table 3).
- Turnover explains little of alpha correlations: regression of pairwise correlations on ln-turnover terms has R^2 about 0.0127 (Table 4); but ln(sigma) vs ln(turnover) shows a weak positive link (slope 0.368, R^2 0.228, Table 5).
- Outliers in Sharpe, turnover and cents-per-share are attributed to the delay-0 alphas (Fig. 1 caption).
- Caveats by the author: formulas are proprietary and used with permission; "many of these alphas are ephemeral and their universe is very fluid"; alphas are individually "faint and ephemeral" and meant to be combined into a "mega-alpha" with internal crossing of trades; alpha returns are gross; the paper picked alphas "largely based on simplicity considerations"; the disclaimer says no warranties and use at own risk. The alphas are traded on a universe of e.g. ~2,000 most liquid U.S. stocks in a dollar-neutral portfolio (Section 4).
- The paper states the alphas are "mostly 'price-volume' ... based" and are "real-life" with 80 in production at writing (which ones not disclosed).

### Inferences
- The 0.6 to 6.4 day holding period is for dollar-neutral cross-sectional portfolios on U.S. equities, in 2010-2013, gross; it does not transfer to crypto without testing. Per-alpha turnover/Sharpe are not published, so cannot be mapped onto specific alpha numbers.

### Gaps
- The per-alpha table of Sharpe/turnover is not in the paper (only distribution summaries); no per-alpha holding period.

## Q4. Independent replications, critiques, and crypto tests

### Takeaway
I found no peer-reviewed or serious replication that tests the 101 alphas on cryptocurrencies, and no rigorous out-of-sample study of them on A-shares; only indirect statements about decay and informal claims.

### Cited Findings
- Search for 101-alphas on crypto returned no paper or repo confirmed as applying them to crypto; the closest results are general crypto-factor material (e.g., Robot Wealth's article on quantifying and combining crypto alphas using Binance perpetual daily data, which is not the 101 alphas) — [Robot Wealth](https://robotwealth.com/quantifying-and-combining-crypto-alphas), and generic repos (not confirmed to contain alphas 101 on crypto) such as [AlphaForge](https://ddprojects.chickenkiller.com/warren618/AlphaForge). Status: not found.
- RiskMiner (arXiv 2402.07080) benchmarks alpha101 on CSI300 / CSI500 and, according to a search-result summary, reports that the performance of the well-known alpha101 has decayed dramatically since its discovery — [RiskMiner](https://arxiv.org/pdf/2402.07080) (I could not read the PDF text; the claim is from a search snippet, unverified).
- AlphaAgent (arXiv 2502.16789), evaluated on CSI 500 in 2021-2024, reports that traditional factors suffer substantial decay due to crowding/overfitting; it does not specifically test the 101 alphas — [AlphaAgent](https://arxiv.org/html/2502.16789v1).
- A platform blog (FMZ) claims most of the disclosed alphas are still effective in the Chinese market, with no methodology — [FMZ](https://www.fmz.com/bbs-topic/5730) (anecdotal, low quality).
- A practitioner Reddit comment says many alphas look weak/overfit to certain asset classes and alpha decay is expected — [r/algotrading](https://lr.eu.psf.lt/r/algotrading/comments/1dcxcnr/101_formulaic_alphas) (anecdotal).
- coriva overview warns that the 2016 factors are likely decayed, that decimal parameters are likely overfit, that the universe was about 1,000 U.S. large caps, and that A-share T+1 and price-limit rules can change behavior — [coriva](https://coriva.eu.org/en/alpha101-overview/) (secondary; the "1,000 large caps" figure differs from the paper's "e.g., 2,000 most liquid U.S. stocks" hypothetical).
- The Alpha191 S&P-500 paper (below) found only 17 of 168 usable Alpha191 signals with significant incremental SDF loadings, mean-reversion and volume-price signals over-represented among robust ones; no out-of-sample analysis in that paper — [arXiv 2601.06499](https://arxiv.org/html/2601.06499).

### Inferences
- Because the original performance data is proprietary and gross of costs, and independent evidence of persistence is thin and mostly anecdotal, any use of these alphas on crypto must be treated as new research with fresh out-of-sample validation and costs.
- Crypto market structure differs (24/7 bars, no industry/cap hierarchy, high correlation among assets), which weakens cross-sectional rank, IndClass and cap-based alphas.

### Gaps
- No crypto test of the 101 alphas located. No A-shares out-of-sample study of the 101 alphas located. RiskMiner's decay claim not read in full. I did not search SSRN or Chinese-language brokerage reports.

## Q5. Qlib Alpha158 / Alpha360, and Guotai Junan Alpha191

### Takeaway
Alpha158 = 9 candlestick features + 4 normalised price features + 29 rolling-window operators x 5 windows (5,10,20,30,60) = 158, almost all price/volume statistics normalised by the current close; Alpha360 = raw 60-day lagged OHLCV+vwap sequences divided by close (volume by current volume), meant for sequence models. Alpha191 is a set of 191 A-share price-volume formulas attributed to Guotai Junan Securities, in the same operator style as the 101 alphas.

### Cited Findings
Source for Alpha158/360: [qlib/contrib/data/loader.py (Alpha158DL, Alpha360DL)](https://raw.githubusercontent.com/microsoft/qlib/main/qlib/contrib/data/loader.py) (via summarising fetch; Qlib syntax: Ref=lag, Mean, Std, Slope, Rsquare, Resi, Quantile, Rank, IdxMax/IdxMin, Corr, Greater/Less):
- Default config (get_feature_config): kbar {} (9 features), price windows [0] over OPEN, HIGH, LOW, VWAP (4 features), volume not included by default, rolling windows [5,10,20,30,60] over all operators (29 x 5 = 145). 9+4+145 = 158.
- KBAR (single-day candle shape): KMID `($close-$open)/$open`; KLEN `($high-$low)/$open`; KMID2 `($close-$open)/($high-$low+1e-12)`; KUP `($high-Greater($open, $close))/$open`; KUP2 same over (high-low+1e-12); KLOW `(Less($open, $close)-$low)/$open`; KLOW2; KSFT `(2*$close-$high-$low)/$open`; KSFT2 over (high-low+1e-12).
- Price: FIELD{d} = `Ref($field, d)/$close` (d=0: `$field/$close`).
- Rolling (%d = window): ROC `Ref($close,%d)/$close`; MA `Mean($close,%d)/$close`; STD `Std($close,%d)/$close`; BETA `Slope($close,%d)/$close`; RSQR `Rsquare($close,%d)`; RESI `Resi($close,%d)/$close`; MAX `Max($high,%d)/$close`; MIN `Min($low,%d)/$close`; QTLU `Quantile($close,%d,0.8)/$close`; QTLD `Quantile($close,%d,0.2)/$close`; RANK `Rank($close,%d)` (time-series rank); RSV `($close-Min($low,%d))/(Max($high,%d)-Min($low,%d)+1e-12)`; IMAX `IdxMax($high,%d)/%d`; IMIN `IdxMin($low,%d)/%d`; IMXD `(IdxMax($high,%d)-IdxMin($low,%d))/%d`; CORR `Corr($close, Log($volume+1), %d)`; CORD `Corr($close/Ref($close,1), Log($volume/Ref($volume,1)+1), %d)`; CNTP `Mean($close>Ref($close,1),%d)`; CNTN `Mean($close<Ref($close,1),%d)`; CNTD = CNTP - CNTN; SUMP `Sum(Greater($close-Ref($close,1),0),%d)/(Sum(Abs($close-Ref($close,1)),%d)+1e-12)`; SUMN (the down-move analogue); SUMD = (up-sum minus down-sum)/abs-sum; VMA `Mean($volume,%d)/($volume+1e-12)`; VSTD `Std($volume,%d)/($volume+1e-12)`; WVMA `Std(Abs($close/Ref($close,1)-1)*$volume,%d)/(Mean(Abs($close/Ref($close,1)-1)*$volume,%d)+1e-12)`; VSUMP / VSUMN / VSUMD = SUMP/SUMN/SUMD applied to volume changes.
- Alpha360DL: 6 fields (CLOSE, OPEN, HIGH, LOW, VWAP, VOLUME) x lags 59..0 = 360 features; `Ref($field,i)/$close` for prices, `Ref($volume,i)/($volume+1e-12)` for volume (lag-0 entries are `$field/$close`, i.e. CLOSE0 is constantly 1).
- Secondary descriptions: Alpha158 = K-line, price, volume and rolling technical indicators; Alpha360 suits sequence models (LSTM/GRU/Transformer) with already-normalised prices — [CSDN summary via search](https://damodev.csdn.net/6a432dea662f9a54cb861d34.html) (secondary).
- Alpha191: IEEE DataPort describes it as 191 formulas from Guotai Junan Securities [IEEE DataPort](https://ieee-dataport.org/node/13790); an S&P-500 study says it was "published by Guotai Junan Securities for the Chinese A-share market", has 191 price-volume and order-flow formulas, uses open/high/low/close, volume, VWAP, amount, returns and a benchmark index in formulas, six themes (Volume & Flow, Mean Reversion, Trend & Momentum, Volatility & Risk, Liquidity & VWAP, Price Action; heuristic), 23 signals excluded as unstable leaving 168 — [arXiv 2601.06499](https://arxiv.org/html/2601.06499). A GitHub Python implementation (alphas101.py and alphas191.py) exists — [lipiji/alphas](https://github.com/lipiji/alphas); another page attributes the 191 formulas to WorldQuant, so provenance is contested in sources I saw.

### Inferences
- Spirit difference (my reading): the 101 alphas are hand-crafted, cross-sectional (rank/scale/industry-neutral), nested, parameter-tuned, delay-0/1 signals designed to be combined as a mega-alpha; Alpha158 is a flat, systematic grid of ML features (same ~29 statistics over five windows), mostly time-series per asset, normalised by current close, with no cross-sectional rank or industry/cap input, built to feed a downstream learned model; Alpha360 is a raw normalised lag matrix and does no feature engineering. Alpha158's families (KBAR, ROC, MA, STD, MAX/MIN, IMAX/IMIN, RSV, CORR/CORD, CNTP/SUMP) are all expressible in a plain daily time-series language and need no vwap beyond the optional price features; only VWAP price feature requires vwap.
- Alpha191 shares the 101 alphas' operator vocabulary (rank, correlation, delta, decay, SMA-style moving averages) but is tuned to A-share data, with some formulas needing a benchmark index and amount.

### Gaps
- The original Guotai Junan report (title/date) was not located or cited in any source I read; Alpha191 formulas not extracted. (From memory it is a 2017 brokerage report on short-period price-volume multi-factor stock selection, but I could not verify this.)
- Qlib handler.py (Alpha158/Alpha360 class wrappers, preprocessing/normalisation processors) not read directly; only loader.py via summarising fetch.

## Q6. Approximating vwap from daily OHLCV and quote volume

### Takeaway
With exchange kline data that carries both base volume and quote (dollar) volume, the bar VWAP is simply quote volume / base volume; this is the exact trade-weighted average price for that bar for spot and linear (USDT-margined) markets, so no approximation is needed there.

### Cited Findings
- Binance spot kline response fields: index 5 Volume = traded volume in the base asset; index 7 Quote asset volume = traded volume in the quote asset; index 8 number of trades; index 9/10 taker buy base/quote volume — [Binance Spot API docs](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints).
- The paper defines vwap as the "daily volume-weighted average price" and adv{d} as "average daily dollar volume for the past d days" — [arXiv PDF](https://arxiv.org/pdf/1601.00991).

### Inferences
- vwap_t = quote_volume_t / base_volume_t (guard against zero volume; fall back to (high+low+close)/3 or close on zero-volume bars). adv{d}_t = rolling mean of quote_volume over d days (matches the paper's dollar-volume definition).
- For a UTC-day bar this vwap uses the whole day, including after the bar's close, so any alpha using same-day vwap is delay-0 style; to be usable at the next open it must be lagged one day (the paper's own delay-0 alphas 42, 48, 53, 54 plus any using vwap/close of the same day for trading at the close).
- Check the quote currency definition per market: for coin-margined contracts the volume units differ (contract counts, USD face value) so the ratio may not be a price; verify against the close range [low, high] as a sanity test (vwap must lie within [low, high]).
- If only OHLCV (no quote volume) is available, typical proxies are (high+low+close)/3 (typical price) or (open+high+low+close)/4, which are coarser and bias toward the closing path.

### Gaps
- I did not verify the futures-endpoint kline schema or whether quote volume on specific contract types is price*quantity; those need checking against the relevant exchange docs.
