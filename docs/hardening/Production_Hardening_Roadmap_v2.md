# SigForge Production Hardening Roadmap v2

| Field | Value |
|---|---|
| **Status** | **FROZEN** 路 AUTHORITATIVE for Phase 1+ |
| **Freeze** | Phase 0.8 路 [`Architecture_Freeze_Confirmation.md`](./Architecture_Freeze_Confirmation.md) |
| **Canonical Spec** | [`../architecture/Production_Architecture_Specification.md`](../architecture/Production_Architecture_Specification.md) |
| **Supersedes** | [`Production_Hardening_Roadmap.md`](./Production_Hardening_Roadmap.md)锛圥hase 0 璁板綍淇濈暀锛汸hase 1+ 浠ユ湰鏂囦欢涓哄噯锛?|
| **Review** | [`Production_Architecture_Review.md`](./Production_Architecture_Review.md) |
| **Baseline** | `v0.1.0-audit-baseline` |
| **Branch** | `develop/production-hardening` |
| **Target A (180d)** | Production Grade Personal Quant Trading System |
| **Target B (365d)** | Small Prop Desk Architecture |
| **Non-Goals** | Multi-Venue 路 Multi-Book 路 Institution Grade |

```text
Production Hardening Roadmap v2 = FROZEN
```
Amendment requires dated Architecture Freeze Amendment 鈥?no silent schedule changes during implementation.

---

## Why v2

鍘?Phase 鍒掑垎鎸?P0 Issue 鐎戝竷鎺ㄨ繘锛屽瓨鍦ㄤ緷璧栧€掔疆锛?
- Live Safety Gate 鍗曠嫭鍏堣 鈫?鏄撴垚娓呭崟鍓у満
- Kill Switch 杩囨櫄 鈫?Gate/鏃ヤ簭缂哄皯瀹夊叏鏀舵暃鐐?- Position Sync 涓?Fill Reconciliation 鏈己鍒跺悓骞抽潰璁捐
- Risk 琚綋浣溾€滅涓夐樁娈垫墠绯荤粺璁捐鈥?鈫?鎺ュ彛婕傜Щ

v2 鏀逛负 **Trading Planes**锛氬厛璁捐骞抽潰鍚堝悓锛屽啀鍒嗘尝浜や粯銆?
---

## Phase Map锛圤verview锛?
```text
Phase 0    Audit Baseline                         [DONE]
Phase 0.8  Production Architecture Freeze         [DONE / FROZEN]
Phase 1    Execution Truth Plane                  [DONE 鈥?1C-R Re-Verification PASS]
Phase 2    Safety Control Plane                   [DONE 鈥?2B-1..2B-5; Kill 路 Gate 路 Flatten 路 Safety Layer]
Phase 3    Risk Control Plane                     [DONE 鈥?3A鈫?F COMPLETE 路 Daily-Loss/DD/Exposure closed-loop 路 P0-1 + P0-3 CLOSED]
Phase 4    Operational Reliability Plane        [DONE 鈥?runner+auto-close+block_open gate 路 deferred: external transport/last_order_age]
Phase 5    Research Trust Plane                [DONE 鈥?BacktestDisclosure+WalkForward+ResearchTrustGate]
Phase 6    Small Capital Validation Plane         鈫?Personal Production Grade (鈮?80d)
Phase 7    Prop Desk Evolution                    (181鈥?65d)
```

```text
Phase 0 鈫?0.8 鈫?1 鈫?2 鈫?3 鈫?6
                     鈫?4锛堝彲涓?3 閮ㄥ垎骞惰锛?                           鈫?5锛堝彲涓?6 閮ㄥ垎骞惰锛涢樆濉炴墿璧勶級
                                                鈫?7锛?65d锛?```

---

## Phase 0 鈥?Audit Baseline & Hardening Preparation

**Status:** DONE

### Objective

寤虹珛鐗堟湰鍩虹嚎銆佸璁℃枃妗ｃ€乭ardening 鍒嗘敮涓庢不鐞嗚鑼冦€?
### Acceptance Criteria

- [x] Tag `v0.1.0-audit-baseline`
- [x] Branch `develop/production-hardening`
- [x] `docs/audit/` + `docs/hardening/` 娌荤悊鏂囨。

