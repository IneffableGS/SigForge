# H-XSEC-4H Certification Mainline Final Report

- 日期：2026-08-27（Asia/Shanghai）
- 任务：H-XSEC-4H-k24-h24 证据链收口（Multiplicity → Replication → Robustness →
  Certification → Reality Audit）。
- 最终决策：**CERTIFIED_CANDIDATE = NO**；**REAL_TRADING_ELIGIBLE = FALSE**。

## 1. 为什么开始这个候选

Round-1 Discovery 预注册 9 cells（k∈{6,12,24} × h∈{6,12,24}），全部执行后
k24-h24 是唯一机械满足 research gate（CI low ≥22、OOS n≥50、net>0）的 cell，
被标记为 CERTIFICATION_ELIGIBLE；因结果明显脆弱（short 腿为负、IS/OOS 分歧、
成本敏感），需要完整证据链收口验证。

## 2. 原始 9 cells

| cell | k | h | OOS n | net (bps) | CI low | status |
| --- | --- | --- | --- | --- | --- | --- |
| k6-h6 | 6 | 6 | 558 | −23.0 | −89.9 | FAIL |
| k6-h12 | 6 | 12 | 276 | −15.2 | −90.4 | FAIL |
| k6-h24 | 6 | 24 | 132 | 79.6 | −130.1 | FAIL |
| k12-h6 | 12 | 6 | 558 | −31.3 | −61.8 | FAIL |
| k12-h12 | 12 | 12 | 276 | −69.2 | −131.0 | FAIL |
| k12-h24 | 12 | 24 | 132 | −7.1 | −137.7 | FAIL |
| k24-h6 | 24 | 6 | 558 | −4.5 | −57.6 | FAIL |
| k24-h12 | 24 | 12 | 276 | −8.0 | −98.4 | FAIL |
| **k24-h24** | **24** | **24** | **132** | **+223.8** | **+23.4** | **ELIGIBLE** |

## 3. 为什么 k24-h24 被选为 replication subject

它是 9-cell 家族中唯一机械通过三条件的 cell；按规则它只获得 replication
资格，不被描述为 Alpha。

## 4. Multiplicity

**PASS（记账层面）**：9 cells 全部预注册（先于 OOS）、全部报告、无额外尝试、
无 repeated OOS、无隐藏失败；tests_conducted=9、correction_required=true。
family-level 统计证据**未建立**。

## 5. Replication

**PASS**：独立构造（pandas rank / 独立网格 / 独立 funding / 独立 gross 交叉校验）
与 first 结果逐字段 delta=0.0；指纹一致；直接 gross 交叉校验 242.4296287537263
与池化 gross 完全一致。

## 6. Robustness

**FAIL**（预定义 A–H）：
- long_short：FAIL（short 腿 CI [−342.2, −33.6] 显著为负）；
- economic interpretation：FAIL（long-only momentum ≠ 预注册 long/short 假设）；
- concentration / time / cost / degraded / uncertainty：WEAK；
- BTC exposure：PASS（corr −0.166、beta −0.18）。

## 7. Long / Short 到底发生了什么

long 腿强（66 腿，net +638.7，CI [268.6, 864.4]，win 65.2%）；short 腿显著亏损
（66 腿，net −191.2，CI [−342.2, −33.6]，win 36.4%）。做空相对弱者在这个窗口
与成本下不成立；正 edge 全部来自 long 腿（k=24 long-only momentum）。

## 8. BTC / Market exposure

低 beta：corr(portfolio, BTC)=−0.166、beta=−0.18、corr vs 等权 19-symbol 基准
=0.214。edge 不是 crypto market beta；是分散的 idiosyncratic long 动量。

## 9. Cost stress

1× / 1.5× / 2×（18.1 / 27.15 / 36.2 bps）：net 223.8 / 214.7 / 205.7；
CI low 23.4 / **14.4** / **5.3**。1.5× stress 下 CI low 跌破 22 → 成本高度敏感。

## 10. Degraded OOS

后半段 OOS：n=66，net 138.3，CI [−91.4, 360.7] → 不稳健（仅为 robustness 证据，
非 primary certification 结果）。

## 11. Certification Gate 是否满足

research gate 机械复查：CI low 23.4 ≥ 22 ✅、OOS n=132 ≥ 50 ✅、net +223.8 > 0 ✅
——**机械满足**；但按 decision tree，robustness FAIL → **NOT CERTIFIED**（CASE C）。
正式 production path（`validate_alpha_evidence`）对研究证据 fail-closed（CASE F）。

## 12. Evidence 是否 sound

是（process sound）：真实数据、无 look-ahead、一次性 OOS、独立 replication、
完整 provenance、fingerprint 全程一致、Pilot/HUMAN 隔离；研究证据未被冒充
production measured evidence。

## 13. 最终是否 CERTIFIED_CANDIDATE

**NO**。

## 14. 是否 REAL_TRADING_ELIGIBLE

**FALSE**（由既有 production gate 派生，未因本任务改变）。

## 15. 是否执行真实交易

**否**。零下单、零 Pilot、零 Mainnet。

## 16. Frozen Zone 是否保持 0 diff

**是**。

## 17. Production logic 是否保持不变

**是**（0 diff；Gate / evaluator / cost / evidence semantics 未改）。

## 18. USER WIP 是否保持不变

**是**（before == after，逐项比对）。

## 19. 所有 commits

| hash | message |
| --- | --- |
| `61a5d77` | research: h-xsec-4h round 1 discovery (pre-registered, 9 cells) |
| `87e0380` | audit(research): h-xsec replication preflight |
| `e04be84` | audit(research): h-xsec multiplicity review |
| `7b274bd` | research: independently replicate h-xsec-k24-h24 |
| `e9d5f2a` | audit(research): h-xsec robustness review |
| `7479281` | audit(research): h-xsec certification decision - NOT CERTIFIED |
| （本阶段后） | audit(research): h-xsec final reality audit + final report |

未 push（全部本地）。

## 20. 下一步是否应该继续 Discovery

**不在本任务范围内。** 本任务终点 = HONESTLY REJECTED。不自动启动 D2/D3、新
factor、参数扫描、新 Wave/Sprint/backlog。若未来推进，需先解决：short 腿经济
假设、multiplicity 校正、production evidence semantics 的正式路径，且经人工
治理决策。
