import { defineMessages } from '../define';

export default defineMessages(
  {
    title: '数据源健康',
    window: '{hours}h 窗口，最近探测 {age}，仅观测，不作门禁',
    refresh: '刷新',
    unavailable: '数据源健康不可用：{error}',
    gaps:
      '流数据缺口：{symbols} 个币共 {gaps} 段、{minutes} 分钟（最长 {longest} 分钟，最低覆盖率 {coverage}%），成交已补 {filled} 段，盘口无法补回，报告 {age}',
    observed: '实际取数观测（分析运行时记录；需 key 的源经所在数据栈体现）',
    status: {
      OK: '正常',
      DEGRADED: '降级',
      DOWN: '不可用',
      UNKNOWN: '未知',
      NOT_PROBED: '未配置密钥',
    },
    col: {
      source: '数据源',
      type: '类型',
      status: '状态',
      availability: '可用率',
      lastOk: '最近成功',
      note: '备注',
    },
  },
  {
    title: 'Data Source Health',
    window: '{hours}h window, last probe {age}, observation only, never a gate',
    refresh: 'Refresh',
    unavailable: 'source health unavailable: {error}',
    gaps:
      'Stream gaps: {gaps} segment(s), {minutes} min across {symbols} symbol(s) (longest {longest} min, min coverage {coverage}%), {filled} trade segment(s) backfilled, order book not recoverable, report {age}',
    observed: 'Observed fetches (recorded during analysis runs; keyed sources appear via their data stack)',
    status: {
      OK: 'OK',
      DEGRADED: 'DEGRADED',
      DOWN: 'DOWN',
      UNKNOWN: 'UNKNOWN',
      NOT_PROBED: 'NOT PROBED',
    },
    col: {
      source: 'Source',
      type: 'Type',
      status: 'Status',
      availability: 'Avail.',
      lastOk: 'Last ok',
      note: 'Note',
    },
  },
);
