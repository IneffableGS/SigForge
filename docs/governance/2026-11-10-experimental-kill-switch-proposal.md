# 提案：实验交易器服从后端 Kill Switch（停止新增风险，平仓照常）

> **类型：** Human Gate 提案（拟定 ID：HG-EXP-KILL-1110）
> **日期：** 2026-11-10 起草
> **状态：** 所有者已批准（2026-11-11，"按建议批准"，8 项全部按建议），已实施；批准与执行记录见文末（CHG-2026-11-064）
> **起草：** AI 助手，只负责分析和起草；决定由所有者作出
> **来由：** 2026-11-10 工作台改造的审查结论（`docs/superpowers/specs/2026-11-10-research-and-strategy-workbench-design.md` §8 第 1 项）：页头 Kill Switch 停不了实验交易器
> **涉及：** 主网无人值守实验交易的签字范围（EXPERIMENTAL-LIVE-2026-11-05-UNATTENDED）追加一条修订；`src/sigforge/application/experimental_live.py`、`scripts/ops/experimental_trader.py`；可选：治理检查 `security_boundary`
> **不涉及：** 冻结区（`layer5_execution/` 只读引用，零 diff）；生产链路的行为；交易规则、风险参数与受保护阈值

## 1. 摘要

- **现在：**页头的 Kill Switch 只冻结生产链路。实验交易器是主网上唯一在跑的自动交易，它只认自己状态目录里的 `STOP` 文件。你按下页头按钮之后，周一的无人值守调仓和事件策略（S4）的每日入场仍会照常开新仓。
- **提议：**实验交易器每次要开新风险之前，先只读查询后端 Kill Switch 的持久化状态。状态不是"正常"时，按有 `STOP` 处理：不开新仓，也不加仓。累计止损、到期平仓、事件风险平仓、交易所条件单和手动 `flatten` 一律照常。
- **读不到状态时：**建议按停止处理（fail-closed）：不开新仓，发紧急告警，平仓照常。
- **顺带发现的两处平仓缺口（FACT，已离线复现，§4.2）：**① 有停止标记时，监控里需要"重新轧差"的退出会被整单拒绝，减仓那一笔也发不出去；② 终端 `approve` 先撤掉交易所止损止盈单再下单，下单一旦被拒或失败，S1 空头就既没有交易所条件单，也没有监控兜底。只要接入 Kill Switch，缺口 ① 就会经常被触发，所以本提案建议一并修掉。
- **需要你决定：**8 项（§6）。
- **工作量：**约 1 人日，先写失败测试。

## 2. 现状（FACT，2026-11-10 核实）

