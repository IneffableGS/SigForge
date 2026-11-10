import { defineMessages } from '../define';

export default defineMessages(
  {
    title: '审计记录',
    subtitle: '后端持久化的事件总线与决策账本，加上本次浏览器会话的操作记录。记录只追加，但没有做哈希链或签名。',
    tab: {
      events: '事件总线',
      decisions: '决策账本',
      session: '本会话操作',
    },
    scope: {
      runtime: '当前后端',
      workspace: '研究工作区',
    },
    readout: {
      store: '存储',
      total: '记录数',
      span: '时间跨度',
      integrity: '完整性',
      integrityValue: '只追加（约定）',
      integrityNote: '没有哈希链或签名：这里能证明"记了什么"，不能证明"没被改过"',
    },
    allKinds: '全部类型（{n}）',
    refresh: '刷新',
    col: {
      time: '时间',
      kind: '类型',
      origin: '来源',
      correlation: '关联 ID',
      payload: '负载',
    },
    truncated: '仅显示前 {shown} 个字符，共 {total} 个',
    emptyStore: '这个存储没有记录（{source}）。',
    session: {
      note: '本会话操作只存在浏览器内存里（最多 100 条），刷新页面后清空，不写入后端。',
      searchPlaceholder: '搜索操作记录...',
      allPlanes: '全部平面',
      allLevels: '全部级别',
      export: '导出 JSON',
      empty: '本会话还没有操作记录，或没有符合筛选条件的记录。',
    },
  },
  {
    title: 'Audit Log',
    subtitle: 'The backend’s persisted event bus and decision ledger, plus this browser session’s operations. Rows are append-only but not hash-chained or signed.',
    tab: {
      events: 'Event bus',
      decisions: 'Decision ledger',
      session: 'This session',
    },
    scope: {
      runtime: 'This backend',
      workspace: 'Research workspace',
    },
    readout: {
      store: 'Store',
      total: 'Records',
      span: 'Time span',
      integrity: 'Integrity',
      integrityValue: 'Append-only (by convention)',
      integrityNote: 'No hash chain or signature: this shows what was recorded, not that it was never altered',
    },
    allKinds: 'All types ({n})',
    refresh: 'Refresh',
    col: {
      time: 'Time',
      kind: 'Type',
      origin: 'Origin',
      correlation: 'Correlation ID',
      payload: 'Payload',
    },
    truncated: 'Showing the first {shown} of {total} characters',
    emptyStore: 'This store holds no records ({source}).',
    session: {
      note: 'Session operations live only in browser memory (at most 100), clear on reload and are never written to the backend.',
      searchPlaceholder: 'Search operations...',
      allPlanes: 'All planes',
      allLevels: 'All levels',
      export: 'Export JSON',
      empty: 'No operations in this session yet, or none match the filters.',
    },
  },
);