---

## Phase 1 鈥?Execution Truth Plane

**Status:** DONE (1A design frozen 路 1B/1D implemented 路 1C-R Re-Verification PASS)

### Objective

寤虹珛 **鍙氦鏄撶湡鐩?*锛氭病鏈夌湡鐩革紝涓嶅厑璁歌涓虹郴缁熲€滃彲 Live鈥濄€?
### Problems Solved

- P0-2 Position Sync锛堟牳蹇冿級
- Fill Reconciliation / Fill Confirmation
- Startup Recovery
- State Persistence锛坱rading/recovery 鐘舵€侊級

### Design Rule

**Position Sync 路 Fill Reconciliation 路 Startup Recovery 路 OMS Position Projection 蹇呴』鍚屼竴璁捐鍖呫€?*  
鍏佽瀛?PR 浜や粯锛岀姝㈣涔夊垎鍙夈€?
### Implementation锛堝悎鍚岀骇锛岄潪鏈樁娈靛啓浠ｇ爜锛?
- OMS锛歛ccepted 鈮?filled锛沠ill 涓嶅彲鍙?- Restart/Promotion锛歋ync Mandatory锛涗笉涓€鑷?鈫?fail-closed锛堜粎 CLOSE/REDUCE/RECOVERY锛?- Reconciliation 鎶ュ憡锛歰rders / fills / positions vs Venue
- 鍐峰惎鍔ㄩ粯璁ゅ畨鍏ㄦ€侊紱鏈仮澶嶇姝㈠紑浠?- 鏄庣‘绂佹锛氱敤閽卞寘浣欓鍐掑厖鍚堢害浠撲綅

### Acceptance Criteria

- [ ] 涓嶄竴鑷存椂 OPEN/ADD/REVERSE 100% 鎷掔粷锛堣嚜鍔ㄥ寲娴嬭瘯锛?- [ ] Fill 涓?Venue 宸紓鍙娴嬨€佸彲鎶ュ憡
- [ ] Restart Drill锛氭湭 recovery 鍓嶆棤娉曞紑浠擄紱recovery 鍚庤涓哄彲璇佹槑
- [ ] 鐘舵€侀噸鍚悗鍙仮澶嶏紙recovery/trading state锛?- [ ] 鏂囨。涓?Change Log 鏇存柊

### Exit 鈫?Phase 2

Truth 鏈繃锛屼笉寰楀绉?Gate 鏈夋晥銆?
---

## Phase 2 鈥?Safety Control Plane

**Status:** DONE (2A design frozen 路 2B-1..2B-5 implemented; 65 tests passed)

### Objective

寤虹珛 **鍙仠鏈恒€佸彲鍑嗗叆** 鐨勫畨鍏ㄥ師璇€?
### Problems Solved

- P0-4 Kill Switch锛堟彁鍓嶏細鍘?Phase 3 鈫?鐜?Phase 2锛?- P0-6 Live Safety Gate锛堜笉鍐嶅绔嬪厛琛岋級
- Emergency Flatten锛堟渶灏忓彲鐢級
- Block-Open 涓庡畨鍏ㄦ€佹寔涔呭寲

### Design Rule

Gate **妫€鏌?* Safety 鍘熻锛汯ill/Flatten **瀹炵幇** 瀹夊叏鎬併€備簩鑰呭悓 Phase 璁捐銆?
### Implementation锛堝悎鍚岀骇锛?
- Kill Switch锛氱嫭绔嬩簬绛栫暐锛涜繘鍏?HALTED/瀹夊叏鎬侊紱瀹¤鏃ュ織
- Live Safety Gate v1锛歮ode 路 keys 路 Truth-OK 路 Kill-armed 路 risk config present 路 capital limits present
- Emergency Flatten v0锛氬彈鎺у噺浠?骞充粨锛涘け璐ュ憡璀︼紱涓嶉潤榛?- 鎭㈠鎵嬬画锛氭樉寮忋€佸彲娴嬭瘯銆佸彲瀹¤

### Acceptance Criteria

