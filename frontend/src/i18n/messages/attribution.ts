import { defineMessages } from '../define';

// 交易归因（#/models/attribution）：实验交易器在账户上的真实成交，按交易簿与合约归因（CHG-2026-11-063）。
export default defineMessages(
  {
    title: '交易归因',
    lede: '按真实成交归因：实验交易器在主网与 Binance Demo 账户上的每一笔成交，按交易簿和合约汇总已实现盈亏与手续费。',
    env: { mainnet: '主网', demo: '模拟盘（Binance Demo）' },
    refresh: '重新读取',
    loading: '读取中...',
    requestFailed: '读取失败：{error}',
    empty: '这个账户还没有成交记录（账户事件流没有写入成交）。',
    rail: {
      realized: '已实现盈亏（USDT）',
      fees: '手续费（USDT）',
      feesOther: '另有 {n} 笔以其他资产计费',
      net: '扣费后净额（USDT）',
      fills: '成交笔数',
      period: '{from} 至 {to}',
      notional: '成交额（USDT）',
    },
    book: {
      title: '按交易簿',
      meta: '周度组合包括每周一的调仓和它的周内退出；事件策略是 S4 碰过的合约；“非交易器订单”是交易器以外下的单（例如在 Binance 上手动下单）。',
      name: { weekly_book: '周度组合（S1 / S2）', event: '事件策略（S4）', other: '非交易器订单' },
      col: { book: '交易簿', symbols: '合约', fills: '成交', notional: '成交额', realized: '已实现盈亏', fees: '手续费', net: '净额' },
    },
    symbol: {
      title: '按合约',
      meta: '按净额绝对值从大到小。',
      col: { symbol: '合约', book: '交易簿', fills: '成交', buy: '买入数量', sell: '卖出数量', notional: '成交额', realized: '已实现盈亏', fees: '手续费', net: '净额', last: '最后成交' },
    },
    notes: {
      title: '口径',
      realized: '已实现盈亏取 Binance 每笔成交的已实现盈亏（只有平仓成交才有）；手续费只计以 USDT 收取的部分；不含资金费，也不含仍持有仓位的浮动盈亏（见孵化运行页与 OMS）。',
      sleeves: '周度组合里 S1 与 S2 合并成一个净目标下单，真实成交无法拆到单个策略；按策略的拆分是孵化运行页里的虚拟归因估算。',
      source: '来源：账户事件流 account_events.db，订单归属读实验交易器的下单账本（ledger.jsonl）；没有客户端订单号的补录成交按交易所订单号对回账本。',
      production: '生产链路（POST /trade）的成交归因：{n} 条记录。它只统计生产链路 OMS 的成交，而生产链路至今没有已授权的策略、没有成交，所以原来的归因页一直为空。',
    },
  },
  {
    title: 'Trade Attribution',
    lede: 'Attribution from real fills: every fill of the experimental trader on the mainnet and Binance Demo accounts, with realized PnL and fees by book and by contract.',
    env: { mainnet: 'Mainnet', demo: 'Demo (Binance Demo)' },
    refresh: 'Re-read',
    loading: 'Reading...',
    requestFailed: 'Read failed: {error}',
    empty: 'This account has no fills yet (the account event stream recorded none).',
    rail: {
      realized: 'Realized PnL (USDT)',
      fees: 'Fees (USDT)',
      feesOther: '{n} more charged in another asset',
      net: 'Net after fees (USDT)',
      fills: 'Fills',
      period: '{from} to {to}',
      notional: 'Traded notional (USDT)',
    },
    book: {
      title: 'By book',
      meta: 'The weekly book is the Monday rebalances and their exits inside the week; the event strategy is the contracts S4 touched; "non-trader orders" are orders placed outside the trader (for example by hand on Binance).',
      name: { weekly_book: 'Weekly book (S1 / S2)', event: 'Event strategy (S4)', other: 'Non-trader orders' },
      col: { book: 'Book', symbols: 'Contracts', fills: 'Fills', notional: 'Notional', realized: 'Realized PnL', fees: 'Fees', net: 'Net' },
    },
    symbol: {
      title: 'By contract',
      meta: 'Largest absolute net first.',
      col: { symbol: 'Contract', book: 'Book', fills: 'Fills', buy: 'Bought', sell: 'Sold', notional: 'Notional', realized: 'Realized PnL', fees: 'Fees', net: 'Net', last: 'Last fill' },
    },
    notes: {
      title: 'Basis',
      realized: 'Realized PnL is Binance’s per fill (closing fills only); fees count only what was charged in USDT; funding and the floating PnL of open positions are not included (see the incubation desk and OMS).',
      sleeves: 'S1 and S2 trade one net order per contract in the weekly book, so a real fill cannot be split between them; the per-strategy split is the virtual attribution estimate on the incubation desk.',
      source: 'Source: the account event stream (account_events.db); order ownership from the trader’s order ledger (ledger.jsonl); a backfilled fill without a client order id is matched to the ledger by its exchange order id.',
      production: 'Production chain (POST /trade) fill attribution: {n} records. It counts only the production OMS fills, and the production chain has had no authorized strategy and no fill, which is why the former attribution page was always empty.',
    },
  },
);
