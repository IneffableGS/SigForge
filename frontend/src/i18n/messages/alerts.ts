import { defineMessages } from '../define';

export default defineMessages(
  {
    priority: {
      P0: '紧急',
      P1: '重要',
      P2: '通知',
      P3: '仅记录',
    },
    all: '全部 {n}',
    searchPlaceholder: '搜索标题、正文、类型',
    refresh: '刷新',
    col: {
      time: '时间（UTC）',
      level: '级别',
      title: '标题',
      typeState: '类型 / 状态',
      delivery: '发送',
    },
    delivered: '已发送',
    suppressed: '未发送',
    failed: '失败',
    noBody: '（无正文）',
    detail: '策略原因：{policy}；未发送原因：{suppressed}；错误：{error}；证据：{evidence}',
    empty: '没有记录（事件日志从 2026-11-05 起开始记录）',
  },
  {
    priority: {
      P0: 'Urgent',
      P1: 'Important',
      P2: 'Notice',
      P3: 'Log only',
    },
    all: 'All {n}',
    searchPlaceholder: 'Search title, body, type',
    refresh: 'Refresh',
    col: {
      time: 'Time (UTC)',
      level: 'Level',
      title: 'Title',
      typeState: 'Type / State',
      delivery: 'Sent',
    },
    delivered: 'Sent',
    suppressed: 'Not sent',
    failed: 'Failed',
    noBody: '(no body)',
    detail: 'Policy reason: {policy}; not-sent reason: {suppressed}; error: {error}; evidence: {evidence}',
    empty: 'No records (the event log starts on 2026-11-05)',
  },
);
