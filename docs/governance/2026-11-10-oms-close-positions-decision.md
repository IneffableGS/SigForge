# 决定：OMS 页经实验交易器平仓（CHG-2026-11-062）

- 日期：2026-11-10
- 决定人：所有者（IneffableGS）
- 所有者原话：“OMS 这页实现前端点击平仓功能。”在三个方案中选择“单个平仓 + 全部平仓 (Recommended)”。
- 关联：实验交易器签字范围 `docs/governance/2026-11-05-experimental-live-unattended-scope.json`（EXPERIMENTAL-LIVE-2026-11-05-UNATTENDED）。

## 1. 背景（FACT）

- 此前浏览器不发出任何订单：主网持仓在 OMS 页只读，平仓只能在终端运行 `scripts/ops/experimental_trader.py flatten`，或经后端 `POST /trade`（生产执行授权 + 人工批准）。
- 主网与 Binance Demo 账户上的持仓都由实验交易器（S1 周度组合、S4 事件策略）开出。生产链路没有已授权的策略，也没有持仓。
- 实验交易器原有一份排除名单 `<状态目录>/event_exclusions.json`：调仓时 `without_event_risk` 把名单上的合约从目标里剔除；每次监控时 `event_guard` 只减仓平掉名单上仍持有的合约。

## 2. 决定

OMS 页的“平仓”和“全部平仓”按钮经实验交易器执行，只用于实验交易器自己开出的持仓：

| 操作 | 接口 | 交易器命令 | 效果 |
|---|---|---|---|
| 单个平仓 | `POST /api/experimental/{env}/positions/{symbol}/close`，请求体 `{confirm: 合约代码重新输入, operator, reason?}` | `close --symbol <合约>` | 先把合约记入排除名单（类型 `MANUAL_CLOSE`，记下操作人与原因），再在交易锁内以只减仓市价单平掉这个合约的全部仓位，并撤掉它在交易所的止损 / 止盈条件单；之后的调仓不再开这个合约，直到所有者从排除名单删除该条目 |
| 全部平仓 | `POST /api/experimental/{env}/flatten`，请求体 `{confirm: "FLATTEN", operator, reason?}` | `flatten --operator --reason` | 只减仓平掉交易器的全部持仓，撤掉条件单，写入 `STOP`（记下操作人与原因）：之后拒绝任何新风险，直到所有者删除 `STOP` |

边界：

1. 只能减仓：两条路径都只发 reduce-only 订单（复用 `experimental_live.flatten_plan` / `execute_plan`）；订单调用仍然只在 `application/experimental_live.py`（治理检查 `security_boundary` 的签字例外）。后端路由不构造订单，只运行交易器命令。
2. 只平交易器自己的仓位：交易器账本里没有开过的合约一律拒绝（`NOT_OWNED`，退出码 2）。
3. 每次都要人确认：写操作需要 API key；单个平仓须重新输入合约代码，全部平仓须输入 `FLATTEN`，并填写操作人姓名；主网只有在确认之后才带 `--confirm-live`。
4. 交易锁：单个平仓最多等 60 秒；锁仍被占用（调仓或事件策略正在运行）时，合约已在排除名单上，由下一次监控平掉（退出码 4）。订单失败时同样保留排除，监控重试（退出码 3）。
5. 平仓后立即重写 `status.json`，页面不用等下一次监控就能看到结果。
6. 页头的 Kill Switch 仍只作用于生产链路；`POST /api/binance/order` 仍然永远返回 403；浏览器仍不能开仓或加仓。

## 3. 不在本次范围

- 生产链路（`POST /trade`）的平仓与 OMS 自己的持仓：本次不涉及。
- 页头的“紧急平仓”按钮在主网仍不发送订单；如需让它也走实验交易器，另行决定。
- 从排除名单恢复合约：仍由所有者编辑 `event_exclusions.json`。

## 4. 实现与测试

- `scripts/ops/experimental_trader.py`：新增 `close` 子命令；`flatten` 增加 `--operator` / `--reason`；两者完成后重写 `status.json`；事件风险平仓的告警措辞改为同时涵盖手动平仓。
- `src/sigforge/api/bridge_experimental_actions.py`：两个写路由。
- 前端：`components/execution/PositionsSection.tsx`、`utils/traderActions.ts`、`hooks/useTraderStatus.ts`。
- 测试：`tests/test_experimental_live.py`（单个平仓只减仓并记入排除、拒绝非自有合约、缺操作人或主网缺确认时拒绝、锁被占用时交给监控、全部平仓记录操作人）、`tests/test_bridge_experimental_actions.py`（鉴权、参数校验、主网确认、退出码映射、超时）、`frontend/src/utils/__tests__/traderActions.test.ts`。
