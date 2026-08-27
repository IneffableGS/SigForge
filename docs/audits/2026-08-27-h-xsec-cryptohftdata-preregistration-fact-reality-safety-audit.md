# H-XSEC-CHD Pre-registration — Fact / Reality / Safety Audit

- 日期：2026-08-27（Asia/Shanghai）
- 审计对象：
  `docs/research/2026-08-27-h-xsec-4h-cryptohftdata-preregistration.md`
- Spec SHA-256：
  `1acdff05625e31a8cf121bf38b7d7657ea6a6b8fa99cda6433d131c6341fc648`
- Machine lock：
  `docs/audits/2026-08-27-h-xsec-cryptohftdata-preregistration-lock.json`
- 结论：**PASS with explicit insufficiency qualification**
  - 可以作为独立、pre-OOS、fail-closed 的现代窗口预注册契约。
  - **不能**被解读为当前数据足以支持 certification；事实恰恰相反。

## 1. Existing H-XSEC contract audit

| Contract fact | Verified result |
|---|---|
| 既有 Round 1 pre-registration | IMMUTABLE，SHA-256 `d740f4321f8084d70db31d0c0c7d677548c49b8cd4deb8a2bf8fc2b042f88022`；未修改 |
| 既有结论 | HONESTLY REJECTED / NOT CERTIFIED；本轮不重跑、不修改、不掩盖 |
| Hypothesis family | 保持横截面相对强度；新轮使用独立 `H-XSEC-4H-CHD-2026-08-R1` evidence namespace |
| Signal | causal trailing k-bar return；升序稳定排名；top-3 long / bottom-3 short |
| Cells | 9 个全网格 cell；`tests_conducted=9`；禁止只报最好 |
| Timing | signal at `t`，entry at `t+1` open，exit at `t+1+h` close |
| Split | strict `wave2a._window_bounds(n, h, oos_frac=0.6)` |
| CI | strict 95% time-block bootstrap，`block_size=24`，`seed=0`，`n_boot=2000` |
| Cost | strict 18.1 bps assumed round trip + real causal funding |
| Gates | `CI lower >= 22 bps`, `OOS samples >= 50`, `net edge > 0`；均未改 |
| Certification | eligible 不等于 certified；仍需 multiplicity correction + replication |

相关测试实检：

```text
rtk pytest tests/test_h_xsec_4h_discovery.py \
  tests/test_h_xsec_multiplicity.py tests/test_h_xsec_replication.py \
  tests/test_h_xsec_robustness.py tests/test_h_xsec_certification.py \
  tests/test_research_data_cryptohftdata.py tests/test_canonical_dataset.py
# 70 passed
```

## 2. Dataset reality

| Fact | Observed |
|---|---|
| Dataset root | `data/cryptohftdata_window/` |
| Dataset fingerprint | `a43f1ad40e46596b2f716847fd371bc8e99eb687aa6a77490dd3204cca837f0d` |
| Window | `2026-08-18T00:00:00Z..2026-08-26T20:00:00Z` |
| Symbols | 19/19 |
| Common grid | 54 连续 4h bars |
| Funding | 27×19 rows，00/08/16 UTC，causal aligned |
| Independent verifier | PASS，0 problems |
| Causal funding checks | 1,026 PASS |
| Source | CryptoHFTData LIVE API，SDK 0.7.0，no key，`use_jwt=False` |
| Synthetic/mock contamination | none |

## 3. Pre-OOS feasibility audit

使用 `n=54` 和既有 split 计算的结构事实：

| h | OOS start | valid OOS indices | max decision events | max pooled legs |
|---:|---:|---:|---:|---:|
| 6 | 44 | 44..53 | 2 | 12 |
| 12 | 56 | none | 0 | 0 |
| 24 | 80 | none | 0 | 0 |

因此 50-sample certification gate 在本数据集上不可达。该结论是**评估前的
结构性事实**，不是结果，也不构成参数调整依据。预注册已明确要求未来若运行，
必须完整输出 9 cells 的 failure / insufficiency record；禁止只挑 h6、禁止改
gate、禁止为了凑样本扩展 OOS。

## 4. Safety audit

| Safety check | Result |
|---|---|
| OOS executed | No |
| Edge / CI / SNR / win rate computed | No |
| Certification status computed | No |
| Real trading | No |
| push / PR | No |
| production/Frozen Zone modification | none intended and none present in staged scope |
| evaluator/cost/Gate/evidence semantic modification | none |
| `data/r3_window` modification | none |
| USER WIP `docs/ops/native-soak-incident-log.md` | preserved unchanged |
| USER WIP `scripts/chd_build_canonical.py` | preserved unchanged |
| Existing H-XSEC Round 1 spec | preserved unchanged |

## 5. Decision

**PASS**，但附带的 honest qualification 是本审计的核心：

> 该预注册适用于固定 CryptoHFTData 窗口的独立 mechanistic evaluation；
> 由于 9 天 / 54 bars 的长度无法满足既有 50-sample gate，它不具备产生
> CERTIFIED_CANDIDATE 的统计能力。未来运行只能诚实记录 insufficiency，
> 不能用于 Alpha claim 或 trading authorization。