| 项 | 事实 | 出处 |
|---|---|---|
| 实验交易器的停止机制 | 状态目录里有 `STOP` 时，`execute_plan` 拒绝任何含加仓的计划，报 `KILL_SWITCH`；`unattended-rebalance` 整次不动，记为 `STOPPED`，不告警、不计入熔断；`event-sleeve` 把 `STOP` / `STOP_S4` 当作阻断项，只做退出；`STOP_UNATTENDED` 只停无人值守调仓 | `experimental_live.py:591-592`；`experimental_trader.py:1318`、`:1092` |
| 实验交易器与 Kill Switch | `experimental_live.py`、`experimental_trader.py` 都没有引用 `KillSwitch` / `SafetyStateMachine` / `SafetyState` | 全文检索 |
| Kill Switch 存在哪里 | `KillSwitch(Repository(<data_dir>/sigforge.db))`：SQLite `app_state` 表里 `safety_state` 一行 JSON（`SafetySnapshot.to_dict()`）。页头按钮调用 `POST /api/governance/kill-switch`（`source="rest"`，需要 `KILL_HALT`），状态查询是公开的 `GET /api/governance/kill-switch/status` | `layer5_execution/safety/store.py`；`persistence/repository.py:836`；`api/frontend_bridge.py:968-1021` |
| 存储不止一份 | :8000 交易运行时（Windows 服务 `SigForgeService`，`serve-trading --data-dir data/soak_demo`）写 `data/soak_demo/sigforge.db`，:3000 的页头按钮按的是这一份；:8001 分析后端（`sf serve`，`data/`）写 `data/sigforge.db`，:3001 研究界面的页头按钮按的是这一份；CLI `kill` / `resume` / `kill-status` 的 `--data-dir` 默认是 `data`（`cli/admin_kill.py`） | `scripts/ops/install_service.ps1`；CLAUDE.md 命令表 |
| 当前值（2026-11-10 只读查询） | 两份都是 `state=normal`、`kill_switch=false`，从没触发过（没有 `kill_audit`）。`data/soak_demo` 的执行真相 `truth_verified=true`（12:00 UTC 写入）；`data/sigforge.db` 没有执行真相记录 | `sqlite3 "file:…?mode=ro"` |
| 恢复条件 | `KillSwitch.resume` 需要 `RESUME_TRADING`，还要求**同一份存储**里的执行真相 `truth_verified=true`，否则拒绝（`truth_not_verified`）。照现在的数据，从 :3001（`data/sigforge.db`）按下的 Kill Switch 没法用正常途径恢复 | `layer5_execution/safety/kill.py` `resume` |
| 构造即写入 | `SafetyStateMachine.__init__` 在存储里没有快照时写入一个 NORMAL 快照；读到 REDUCING 或 `flatten_active` 时写回 HALTED。所以实验交易器**不能实例化 `KillSwitch` / `SafetyStateMachine`**，否则一份丢失的存储会被悄悄补成"正常" | `layer5_execution/safety/machine.py`、`store.py` |
| 停止状态的含义 | `opens_allowed` 只在 `state == normal` 且 `kill_switch == false` 时为真；HALTED / REDUCING / RECOVERY / EMERGENCY 都算 `effective_kill_switch` | `layer5_execution/safety/state.py` |
| 实验交易器怎样运行 | 计划任务都以所有者账户运行（`LogonType Interactive`），用默认的 `--data-dir data`，不经过 :8000：主网 5 分钟监控、模拟 15 分钟监控、每周一 08:45 调仓（模拟、主网各一个）、S4 每日 09:15 | `scripts/ops/register_experimental_*.ps1`、`*_hidden.ps1` |
| 页头"紧急平仓" | 只平模拟账户；主网显示"仅限外部操作"，浏览器不发任何主网订单 | `frontend/src/hooks/useExecutionDesk.ts:627-644` |

## 3. 设计选项

三个选项都只拦新增风险，平仓路径不变（§4）。差别在于实验交易器从哪里读到 Kill Switch。

### 选项甲：经 HTTP 读 :8000 的 `GET /api/governance/kill-switch/status`

- **做法：**每次开新风险前直连 `http://127.0.0.1:8000`（不走代理），读 `opens_allowed`；再用 `/health` 核对对端确实是交易运行时（`profile_role: trading`），以免读到别的进程。
- **优点：**和页头显示的是同一个来源；服务端的启动恢复逻辑（REDUCING 一律写回 HALTED）也算在内。
- **缺点：**实验交易器的开仓要依赖 `SigForgeService` 在线。按运维记录，2026-11-09 代理的 TUN 模式关闭时，服务卡在启动恢复里，一直没有监听 :8000。fail-closed 的话，服务一停，主网实验交易就停止开仓，模拟环境的交易运行时成了主网实验交易的单点依赖；fail-open 的话，服务一停 Kill Switch 就失效，而且没人知道。

### 选项乙（建议）：只读查询 Kill Switch 的持久化快照

- **做法：**新增一个只读函数（建议放在 `application/experimental_live.py`）。用 `sqlite3.connect("file:<store>?mode=ro", uri=True)` 打开，设置 `busy_timeout`，读 `app_state.safety_state`，再用冻结区的数据类 `SafetySnapshot.from_dict` 解析（只 import，不改冻结区）。判定沿用存储层的 fail-closed 规则：`state != normal`、`kill_switch == true` 或 `flatten_active == true`，任一成立就停止新增风险。文件不存在、表或行缺失、JSON 损坏、`schema_version` 不是已知值、库被锁超时，都算"读不到"（§5）。
- **读哪一份：**写进签字范围（`kill_switch.store`），建议 `data/soak_demo/sigforge.db`（理由见 §6 ②）。
- **优点：**服务停了也照常有效：持久化快照本来就是这台状态机认定的事实来源，代码注释原话是 "Source of truth is the persisted snapshot"。没有网络依赖，也不写入。实验交易器已经用同样的只读方式读两个 SQLite（日线库 `daily_bars.db`、公告库 `binance.db`）。依赖方向是 application → 领域层的只读数据类，和 `application/execution_admin.py` 相同，不新增反向依赖。
- **缺点：**和存储路径、快照格式绑在一起。快照格式由冻结区定义，变更本来就要走 Human Gate；遇到不认识的 `schema_version` 按读不到处理。另一个已知的不确定：服务以 LocalSystem 运行，库是 WAL 模式，只读连接要能访问 `-wal` / `-shm` 文件。2026-11-10 用所有者账户在交互式 shell 里只读查询成功（FACT），计划任务的隐藏窗口里还没试过（UNKNOWN），实施时要先在计划任务里做一次只读探测。