- [ ] Kill 瑙﹀彂鍚庢柊寮€浠撳叏鎷?- [ ] Gate 鍦?Truth 澶辫触鎴?Kill 鏈氨缁椂鎷掔粷鍗囨。/Live
- [ ] Flatten 婕旂粌鍦?Testnet 鍙鐜?- [ ] 鎭㈠璺緞涓嶄細鈥滄倓鎮勬仮澶嶅紑浠撯€?
### 瀵瑰師闂鐨勫洖绛?
| 闂 | v2 绛旀 |
|---|---|
| P0-3 Stop Loss 鏄惁搴斿睘 Phase 1锛?| **鍚?* 鈫?Phase 3锛堜緷璧栫湡鐩镐笌涓嬪崟鑳藉姏锛?|
| Kill 鏄惁搴旀彁鍓嶏紵 | **鏄?* 鈫?Phase 2 |
| Sync 鏄惁搴斾笌 Reconciliation 涓€璧凤紵 | **鏄?* 鈫?Phase 1 鍚屽钩闈?|

---

## Phase 3 鈥?Risk Control Plane

**Status:** DONE (3A鈫?F COMPLETE 路 Daily-Loss + Max-DD + Exposure closed-loop 鈫?Safety HALT, non-bypassable 路 P0-3 Protective Stops graded escalation COMPLETE 路 P0-1 + P0-3 CLOSED)

### Objective

寤虹珛 **寮哄埗椋庨櫓闂幆**锛圥ersonal Grade 鏍稿績锛夈€?
### Problems Solved

- P0-1 Daily Loss Risk
- Drawdown Control
- Equity Service
- Position / Exposure Limits
- P0-3 Stop Loss / Protective Exits
- Risk 涓?Kill/Flatten 鑱斿姩

### Design Rule

**Risk Plane 涓€娆℃€ц璁°€佸垎娉㈠疄鐜般€?*  
绂佹鍙姞閰嶇疆椤逛笉鎺ュ己鍒跺悗鏋溿€?
### Implementation锛堝悎鍚岀骇锛?
- Equity Service锛氬崟涓€鏉冨▉鏉冪泭 + 闄嶇骇绛栫暐锛堥檷绾ф椂 fail-closed 鎴栧彧鍑忎笉鍔狅級
- Daily Loss / Drawdown锛氳秴闄?鈫?block-open 鈫掞紙绛栫暐锛塊ill 鎴?Flatten
- Limits锛氬崟鏍囩殑 / 鍚嶄箟 / 鏉犳潌 / 鐦﹁祫鏈?clamp
- Protective Stops锛氭寔浠撲繚鎶よ矾寰勶紙exchange-side 鎴?system watchdog锛夛紱澶辫触鍛婅
- 鎵€鏈夎Е鍙戝啓瀹¤

### Acceptance Criteria

- [x] 瓒呮棩浜?鍥炴挙鏃犳硶缁х画寮€浠擄紙鏃犳梺璺級 鈥?Phase 3E
- [x] Equity 鏁版嵁婧愪笌闄嶇骇琛屼负鏈夋祴璇?鈥?Phase 3B/3E fail-closed
- [x] 淇濇姢鎬ч€€鍑烘紨缁冮€氳繃 鈥?Phase 3F锛堟紨缁冩竻鍗曞凡褰掓。锛泃est_protector_stops_integration.py锛?- [x] Tracker锛歅0-1銆丳0-3 杈惧叧闂潯浠?鈥?Phase 3E / 3F

---

## Phase 4 鈥?Operational Reliability Plane

**Status:** COMPLETE (2026-07-27) 鈥?鍏抽敭澶辫触鍛婅 + Health 璇勫垎/block_open + Incident 璁板綍锛坧er-check 鑷姩鍏抽棴 auto:recovered锛? `auto:ops` 鍗囩骇锛坒lag-gated, 鍗曚竴 HALT 鏉冨▉锛? `/health` 闈㈡澘 + Restart/Kill 婕旂粌妯℃澘 + 搴撳紡 runner tick + `admin ops-health-tick` CLI + `ops_block_open_v0` 寮€浠撶‖闂ㄧ锛圕LOSE 璞佸厤锛? 寤跺悗: 澶栭儴鍛婅浼犺緭 / last_order_age. 璇佹嵁: `docs/hardening/Phase4_Operational_Reliability_Report.md`.

### Objective

