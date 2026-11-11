/** Health of the /api/binance/tickers poll: last successful update and the last error since. */
export interface TickerFeedStatus {
  updatedAt: number | null;
  error: string | null;
}