### 选项丙：Kill Switch 路由顺带写实验交易器的 `STOP`

- **做法：**`POST /api/governance/kill-switch` 在 `ks.trigger` 成功后，写 `data/experimental_live/{demo,mainnet}/STOP`。实验交易器一行不改。
- **优点：**复用已经测过的 `STOP` 机制，交易器零改动。
- **缺点：**
  - 只覆盖经过这条路由的触发。CLI `kill`、`emergency_gate` 的自动触发、启动恢复时的 fail-closed 都不写 `STOP`。
  - 恢复时不能自动删 `STOP`：它也可能是累计止损、到期平仓或手动 `flatten` 写的，原因混在一起，只能靠你手动删。
  - 服务（LocalSystem，数据目录 `data/soak_demo`）要跨进程写交易器在 `data/` 下的状态目录，又多出一条配置耦合。
  - 继承了 `STOP` 的两处平仓缺口（§4.2）。

### 取舍

| | 甲 HTTP | **乙 只读快照** | 丙 路由写 `STOP` |
|---|---|---|---|
| 覆盖哪些触发 | 全部（经服务） | 全部（同一份存储） | 只有页头 / REST |
| :8000 服务停机时 | 失效，或停开新仓 | 照常有效 | 新的触发写不进来 |
| 恢复 | 跟随 Kill Switch | 跟随 Kill Switch | 要手动删 `STOP` |
| 改动面 | 交易器 + 网络调用 | 交易器 | API 路由 + 跨进程写入 |
| 新的依赖 | 服务在线、本机 HTTP | 存储路径、快照格式 | 服务对 `data/` 的写权限 |

## 4. 对平仓路径的影响（平仓必须始终可用）

**原则：**Kill Switch 只拦新增风险，也就是 `purpose == "increase"` 的订单和新开的仓位。只减仓的路径不读 Kill Switch；就算读到停止，也不受影响。

### 4.1 各路径

| 路径 | 现在遇到 `STOP` | 拟定：遇到 Kill Switch 停止 |
|---|---|---|
| 监控：累计止损全部平仓 | 照常 | 照常（不读 Kill Switch） |
| 监控：授权到期平仓 | 照常 | 照常 |
| 监控：事件风险平仓（公告） | 照常（`flatten_plan`，只减仓） | 照常 |
| 监控：S4 停止线 | 照常 | 照常 |
| 监控：S1 周内退出（`run_leg_exits`）、单个策略停止线（`run_sleeve_stops`） | **有缺口**（§4.2 ①） | 先修缺口：停止状态下只执行计划中的减仓部分，不报错；累计止损检查照常执行 |
| 交易所条件单（S1 空头的 STOP_MARKET / TAKE_PROFIT_MARKET，closePosition） | 已挂的单照常在交易所生效 | 照常；`set-exits` 允许执行（只平不开） |
| 手动 `flatten` | 照常（先写 `STOP`，再只减仓） | 照常 |
| 周一无人值守调仓 | 整次不动，记 `STOPPED` | 在加交易锁、撤交易所条件单**之前**检查；整次不动（§6 ③） |
| 终端 `plan` | 不查 `STOP` | 拒绝，不保存计划，并说明原因 |
| 终端 `approve` | 不在前面查 `STOP`：**先撤交易所条件单，再在 `execute_plan` 里被拒**（§4.2 ②） | 在撤单之前检查并拒绝 |
| S4 `event-sleeve` | `STOP` 是阻断项：不入场；第 21 天退出和对冲减仓照常 | 同样作为阻断项 |

### 4.2 两处现有缺口（FACT，2026-11-10 离线复现）

复现方法：用 `tests/test_experimental_live.py` 里的 `FakeVenue` 和临时目录（不联网，不碰真实状态目录），3 个检查全部按预期复现。

