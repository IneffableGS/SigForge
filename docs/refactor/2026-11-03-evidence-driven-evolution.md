# 证据驱动的改进：方案收敛与第一轮实施（2026-11-03）

> 基线：`integrated` @ `75f8df07`。输入：`docs/research/global-quant-platform-benchmark/`（全球系统调研与对标）。
> 本轮改动于 2026-11-04 提交到分支 `research/evidence-driven-evolution`。冻结区零 diff。没有修改任何预注册锁定的文件，也没有改动阈值或门禁。

## 1. 重新审视：哪些判断变了

调研报告的建议是在"读文档和外部实跑"的层面得出的。本轮回到 SigForge 的代码与真实数据逐项复核，有四处判断发生变化：

| 原建议 | 复核发现 | 调整 |
|---|---|---|
| R2 在所有评估入口加退化信号守卫 | 在用的评估器（H-XREV、H-NEWINFO）已被预注册锁定，它们的因子也不是常数，这项守卫的实际收益很小。复核过程中反而发现了一个更严重的问题：规范多空函数**用前瞻收益打破因子并列**（§3 D1） | R2 收窄到新的发现层内部；D1 升为最高优先级，等待决定 |
| R3 通用前视检查器 | 面板构建本身就是 PIT 的，已有截断不变性测试；研究特征中没有递归指标 | 改为在发现层里"按构造保证 PIT"（因子函数只能拿到 ts 之前的数据）+ 金丝雀测试，不单独做检查器 |
| R4 / R6 / R7 发现层 | `exploration_accounting.py` 写好了，但 `src/` 和 `scripts/` 中**没有任何调用方**，10-25 / 10-26 的探索扫描都没有记账。另外，本地 Data Vision 库有 20 个币一整年的 5 分钟持仓量、多空比、主动买卖比（`data/binance_vision/vision.db`，2025-10-26 → 2026-10-31），资金费率也有一年。SigForge 独有的衍生品信息因此可以在一年历史上做探索性筛选，不必只靠 30–60 天的前瞻窗口 | 价值高于报告中的判断。但它依赖与 D1 相同的多空原语，**等 D1 决定后再做** |
| （报告未列出） | 4h 价格面板和 4h 衍生品面板 10-28 起停滞 6 天：先是 OI-41 计划任务损坏，11-03 补跑时又因一次 `NetworkError` 整个 4h 失败。面板脚本部分失败时退出码为 2，计划任务检查不把它当失败，健康矩阵里也没有面板这一项。这两个面板正是 H-XREV-4H 和 H-NEWINFO 4h 单元的数据源 | 新增 E1，**本轮已实施** |

不变的判断：R1（采集迁到常开主机）按所有者决定搁置；R5（按时点 universe）需要所有者决定；R8（组合层）等 HAR 波动率模型 2026-11-24 起的 paper 评估；R9–R13 和 N1–N8 维持报告结论。

## 2. 本轮实施

### E1 面板积累：瞬时网络错误重试 + 面板新鲜度可见【已实施、已验证】

| 项 | 内容 |
|---|---|
| 目标 | 前瞻评估依赖的面板不因一次网络抖动停更半天；面板停滞能被看到 |
| 证据 | `data/panels_v2/runs.ndjson`：最近 9 次运行里有 3 个"时间框架 × 运行"因单次 `NetworkError`（`exchangeInfo`）失败；11-03 运行后 4h 与 4h 衍生品面板仍停在 2026-10-28T00:00（停滞 153 小时）；`scripts/ops/check_scheduled_tasks.ps1` 只识别"无法启动"类结果码；`source_health.status_transitions` 只看远程源 |
| 改动 | `layer2_factor/universe_factor_panels.py`：`accumulate` 对 `ccxt.NetworkError` 按 30 s、120 s 重试两次，结果中记录 `attempts`（其他异常行为不变）；新增 `panel_freshness`（只读打开面板库，最新时点落后超过 2 根 bar + 1 小时即为 stale）。`scripts/ops/accumulate_factor_panels.py`：在所有面板构建完成后把 `freshness` 写入 `status.json` / `runs.ndjson`。`layer1_data/source_health.py`：`local` 一节新增 `factor_panels_v2` 行，任一时间框架或子面板失败、或任一面板 stale 即为 DEGRADED，状态文件超过 13 小时未更新为 UNKNOWN |
| 依赖方向 | `source_health`（layer1）只读状态文件，不引用 layer2；新鲜度由脚本（接口层）计算 |
| 测试 | 先失败后通过：`tests/test_v2_panels.py`（重试成功、重试用尽、面板停滞判定）、`tests/test_source_health.py::test_local_collectors_factor_panels`、新增 `tests/test_accumulate_factor_panels_script.py` |
| 端到端 | 用 x64 `.venv`（与计划任务相同）运行一次 `accumulate_factor_panels.py`：1 分 46 秒、退出码 0；4h 面板补上 37 个时点（约 6.2 天）；4h 衍生品面板 194 → 231 个时点；`stale panels: none`；健康矩阵 `factor_panels_v2` 行 `OK / all panels ok`（运行前为 `DEGRADED / failed: 4h`） |
| 对外接口 | `/api/data-sources/health` 的 `local` 列表多一行，顶层结构不变（golden 只记录结构，无需更新）；前端 `SourceHealthPanel` 按通用字段渲染 |
| 副作用 / 风险 | 失败的时间框架最多多等 150 秒；`status.json` 新增字段（只增不改）。计划任务直接运行工作区代码，提交之前下一次 `SigForge-Factor-Panels-V2` 运行就会使用新代码 |
| 回退 | 还原上述三个文件即可，数据无需处理（写入是幂等 upsert） |

