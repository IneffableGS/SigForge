import { defineMessages } from '../define';

// Shared list pager (alerts, audit log) and the copyable CLI command chip.
export default defineMessages(
  {
    perPage: '每页',
    size: '{n} 行',
    range: '第 {from} - {to} 条 / 共 {total} 条',
    first: '首页',
    prev: '上一页',
    pageLabel: '第',
    inputTitle: '输入页码并按回车跳转',
    of: '/ {n} 页',
    next: '下一页',
    last: '末页',
    copy: '复制命令',
    copied: '已复制',
  },
  {
    perPage: 'Per page',
    size: '{n} rows',
    range: '{from} - {to} of {total}',
    first: 'First page',
    prev: 'Previous page',
    pageLabel: 'Page',
    inputTitle: 'Type a page number and press Enter to jump',
    of: 'of {n}',
    next: 'Next page',
    last: 'Last page',
    copy: 'Copy command',
    copied: 'Copied',
  },
);