① **重新轧差的退出被整单拒绝。**S1 和 S2（趋势跟踪）共用一个合约时，监控把 S1 的份额拿掉，净目标可能换方向。例：SOLUSDT 上 S1 空 50、S2 多 30，净 −20 USDT；拿掉 S1 后目标是 +30，`plan_rebalance` 给出 `BUY 0.2（减仓）`、`BUY 0.3（加仓）` 两笔。有 `STOP` 时，`execute_plan` 报 `KILL_SWITCH`，**一笔也不发**，减仓那笔也不发。这个异常还会让本次 `_monitor_run` 在累计止损检查（`experimental_trader.py:931`）之前就退出。下一次监控重算出的计划还是这样，所以只要停止标记一直在，累计止损这道检查就一直轮不到。
   - 现在什么时候会碰到：模拟盘上有 S1 + S2。主网目前只有 S1 和 S4，两者的合约不重叠；S2 按计划从 2026-11-16 起上主网，之后主网也会碰到。今天的 `STOP` 多半是在全部平仓之后才写的（累计止损、到期、`flatten`），所以碰不到这个缺口。**Kill Switch 不一样：它在仓位还在的时候按下**，接入之后这个缺口会经常被触发。

② **`approve` 先撤交易所条件单，再被拒绝或失败。**`cmd_approve` 先撤掉 S1 持仓和计划涉及合约上的条件单（`experimental_trader.py:700`），再调用 `execute_plan`（`:702`）。复现结果：有 `STOP` 时报 `KILL_SWITCH`，SOLUSDT、UNIUSDT 的条件单已经撤掉；下单失败（−2019，保证金不足）时也一样。两种情况下 `s1_exits.json` 都还写着"交易所挂着单"，而 `run_leg_exits` 会跳过它认为交易所挂着单的合约。结果是 S1 空头既没有交易所条件单，也没有监控兜底，要等到下一次调仓或手动 `set-exits`。`unattended-rebalance` 的调用顺序一样（撤单在 `:1363`，下单在 `:1365`）：前面的 `STOP` 检查能挡住停止标记这种情况，但中途下单失败同样会留下这个缺口（推断：调用顺序相同，未单独复现）。
   - 拒绝这一半，靠"先检查再撤单"就能修好，属于本提案。失败这一半和 Kill Switch 无关，修法是失败后把本周的条件单重新挂回去，或者至少把 `s1_exits.json` 标成"由监控执行"。它同样改变平仓行为，列为 §6 ⑦ 的一部分请你一起决定。

## 5. 读不到 Kill Switch 时：fail-closed 还是保持现状

| | fail-closed（建议） | 保持现状（fail-open） |
|---|---|---|
| 行为 | 读不到就按停止处理：不开新仓，平仓照常；状态变化时发一次 P0 告警，恢复时再发一次，不按 5 分钟一次刷屏 | 读不到就按"正常"继续交易 |
| 好处 | 和系统规则一致："UNKNOWN 永远不会变成 PASS"（CLAUDE.md） | 存储出问题不影响交易 |
| 代价 | 存储被删、被移走，或服务重装换了数据目录时，实验交易停止开仓，直到修好；周一调仓被跳过一次，交易簿要偏离目标一周 | Kill Switch 坏了没人知道，你以为按下就能停，其实停不了 |

**不要做：**实验交易器不能创建缺失的存储文件，也不能实例化 `KillSwitch` 去"读"它（§2"构造即写入"）。

## 6. 需要所有者决定