## 3. 需要所有者决定的事项（2026-11-03 已全部批准并执行，见 §7）

### D1 规范多空函数用前瞻收益打破因子并列【最高优先级】

- **问题**【源码】：`layer7_evolution/alpha/measure.py` `factor_long_short_returns` 用 `sorted((factor_value, forward_return))` 排序。因子值并列时，按**前瞻收益**决定谁进多头、谁进空头。
  - `long` 方向：并列中收益高的进多头 → 结果**虚高**；
  - `short` 方向：结果**虚低**。
- **影响面**：
  - 冻结评估器 `h_xrev.py`、`h_newinfo.py` 调用了它，但锁文件只哈希了这两个评估器，没有哈希 `measure.py`；
  - `validation_runner` 的因子风险关（证据标识 `factor_long_short_q30_v1`）也用它。
- **量化**【SigForge-FACT，只读，在面板库副本上用正式函数核对过一致】：

  | 因子 / 方向 | 有并列的时点 | 现有实现 | 中性（并列按分数加权） | 偏差 |
  |---|---|---|---|---|
  | `funding` short（= H-FUND-4H） | 63.9%（主要是默认费率 0.0001） | −16.43 bps/期 | −3.19 bps/期 | **−13.24 bps/期**；194 期中 54 期受影响，受影响期平均 −47.6 bps |
  | `funding` long | 同上 | +16.43 | +3.19 | **+13.24（虚高）** |
  | `ret_4h` short（= H-XREV-4H） | 5.9% | +0.61 | +0.67 | −0.05，可忽略 |
  | `taker_4h`、`oiconf_4h`、`flow_1h`、`ret_1d` | 0%–0.5% | — | — | 0 |

  脚本见附录 A（思路：`current` 复现现有排序；`fractional` 让跨越分位边界的并列组按等比例分数权重持有）。
- **需如实披露**：这次量化用的是面板全部时点，其中包括 H-NEWINFO 冻结（10-26T00:00）之后的约 13 个 4h 时点。它们只是混在 194 期的整体平均里，没有单独查看冻结后的结果。修复方式只取决于并列怎么处理，不取决于结果。
- **选项**：
  1. **（推荐）** 在 `factor_long_short_returns` 中改为与收益无关的并列处理（推荐分数加权；或按 symbol 排序这种确定性规则），作为新的证据版本 `factor_long_short_q30_v2` 引入，`v1` 保留用于复现历史证据。对 H-FUND-4H、H-XREV-4H，在单次评估运行**之前**做一次记录在案的修订（CHANGE-LEDGER）：修正的是实现错误，不是假设，而且目前两个单元都还是 EVIDENCE MISSING，没有看过评估结果。
  2. 函数修复按 v2 引入，但两个预注册单元仍按冻结时的 v1 评估，并在结论里披露偏差（H-FUND-4H 约 −13 bps/期，偏保守，不会造成假 PASS）。
  3. 不修复，只登记披露。不推荐：`long` 方向的 claim 会被系统性高估。
- **为什么不能自行处理**：这会改变预注册单元的评估口径和 claim 证据的语义，属于授权边界内的事项。

### D2 发现层（R4 / R6 / R7 合并）开工与范围

