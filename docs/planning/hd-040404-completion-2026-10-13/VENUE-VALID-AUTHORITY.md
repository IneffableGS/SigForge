> `IMPLEMENTED / TESTED — 正式签署待有权主体`

# venue_valid 权威来源(HD-04c 收口)

## 权威来源:`run_venue_readiness()`(`application/venue_readiness.py`)

**已有实现:** 三层探测(public exchangeInfo → authenticated account → position-mode)× 3 consecutive rounds,bounded retry,transient 区分。

**已有测试:** `tests/test_venue_readiness.py`(94 行)。

**返回:** `VenueReadinessReport(ready: bool, rounds, probes, detail)` — `ready=True` 即 venue_valid=True。

**消费路径:** D8 evaluator 的 `venue_valid` 输入 ← `run_venue_readiness(exchange, symbols).ready`。

**Frozen Zone 影响:** 零——`venue_readiness.py` 在 `application/` 层,不在 Frozen Zone。

## D8 消费接线(建议实现,待 owner 确认)

在 coordinator 的 `orchestrate_from_engine_context` 中,pre-OMS 阶段调用:
```python
from sigforge.application.venue_readiness import run_venue_readiness
report = run_venue_readiness(exchange, symbols)
venue_valid = report.ready
```
然后传入 `current_production_execution_eligibility(venue_valid=venue_valid)`。

**该接线为 application 层透传,不触 Frozen Zone。** 但因为 `run_venue_readiness()` 需要真实 exchange 对象(会连 venue),在测试中使用 fake exchange;在生产中使用真实 exchange。D8 evaluator 的 venue_valid 在测试中保持 False。

## 阻塞定性修正

**前轮将 venue_valid 标为"权威来源无法从现有合同确定"是不准确的。** `run_venue_readiness()` 已存在且经测试,是合法权威来源。真正的问题是:
1. D8 evaluator 中该谓词尚未接线到 `run_venue_readiness()`;
2. 该接线需要真实 exchange 对象,而测试中使用 fake;
3. 该接线是 application 层改动(非 Frozen Zone),但涉及 pre-OMS 路径——需 HD-04b 签署确认消费位置。