| 项 | 选项 | 建议 |
|---|---|---|
| ① 是否让实验交易器服从 Kill Switch | **甲** HTTP / **乙** 只读快照 / **丙** 路由写 `STOP` / **不做** | **乙**。不依赖服务在线，覆盖所有触发方式，恢复跟着 Kill Switch 走 |
| ② 以哪份存储为准 | `data/soak_demo/sigforge.db`（:8000 / :3000）/ 两份中任一处于停止就停 / `data/sigforge.db`（:8001 / :3001） | **`data/soak_demo/sigforge.db`**。"任一即停"更保守，但 `data/sigforge.db` 里没有执行真相，从 :3001 按下的停止没法用正常途径恢复，实验交易会一直停开新仓。:3001 页头要标明"不控制实验交易器"（§8 第 5 步） |
| ③ 停止状态下的周一调仓 | 整次不动（与 `STOP` 一致）/ 只减仓（与亏损预警线一致） | **整次不动**。只减仓会让交易簿只调一半，净敞口反而可能变大。所有非"正常"状态都只停新增风险，不联动平仓（REDUCING 是生产链路的紧急平仓，不代表要平实验账户）；要平仓，你运行 `flatten` |
| ④ 读不到时 | fail-closed / 保持现状 | **fail-closed**（§5） |
| ⑤ 熔断与告警 | 不计入无人值守连续失败熔断，停止时 P0 一次、恢复时一次 / 计入熔断 | **不计入**。停止是你主动做的（或读不到），不是失败；计入的话，按两次就会写 `STOP_UNATTENDED`，恢复时还得多删一个文件 |
| ⑥ 恢复方式 | 只经 Kill Switch 恢复（`RESUME_TRADING`，要求 :8000 运行时的执行真相已验证）/ 另设实验交易器专用的恢复 | **只经 Kill Switch**。代价：恢复要依赖模拟环境交易运行时能连上 Binance、执行真相已验证。恢复不了时只是继续停开新仓，平仓不受影响 |
| ⑦ 平仓缺口（§4.2）是否一并修 | 一并批准（① 停止时只执行减仓部分；② `plan` / `approve` 先检查再撤单，下单失败后恢复本周条件单）/ 另行提案 | **一并批准**。不修 ①，接入 Kill Switch 后监控会在累计止损之前反复出错。两处都会让平仓更容易发生，不会增加风险 |
| ⑧ 治理检查是否强制 | `security_boundary` 加一条：有例外的文件必须带 Kill Switch 检查，签字范围必须有 `kill_switch` 字段，否则 BLOCK / 不加 | **加**。否则以后有人删掉检查或字段，Kill Switch 会悄悄失效 |

## 7. 签字范围与 `security_boundary` 需要修订的地方

**签字范围** `docs/governance/2026-11-05-experimental-live-unattended-scope.json`：

- 沿用 2026-11-06 以来的做法（CHG-2026-11-030 起），在 `amendments` 里追加一条，带你的原话；文件路径不变。新增字段，示意如下（以批准的选项为准）：

  ```json
  "kill_switch": {
    "store": "data/soak_demo/sigforge.db",
    "blocks": "new risk only: increases, opens and event entries; closing paths never read it",
    "on_unreadable": "no_new_risk",
    "resume": "KillSwitch.resume on the same store (RESUME_TRADING); the trader never writes the store"
  }
  ```

- `load_scope` 解析这个字段；**字段缺失时保持现状**，这样代码合入和签字生效是两步，合入代码本身不改变行为。是否强制要求有这个字段，由 ⑧ 的治理检查负责。
- `bypasses` 的说明补半句："obeys the backend Kill Switch for new risk"。
- 如果你选择重签一个新范围文件、而不是追加修订，要同步改四处：`experimental_live.SCOPE_PATH`、`security_boundary._SCOPED_EXCEPTIONS`、`tests/governance/test_security_boundary.py:113`、`tests/test_experimental_live.py:1467`（CHG-2026-11-022 就是这么做的）。建议追加修订。

**治理检查** `src/sigforge/governance/checks/security_boundary.py`：

- 选乙或甲：交易器不新增下单调用，`_ORDER_CALL_PATTERNS` 的判断不变，这个检查**不需要改**。
- 如果批准 ⑧：在 `_SCOPED_EXCEPTIONS` 的放行条件里加两条：范围里有 `kill_switch` 字段；例外文件里调用了 Kill Switch 检查函数（AST 里按函数名查）。缺一条就 BLOCK。在 `tests/governance/test_security_boundary.py` 补测试。这一条改变了治理规则，要记入 CHANGE-LEDGER。
- 选丙：`api/frontend_bridge.py` 会写交易器的状态目录。不涉及下单，所以 `security_boundary` 不管，但要在范围里登记这条跨进程写入。

**其他：**CLAUDE.md 里的例外条款还写着 2026-11-04 的范围文件，代码实际用的是 2026-11-05 的（工作台设计 §8 第 3 项已经记了），这次一并改正，同时写上"服从 Kill Switch"。

## 8. 实施清单（批准后）