依赖 D1（共用多空原语）。建议的最小范围：
- 一个探索性筛选函数：输入为面板，或按构造保证 PIT 的因子函数；
- 输出一张"探索卡"：RankIC 与块 bootstrap 区间、换手、按全换手与按实际换手两种口径扣 34 bps 后的多空、对基线因子正交化后的增量 RankIC、退化信号检查；
- 每次运行自动写入 `exploration_accounting`，结果字段避开该模块禁止的正式名称，结论只作为是否预注册的参考；
- 第一批用途：在 Data Vision 一年历史上筛选衍生品因子（主动买卖比、持仓量变化、大户多空比、资金费率的低换手版本），并在 4h / 1d 面板上复现 `l2_xs_ranker_scan.py` 的单因子反转数字，作为工具本身的验收。

需要决定的是：是否开工，以及新概念的名称（按 `naming-conventions.md` §3 先登记）。

### D3 本地采集器 / 面板故障是否进入邮件告警

现状：`status_transitions` 只看远程源，`local` 一节（行情流、衍生品积累、Data Vision、面板）的故障不发邮件。本轮新增的面板行同样只在界面上可见。扩大告警范围会改变 HG-NOTIFY-EMAIL-1026 批准的通知范围，而且笔记本待机时行情流会频繁变成 DEGRADED，有告警疲劳风险。建议：只对"支撑预注册单元的面板"开启告警。

### D4 按时点 universe（R5）

同调研报告，需要新增受治理的 universe 版本。可以先只做量化：同一扫描在静态 universe 与按时点 universe 上的差异。

### D5 归档候选

- 11-13 LLM A/B 出结果后，归档没有正向证据的 LLM 组件（S1）；
- bandit / PPO / 情景仿真（S2）；
- Freqtrade 集成（S3，调用方待核实）。

## 4. 本轮明确不做的事及原因

| 事项 | 原因 |
|---|---|
| 修改 `measure.py` 或任何冻结评估器 | 等 D1 决定 |
| 发现层 | 等 D1、D2 |
| 退化信号守卫推广到所有评估器 | 收益小（见 §1）；纳入发现层 |
| 存储改列式、组合层、对账、MCP、Numerai | 维持调研报告结论：目前没有数据支持或前置条件 |
| 采集迁移 | 所有者已搁置 |

## 5. 验证记录

- 改动文件的定向测试：`tests/test_v2_panels.py`、`tests/test_source_health.py`、`tests/test_accumulate_factor_panels_script.py` 共 28 passed；新增测试均先失败后通过。
- `ruff check`（CI 版本 0.17.1）：改动文件全部通过。
- 全量测试：见 §6。
- 冻结区：`git diff --stat HEAD -- <6 个冻结路径>` 为空。

## 6. 全量测试结果

`.venv`（x64）`pytest -q -n 4 --dist load --timeout=900 -m "not windows_only and not embedding_integration" --ignore=tests/test_tsfm_kronos_inference.py`：**8860 passed，21 skipped，0 failed**（5 分 32 秒，无 worker 崩溃），包含本轮全部改动。

## 7. 第二轮：D1–D5 执行（HG-EVOLVE-1103，所有者 2026-11-03 批准全部推荐）

决定记录 `docs/governance/2026-11-03-evolution-human-gate-decision.md`，台账 CHG-2026-11-001～005。

| 项 | 改动 | 验证 | 结果 |
|---|---|---|---|
| D1 并列处理 | `measure.factor_long_short_returns` 默认分数加权；新增公共函数 `long_short_leg_weights`（发现层与多空收益共用，不另造第二套）；证据标识 `factor_long_short_q30_v2`；预注册修订文档 | `test_factor_long_short_ties.py` 4 项先失败后通过；H-XREV / H-NEWINFO / 验证流程相关 22 个测试文件 162 passed；锁文件哈希 10/10 一致 | 冻结前 181 期 `funding` short：v1 −16.35 → v2 −2.47 bps/期 |
| D3 告警 | `ALERTING_LOCAL = ("factor_panels_v2",)` | `test_status_transitions_alert_on_the_factor_panels_only_among_local_rows` 先失败后通过 | 面板故障与恢复会发送 P2 邮件（邮件渠道是否已配置不在本次范围内，未配置时只记日志） |
| D2 发现层 | `factor_screen.py`、`vision_derivative_factors.py`、`factor_screen_batch.py` | 5 + 2 项新测试（含"未来数据替换后因子不变"）；工具验收复现旧扫描 | 首批 10 个候选扣成本后都没有优势（见下表） |
| D4 按时点 universe | `pit_membership.py`、`pit_universe_survivorship.py` | 2 项新测试 | 幸存者偏差约 +8 bps/天 |
| D5 归档 | 只做核实与方案 | — | Freqtrade 集成不归档；其余登记为 OI-45 |