鏁呴殰鍙彂鐜般€佸彲鍝嶅簲銆佸彲澶嶇洏銆?
### Problems Solved

- Monitoring / Metrics / Alerting
- Health Score 鈫?浜ゆ槗闃绘柇鑰﹀悎
- Watchdog / Circuit Breaker
- Dashboard / Operational Status
- Incident Management

### Parallelism

鍙笌 Phase 3 **閮ㄥ垎骞惰**锛屼絾涓嶅緱鏇夸唬 Risk 寮哄埗椤广€?
### Acceptance Criteria

- [x] 鍏抽敭澶辫触锛圫ync/Kill/涓嬪崟/琛屾儏蹇冭烦锛夊繀鍛婅 鈥?Phase 4锛坅udit 鎭掑紑锛汷psReliabilityService + Notifier锛?- [x] Health 鎭跺寲鍙Е鍙?block-open 鎴栧崌绾у憡璀︼紙鍚堝悓鏄庣‘锛夆€?Phase 4锛圤psHealth.block_open + ops_escalate锛沠lag ops_stops_v0 / ops_block_open_v0锛?- [x] Incident锛氱骇鍒€佽褰曘€佸叧闂潯浠?鈥?Phase 4锛圛ncidentLog SEV1鈥? OPEN/CLOSED锛汻unbook 搂3/搂6 鍏抽棴鏉′欢锛?- [x] Restart / Kill Drill 鏈夎繍缁磋褰曟ā鏉?鈥?Phase 4锛坉ocs/hardening/Ops_Reliability_Runbook.md 搂5鈥撀?锛?
---

## Phase 5 鈥?Research Trust Plane

### Objective

鐮旂┒缁撹璇氬疄銆佸彲澹版槑銆佸彲瀵规瘮 Live锛?*闃诲鎵╄祫锛屼笉闃诲鈥滄瀬灏忚祫閲戝畨鍏ㄩ獙璇佲€濈殑鏈€浣庨棬妲?*锛堟渶浣庢姭闇蹭粛瑕佹湁锛夈€?
### Problems Solved

- P0-5 Backtest Reliability
- Slippage / Funding / Partial Fill 鍚堝悓
- Walk-forward / Robustness锛圥ersonal 鏈€浣庨泦锛?- Experiment / Evaluation 閫忔槑搴?
### Acceptance Criteria

- [ ] 鍙俊鍥炴祴鍏ュ彛鎴栧垎绾ф爣绛惧瓨鍦?- [ ] 鎶ュ憡寮哄埗鎶湶鍋囪涓?Live 宸窛
- [ ] 鎵╄祫 Checklist 寮曠敤鏈?Phase 闂ㄦ
- [ ] 绂佹鏈姭闇插洖娴嬩綔涓哄姞浠撳敮涓€璇佹嵁

---

## Phase 6 鈥?Small Capital Live Validation

### Objective

Testnet 鈫?**Small Capital Live** 鍙楁帶楠岃瘉锛涜揪鎴?**Personal Production Grade**銆?
### Preconditions

- Phase 1鈥? 鍏抽敭楠屾敹閫氳繃
- Phase 5 鏈€浣庢姭闇插畬鎴愶紙瀹屾暣绋冲仴鎬у彲缁х画澧炲己锛?- 涔﹂潰锛氭湰閲戜笂闄愩€佹棩浜忋€侀€€鍑恒€佽礋璐ｄ汉

### Acceptance Criteria

- [ ] Gate 璇佹嵁鍖?+ 涔﹂潰鎵瑰噯
- [ ] 瑙傚療绐楁棤鏈В閲?Truth/Risk 浜嬫晠
- [ ] No-Go 鍙珛鍗?Kill 骞朵繚鐣欏璁?- [ ] 瀹ｅ竷 Personal Production Grade 鐨?Go/No-Go 鏂囨。褰掓。

---

## Phase 7 鈥?Prop Desk Evolution锛?81鈥?65 Days锛?
### Objective

婕旇繘鍒?**Small Prop Desk Architecture**锛堜粛闈?Institution锛夈€?
### Scope

- Multi Strategy Isolation
- Strategy-level limits / kill
- Capital Allocation
- Portfolio Risk Management
- 浠嶏細**Single Account 路 Single Primary Venue锛圔inance锛?*

