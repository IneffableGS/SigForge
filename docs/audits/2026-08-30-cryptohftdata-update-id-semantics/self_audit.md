# Update-ID Semantics Audit — Self-Audit

## 来源可追溯性

* SDK：读取 pinned `cryptohftdata==0.7.0` 本地源码（client/bulk/models/data_types/
  __init__）——字段无文档这一结论来自源码搜索，非假设。
* 官方：OpenAPI（.well-known/openapi.json，真实 200 + 24KB）+ developers 页面
  （真实抓取，SPA 无相关字段文档）+ /v1/status 实测。
* 实证：2026-08-28 h11 × 5 symbols 内存级对象读取（未落盘）：id 单调、
  span>>rows、u==pu+1 0%、snapshot X 锚定检查失败、last_update_id 仅 snapshot 行、
  depth_snapshot 对象 404、/v1/status 计数。

## 结论稳健性

* Verdict C（UNRESOLVED）基于“官方无定义 + 实证与 Binance 文档语义矛盾”：
  两项均为直接证据，非推测。
* 未把“基本不变量成立”解释为“无数据丢失”——报告中明确禁止该解释。
* 未选择任何新的验证语义；M2-B 保持 BLOCKED；未放宽任何 fail-closed 条件。

## 约束核验

* 数据落盘：NO；production/Master Guide/BBO contract/Gate/evaluator/validator
  修改：NO；prereg/Discovery/OOS：NO；P5/Frozen/USER WIP：0 touch/0 diff/原样；
  push/PR：NO。