**D2 首批筛选**（发现窗口截至 2026-10-25T20:00，单边往返成本 17 bps，DSR 试验数 10；结果见 `data/research/factor_screen_20261103.json`，账本 `data/research/discovery/exploration_ledger.jsonl`）：

| 时间框架 | 因子（声明方向） | 方向调整后 RankIC | 毛收益 bps/期 | 平均换手 | 按换手扣成本后 | bootstrap 区间 |
|---|---|---|---|---|---|---|
| 4h | taker 主动买卖比（long） | −0.013 | −2.53 | 0.55 | −21.2 | [−23.8, −18.6] |
| 4h | 持仓量变化（long） | −0.001 | +0.90 | 0.64 | −20.9 | [−23.7, −18.1] |
| 4h | 大户持仓多空比（long） | −0.007 | −0.37 | 0.06 | −2.3 | [−4.4, −0.1] |
| 4h | 全市场账户多空比（short） | −0.016 | +0.49 | 0.05 | −1.3 | [−4.1, +1.6] |
| 4h | 资金费率（short） | −0.005 | −1.55 | 0.25 | −10.2 | [−12.7, −7.7] |
| 1d | taker 主动买卖比（long） | −0.031 | −6.16 | 0.45 | −21.5 | [−37.3, −5.4] |
| 1d | 持仓量变化（long） | +0.006 | +10.81 | 0.70 | −13.1 | [−31.0, +4.4] |
| 1d | 大户持仓多空比（long） | −0.010 | +3.94 | 0.13 | −0.6 | [−16.2, +16.5] |
| 1d | 全市场账户多空比（short） | −0.045 | +3.38 | 0.14 | −1.4 | [−19.5, +18.5] |
| 1d | 资金费率（short） | −0.020 | −9.39 | 0.56 | −28.3 | [−42.2, −15.1] |

解读：
- 低换手的仓位比因子成本很低，但毛收益也接近 0；高换手的因子毛收益抵不过成本。
- H-TAKER-4H 和 H-FUND-4H 的历史近似（`vis_*` 定义与冻结版本不同）方向不利，推断这两个前瞻单元大概率得出 FAIL（预注册不变，结论以单次评估为准）。
- 1d 全市场账户多空比的方向调整后 IC 为 −0.045，即反向可能更好。这是看到结果之后才得出的观察，若要检验必须新开预注册，并把本批 10 次试验计入。
- **本批没有值得预注册的候选。**

**D4 幸存者偏差**（2023-03-02 至 2026-10-24，1,333 天；`data/research/pit_universe_survivorship_20261103.json`）：
- 按时点前 20 共用到 152 个交易对，其中 135 个不在 v2，18 个现已停止交易，平均每天与 v2 重合 10.4 个；
- 成员等权日均前瞻收益：v2 +6.14 bps，按时点 −1.82 bps，差约 8 bps/天（下限：交易所彻底移除的交易对缺失）；
- `ret_1d` 反转：IC 0.0204 / 0.0189，扣成本后 −25.6 / −22.2 bps/期，结论不变。
- **含义**：横截面多空研究受影响很小；凡是用 v2 名单回看历史的绝对收益、纯多或择时类结果，都应改用按时点成员资格，否则会被高估。

**对后续优先级的影响**：
1. 价格因子和这批衍生品因子都没有在扣成本后显示优势，与 OI-11 的结论一致。下一批假设应优先考虑低换手、有独立信息、且不依赖静态名单的方向。
2. 2026-11-13 OI-27 结束后执行 OI-45 的归档迁移。
3. 2026-11-24 起 HAR 波动率模型的前瞻评估，是目前唯一有望进入 paper 的能力。

## 附录 A：并列偏差量化脚本

以只读 URI 打开 `data/panels_v2/*.db`，运行：`python -I tie_bias.py data`。