1. **记录：**签字范围追加修订（§7），CHANGE-LEDGER 新增一条（CHG 编号批准时分配），本文末尾补"批准与执行记录"。
2. **先写失败测试**（`tests/test_experimental_live.py`），逐条确认先失败、后通过：
   - 快照为 halted / reducing / recovery / emergency，或 `kill_switch=true`，或 `flatten_active=true` 时：`unattended-rebalance` 不下单、**不撤交易所条件单**、不加交易锁，记为 `KILL_SWITCH`，不计入熔断，告警一次；
   - `event-sleeve`：不入场；第 21 天退出和对冲减仓照常；
   - `plan` 拒绝且不保存计划；`approve` 在撤单之前拒绝；
   - `monitor`：累计止损、到期、事件风险、S4 停止线照常平仓；S1 周内退出和策略停止线只执行减仓部分；同一次运行里累计止损检查照常执行；
   - `flatten`、`set-exits` 照常；
   - 读不到（文件不存在、表缺失、JSON 损坏、未知 `schema_version`、库被锁超时）按停止处理，并且**断言存储文件没有被创建**；
   - 快照正常时，行为与现在完全相同（现有测试全绿）；
   - 下单失败后，本周的交易所条件单被恢复，或者 `s1_exits.json` 被标为"由监控执行"（§4.2 ②，如 ⑦ 批准）。
3. **实现（按乙）：**只读函数返回"正常 / 停止 / 读不到"和读取细节；四个新增风险入口在最前面检查：`plan`、`approve`、`unattended-rebalance`（在交易锁和撤单之前），以及 `event-sleeve`（作为阻断项）。`execute_plan` 里与 `STOP` 并列，再做一次兜底检查。监控里的两个平仓路径改为停止时只执行减仓部分（`reductions_only`）。
4. **状态与通知：**`status.json` 增加 `kill_switch`（状态、读取时间、存储路径）；新告警 `kill_switch_blocked`、`kill_switch_unknown`、`kill_switch_cleared` 在 `src/sigforge/notifications/policy.py` 登记级别（CHG-2026-11-022 有过告警漏登记、被降为 P3 的先例）。
5. **界面：**实验交易状态接口透出 `kill_switch`；"执行通道与风控"页把"Kill Switch 不覆盖实验交易器"改为显示实际状态；:3001 研究界面的页头标明它按的那份存储不控制实验交易器。GET 响应结构变了，同步更新 `tests/characterization/golden/`。
6. **验证：**先在临时目录里用存储副本验证；再在模拟环境由你在 :3000 页头按一次 Kill Switch，看模拟盘的监控、S4 演练（`--dry-run`）和状态页，然后恢复。注意：这一步也会冻结模拟环境的生产链路，属于正常现象。
7. **主网生效：**计划任务不用改（脚本相同）；生效时间由你确认。先在计划任务环境里做一次只读探测，确认读得到存储（§3 乙的 UNKNOWN）。

## 9. 不确定之处

- **UNKNOWN：**计划任务的隐藏窗口里，所有者账户能否只读打开 LocalSystem 服务的 WAL 库。读不到就会按 fail-closed 停开新仓。实施清单第 7 步先探测。
- **UNKNOWN：**:8001 分析后端现在是否在跑，你平时用不用 :3001 的页头按钮。这决定 ② 选"单份"还是"任一"的实际影响。
- **推断：**恢复依赖模拟环境交易运行时的执行真相。Binance 连不上时可能恢复不了，表现为实验交易继续停开新仓，平仓不受影响。
- **推断：**§4.2 ② 的"中途下单失败"在 `unattended-rebalance` 里同样存在（调用顺序相同），没有单独复现。

## 附：核实记录（2026-11-10）

- 只读查询两份存储（`sqlite3 "file:<db>?mode=ro"`，读取 `app_state` 的 `safety_state`、`execution_truth_state`、`kill_audit`）：结果见 §2"当前值"。没有写入。
- 离线复现（临时目录 + `FakeVenue`，不联网）：① 重新轧差的计划是 `[BUY 0.2 reduce, BUY 0.3 increase]`，有 `STOP` 时报 `KILL_SWITCH`，`/fapi/v1/order` 零调用；② 主网 `approve` 在有 `STOP` 时撤掉了 SOLUSDT、UNIUSDT 的条件单，然后报 `KILL_SWITCH`；下单返回 −2019 时撤单之后报 `ORDER_FAILED`，交易所上已经没有条件单，`s1_exits.json` 仍然列着它们。检查脚本放在会话临时目录，不入库。