### Non-Scope

- Multi-Venue
- Multi-Book
- Institution Grade Infra

### Acceptance Criteria

- [ ] 绛栫暐鍙嫭绔嬪仠鏈鸿€屼笉蹇呯劧閿€姣佽处鎴风骇瀹夊叏鎬佸悎鍚?- [ ] 缁勫悎灞傛暈鍙?閰嶉鍙己鍒?- [ ] 鎵╄祫涓庣瓥鐣ヤ笂绾挎湁 Desk 绾ц绋?
---

## P0 Remapping锛圱racker 瀵归綈寤鸿锛?
| ID | Issue | v2 Phase |
|---|---|---|
| P0-1 | Daily Loss Risk | Phase 3 |
| P0-2 | Position Sync | Phase 1锛圱ruth Cluster锛?|
| P0-3 | Stop Loss Protection | Phase 3 |
| P0-4 | Kill Switch | Phase 2锛堟彁鍓嶏級 |
| P0-5 | Backtest Reliability | Phase 5 |
| P0-6 | Live Safety Gate | Phase 2锛堜笌 Kill 鍚屽钩闈級 |
| 锛堟柊澧炲悎鍚岋級 | Fill Reconciliation + Startup Recovery | Phase 1 |
| 锛堟柊澧炲悎鍚岋級 | Emergency Flatten | Phase 2 |
| 锛堟柊澧炲悎鍚岋級 | Equity Service | Phase 3 |

> Tracker 鏂囦欢鏇存柊搴斿湪杩涘叆 Phase 1 瀹炵幇鍓嶅畬鎴愶紱鏈枃浠朵负鏋舵瀯鍚堝悓锛屾湰闃舵涓嶆敼浠ｇ爜銆?
---

## 30 / 90 / 180 / 365 瀵归綈

| Horizon | Phases | Outcome |
|---|---|---|
| 30 Days | 1 + 2 鍚姩骞跺畬鎴?Truth锛汼afety 杈惧彲鐢?| Testnet 鐪熺浉+鍙仠鏈?|
| 90 Days | 2 瀹屾垚 + 3 + 4 MVP | Testnet Ready锛汻isk 寮哄埗 |
| 180 Days | 5 鏈€浣?+ 6 | **Personal Production Grade** |
| 365 Days | 7 | **Small Prop Desk**锛堥潪 Institution锛?|

---

## Hard Rules

1. 鎵€鏈夊疄鐜颁粎鍦?`develop/production-hardening`
2. 鏈畬鎴?Phase 1鈥?锛屼笉寰?Small Capital Live
3. 鏈畬鎴?Phase 3鈥?锛屼笉寰楀绉?Production Ready
4. 鏈畬鎴?Phase 6 Go锛屼笉寰楁墿澶ц祫閲?5. 绂佹浠?Institution Grade 鑼冨洿绋€閲?180 澶?Personal 鐩爣
6. **鏈枃浠剁敓鏁堝悗锛岀姝㈠洖鍒扳€滄寜鍗曚釜 P0 鏁ｄ慨鈥濇ā寮?*

---

## Document Control

| Version | Date | Note |
|---|---|---|
| 2.0 | 2026-07-25 | Plane-based roadmap锛汚鈫払 鐩爣锛汯ill/Gate 鍓嶇Щ锛汿ruth 鍚屽钩闈?|


---

## Phase 6 Engineering Status (2026-07-28)

| Deliverable | Status | Commit |
|---|---|---|
| 6-0 Gate Evidence Package (phase6_gate.py + dmin live-gate + GoNoGo Template) | **DONE** | fd0fc56 |
| 6-1 Observation Window Log (observation_log.py + dmin observation-log) | **DONE** | 0b8842b |
| Testnet config (Phase4/5 flags ON) | pending |  |
| Gate Evidence Package generated (dmin live-gate --save) | pending |  |
| Written Go/No-Go approval | pending |  |
| Observation window clear (no unexplained Truth/Risk incidents) | pending |  |

**Next step:** Write Phase4/5 flags into config/sigforge.yaml, run dmin live-gate BTC/USDT --save, fill Phase6_GoNoGo_Template.md.