```python
"""Quantify the tie-break bias of measure.factor_long_short_returns on the live v2 panels (read-only).

current    : sorted((factor, forward_return))  -> ties ordered by the forward return (the existing code)
symbol     : ties ordered by symbol name       -> independent of the future
fractional : a tied group straddling a leg boundary is held with equal fractional weight
"""
from __future__ import annotations

import sqlite3
import statistics
import sys
from collections import defaultdict

DATA = sys.argv[1]
Q = 0.3


def load(db: str, fid: str, horizon: str):
    c = sqlite3.connect(f"file:{DATA}/panels_v2/{db}?mode=ro", uri=True)
    fv = defaultdict(dict)
    for ts, sym, v in c.execute("select ts, symbol, value from factor_values where factor_id=?", (fid,)):
        if v is not None:
            fv[ts][sym] = float(v)
    fw = defaultdict(dict)
    for ts, sym, r in c.execute("select ts, symbol, return_pct from forward_returns where horizon=?", (horizon,)):
        if r is not None:
            fw[ts][sym] = float(r)
    return fv, fw


def leg_means(items, k, mode):
    """items: list of (factor, symbol, ret). Returns (top_mean, bottom_mean)."""
    if mode == "current":
        pairs = sorted((f, r) for f, _, r in items)
        return sum(r for _, r in pairs[-k:]) / k, sum(r for _, r in pairs[:k]) / k
    if mode == "symbol":
        s = sorted(items, key=lambda x: (x[0], x[1]))
        return sum(x[2] for x in s[-k:]) / k, sum(x[2] for x in s[:k]) / k
    # fractional: weight = share of the leg's k slots that fall on each value group
    s = sorted(items, key=lambda x: x[0])
    groups = []
    for f, _, r in s:
        if groups and groups[-1][0] == f:
            groups[-1][1].append(r)
        else:
            groups.append((f, [r]))

    def take(gs):
        need, total = k, 0.0
        for _, rs in gs:
            if need <= 0:
                break
            w = min(1.0, need / len(rs))
            total += w * sum(rs)
            need -= w * len(rs)
        return total / k
    return take(list(reversed(groups))), take(groups)


def series(fv, fw, direction, mode):
    sign = -1.0 if direction == "short" else 1.0
    out = []
    for ts in sorted(fv):
        items = [(fv[ts][s], s, fw[ts][s]) for s in fv[ts] if s in fw.get(ts, {})]
        if len(items) < 2:
            continue
        k = min(max(1, int(len(items) * Q)), len(items) // 2)
        top, bottom = leg_means(items, k, mode)
        out.append(sign * (top - bottom) * 1e4)
    return out


for db, fid, horizon, direction in [
    ("factor_panel_v2_4h_deriv.db", "funding", "4h", "short"),
    ("factor_panel_v2_4h_deriv.db", "funding", "4h", "long"),
    ("factor_panel_v2_4h.db", "ret_4h", "4h", "short"),
    ("factor_panel_v2_4h.db", "ret_4h", "4h", "long"),
    ("factor_panel_v2_1d.db", "ret_1d", "1d", "short"),
]:
    fv, fw = load(db, fid, horizon)
    res = {m: series(fv, fw, direction, m) for m in ("current", "symbol", "fractional")}
    n = len(res["current"])
    means = {m: statistics.fmean(v) for m, v in res.items()}
    diff = [a - b for a, b in zip(res["current"], res["fractional"])]
    affected = sum(1 for d in diff if abs(d) > 1e-9)
    print(f"{fid:8s} {direction:5s} n={n:5d} gross bps/period: current={means['current']:+7.2f} "
          f"symbol={means['symbol']:+7.2f} fractional={means['fractional']:+7.2f} "
          f"bias(current-fractional)={statistics.fmean(diff):+6.2f} periods_affected={affected} "
          f"mean_bias_when_affected={(sum(diff) / affected if affected else 0):+7.2f}")
```

输出（2026-11-03）：

```text
funding  short n=  194 gross bps/period: current= -16.43 symbol=  -2.99 fractional=  -3.19 bias(current-fractional)=-13.24 periods_affected=54 mean_bias_when_affected= -47.57
funding  long  n=  194 gross bps/period: current= +16.43 symbol=  +2.99 fractional=  +3.19 bias(current-fractional)=+13.24 periods_affected=54 mean_bias_when_affected= +47.57
ret_4h   short n= 2204 gross bps/period: current=  +0.61 symbol=  +0.65 fractional=  +0.67 bias(current-fractional)= -0.05 periods_affected=19 mean_bias_when_affected=  -6.13
ret_4h   long  n= 2204 gross bps/period: current=  -0.61 symbol=  -0.65 fractional=  -0.67 bias(current-fractional)= +0.05 periods_affected=19 mean_bias_when_affected=  +6.13
ret_1d   short n= 1467 gross bps/period: current=  -5.38 symbol=  -5.38 fractional=  -5.38 bias(current-fractional)= +0.00 periods_affected=0 mean_bias_when_affected=  +0.00
```

正式函数核对（在 `factor_panel_v2_4h_deriv.db` 的副本上调用 `measure.factor_long_short_returns`，`funding`、`short`、`cost_bps=0`）：`canonical funding short gross bps/period: -16.43 n 194`，与 `current` 一致。注意以上数字取自 E1 端到端运行**之前**的面板（4h 衍生品面板 194 个时点）。