## 批准与执行记录（CHG-2026-11-064）

**批准（2026-11-11）：**所有者原话"按建议批准"，回答"Kill Switch 提案要按建议批准吗？"。8 项全部按 §6 的建议：

| 项 | 批准的选项 |
|---|---|
| ① | 乙：只读查询 Kill Switch 的持久化快照 |
| ② | `data/soak_demo/sigforge.db`（:8000 / :3000 交易运行时） |
| ③ | 停止状态下的周一调仓整次不动 |
| ④ | 读不到按停止处理（fail-closed） |
| ⑤ | 不计入无人值守熔断；停止时 P0 一次，恢复时一次 |
| ⑥ | 只经 Kill Switch 恢复 |
| ⑦ | 两处平仓缺口一并修 |
| ⑧ | `security_boundary` 强制要求范围字段与检查函数 |

**执行（2026-11-11）：**

- **签字范围：**`amendments` 追加 CHG-2026-11-064（所有者原话），新增字段 `kill_switch`（`store`、`on_unreadable: no_new_risk`），`bypasses` 补上"obeys the backend Kill Switch for new risk"。其他字段不变。
- **只读查询：**`application/experimental_live.py` 新增 `KillSwitchSpec`、`read_kill_switch`（`sqlite3` 只读打开，`busy_timeout` 5 秒，`SafetySnapshot.from_dict` 解析，只 import 冻结区的数据类）。结果分三种：`normal`；`stopped`（状态不是 normal、`kill_switch` 为真或 `flatten_active` 为真）；`unreadable`（文件不存在、表或行缺失、JSON 损坏、未知 `schema_version`、库被锁超时）。从不创建或写入存储。`execute_plan` 在 `STOP` 旁边做兜底检查，只针对含加仓的计划。
- **四个新增风险入口：**`plan` 拒绝且不保存计划；`approve` 在撤交易所条件单之前拒绝（`STOP` 同样在撤单前拒绝）；`unattended-rebalance` 在加交易锁、撤单之前检查，整次不动，记为 `KILL_SWITCH`，不计入熔断；`event-sleeve` 作为阻断项，第 21 天退出与对冲减仓照常，`--dry-run` 只读不记录、不告警。
- **监控：**`status.json` 增加 `kill_switch`（状态、细节、存储路径、读取时间）；状态变化时告警一次（`kill_switch_blocked` / `kill_switch_unknown` 为 P0，`kill_switch_cleared` 为 P2），状态记在 `kill_switch.json`。
- **平仓缺口：**① S1 周内退出和单个策略停止线在 `STOP` 或 Kill Switch 停止时只执行减仓部分（`reductions_only`），同一次运行里的累计止损检查照常执行；② `approve` / `unattended-rebalance` 下单失败时，按交易所当前持仓把本周的条件单重新挂回（`restore_exits`），持仓已不在的合约不再挂；重新挂单失败则告警，并由监控按标记价执行。
- **治理：**`security_boundary` 的例外只在签字范围有 `kill_switch.store`、且 `experimental_live.py` 在 AST 里调用 `read_kill_switch` 时成立，否则 BLOCK。
- **界面与日报：**实验交易概览透出范围的 `kill_switch`；"执行通道与风控"和策略运行台显示交易器最近读到的状态；:3001 研究界面的 Kill Switch 按钮标明它不控制实验交易器；日报把 `KILL_SWITCH` 的调仓显示为"Kill Switch 停止中，未交易"（不算失败），并把停止或读不到列为待办。
- **测试：**`tests/test_experimental_live.py`（读取的三种结果与各种读不到、四个入口、监控两条平仓路径、两处缺口、状态与告警），`tests/governance/test_security_boundary.py`，`tests/test_daily_report.py`，`tests/test_bridge_experimental.py`；前端 `experimental.test.ts`、`strategyDesk.test.ts`。所有测试都先确认失败，再实现到通过。

**尚未完成（§8 第 6、7 步）：**由所有者在 :3000 页头按一次 Kill Switch 做模拟环境验证；主网生效时间由所有者确认。代码合入工作目录之后，计划任务下一次运行就会读取存储（§9 的 UNKNOWN：计划任务的隐藏窗口里能否只读打开 LocalSystem 服务的 WAL 库），读不到就按停止处理并告警。
