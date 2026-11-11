import { defineMessages } from '../define';

// Execution desk: the live order chain's risk limits.
export default defineMessages(
  {
    sizing: {
      title: '实盘下单链路的风控上限',
      unavailable: '读不到后端风控上限（{error}）。',
      loading: '正在读取后端风控上限...',
      unavailableOld: '读不到后端风控上限（HTTP 404）：运行中的后端没有 /api/execution/risk-limits 接口。该接口在 2026-11-10 的提交 52142954 加入，后端进程启动得更早且不会自动重载，重启后端后即可显示。',
      maxPos: '单仓上限',
      maxPosValue: '账户权益的 {pct}%',
      notionalCap: '名义价值硬上限',
      maxLev: '杠杆上限',
      active: '活跃持仓',
      activeValue: '{n} / 上限 {max}',
    },
  },
  {
    sizing: {
      title: 'Risk Limits of the Live Order Chain',
      unavailable: 'The backend risk limits could not be read ({error}).',
      loading: 'Reading the backend risk limits...',
      unavailableOld: 'The backend risk limits could not be read (HTTP 404): the running backend has no /api/execution/risk-limits route. It was added in commit 52142954 on 2026-11-10; the backend process started earlier and does not reload, so it shows after a backend restart.',
      maxPos: 'Max Position Cap',
      maxPosValue: '{pct}% of account equity',
      notionalCap: 'Notional Hard Cap',
      maxLev: 'Leverage Cap',
      active: 'Active Positions',
      activeValue: '{n} / limit {max}',
    },
  },
);
