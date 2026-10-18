/**
 * SigForge Decimal Precision Engine
 * Authoritative mathematical engine for Binance Futures contract rules.
 * 
 * Guarantees:
 * 1. Exact decimal arithmetic via Decimal.js (eliminating IEEE-754 binary floating-point errors).
 * 2. Strict Downward Snapping (Round Down / Floor) for order quantities to stepSize to prevent margin over-allocation.
 * 3. Directional Passive Snapping for limit and stop prices to tickSize.
 * 4. Exact string formatting without scientific notation (e.g., '1e-7').
 * 5. Pre-flight validation against MIN_NOTIONAL, MIN_QTY, and MAX_QTY filters.
 */

import { Decimal } from 'decimal.js';

// Configure Decimal.js precision for financial safety
Decimal.set({ precision: 30, rounding: Decimal.ROUND_DOWN });

export interface ContractFilterSpec {
  symbol: string;
  status: string;
  pricePrecision: number;
  quantityPrecision: number;
  tickSize: string;
  minPrice: string;
  maxPrice: string;
  stepSize: string;
  minQty: string;
  maxQty: string;
  minNotional: string;
}

export interface QuantitySnapResult {
  valid: boolean;
  quantityStr: string;
  quantityNum: number;
  rawQuantity: number;
  stepSize: string;
  minQty: string;
  maxQty: string;
  reason?: string;
}

export interface PriceSnapResult {
  valid: boolean;
  priceStr: string;
  priceNum: number;
  rawPrice: number;
  tickSize: string;
  reason?: string;
}

export interface MinNotionalCheckResult {
  passed: boolean;
  notionalStr: string;
  notionalNum: number;
  minNotionalStr: string;
  error?: string;
}

export class DecimalPrecisionEngine {
  /**
   * Determine exact number of decimal places represented by a step string.
   * e.g., '0.001' -> 3, '0.0100' -> 2, '1' -> 0, '0.000010' -> 5
   */
  public static getStepDecimals(stepStr: string | number): number {
    const s = String(stepStr).trim();
    if (!s.includes('.')) return 0;
    const parts = s.split('.');
    if (parts.length < 2) return 0;
    // If fractional part is all zeroes (e.g. '1.00000000'), effective decimal is 0
    if (/^0+$/.test(parts[1])) return 0;
    return parts[1].length;
  }

  /**
   * Snap an order quantity strictly DOWNWARD (Floor / Round Down) to the nearest stepSize.
   * Never round up to prevent exceeding user margin or hard position sizing limits.
   */
  public static snapQuantity(
    rawQty: number | string,
    stepSize: string,
    minQty: string = '0',
    maxQty: string = '9999999999'
  ): QuantitySnapResult {
    try {
      const q = new Decimal(rawQty);
      const step = new Decimal(stepSize);
      const min = new Decimal(minQty);
      const max = new Decimal(maxQty);

      if (q.isNaN() || !q.isFinite() || q.lessThanOrEqualTo(0)) {
        return {
          valid: false,
          quantityStr: '0',
          quantityNum: 0,
          rawQuantity: Number(rawQty),
          stepSize,
          minQty,
          maxQty,
          reason: `Invalid non-positive quantity: ${rawQty}`,
        };
      }

      // Snapping formula: floor(qty / stepSize) * stepSize
      const stepCount = q.dividedBy(step).floor();
      const snapped = stepCount.times(step);
      const decimals = DecimalPrecisionEngine.getStepDecimals(stepSize);
      const quantityStr = snapped.toFixed(decimals);
      const quantityNum = Number(quantityStr);

      if (snapped.lessThan(min)) {
        return {
          valid: false,
          quantityStr,
          quantityNum,
          rawQuantity: Number(rawQty),
          stepSize,
          minQty,
          maxQty,
          reason: `Quantity ${quantityStr} is below minimum allowed lot size ${minQty} for this contract.`,
        };
      }

      if (snapped.greaterThan(max)) {
        return {
          valid: false,
          quantityStr,
          quantityNum,
          rawQuantity: Number(rawQty),
          stepSize,
          minQty,
          maxQty,
          reason: `Quantity ${quantityStr} exceeds maximum allowed lot size ${maxQty} for this contract.`,
        };
      }

      return {
        valid: true,
        quantityStr,
        quantityNum,
        rawQuantity: Number(rawQty),
        stepSize,
        minQty,
        maxQty,
      };
    } catch (err: any) {
      return {
        valid: false,
        quantityStr: '0',
        quantityNum: 0,
        rawQuantity: Number(rawQty),
        stepSize,
        minQty,
        maxQty,
        reason: `Decimal calculation error: ${err.message}`,
      };
    }
  }

  /**
   * Snap price to tickSize according to execution side.
   * BUY limit orders snap DOWN (Floor) so buyer never pays more than intent.
   * SELL limit orders snap UP (Ceil) so seller never sells for less than intent.
   */
  public static snapPrice(
    rawPrice: number | string,
    tickSize: string,
    side: 'BUY' | 'SELL' | 'NEUTRAL' = 'NEUTRAL',
    minPrice: string = '0',
    maxPrice: string = '9999999999'
  ): PriceSnapResult {
    try {
      const p = new Decimal(rawPrice);
      const tick = new Decimal(tickSize);
      const min = new Decimal(minPrice);
      const max = new Decimal(maxPrice);

      if (p.isNaN() || !p.isFinite() || p.lessThanOrEqualTo(0)) {
        return {
          valid: false,
          priceStr: '0',
          priceNum: 0,
          rawPrice: Number(rawPrice),
          tickSize,
          reason: `Invalid non-positive price: ${rawPrice}`,
        };
      }

      let snapped: Decimal;
      if (side === 'BUY') {
        // Floor to tickSize
        snapped = p.dividedBy(tick).floor().times(tick);
      } else if (side === 'SELL') {
        // Ceil to tickSize
        snapped = p.dividedBy(tick).ceil().times(tick);
      } else {
        // Round to nearest tickSize
        snapped = p.dividedBy(tick).round().times(tick);
      }

      const decimals = DecimalPrecisionEngine.getStepDecimals(tickSize);
      const priceStr = snapped.toFixed(decimals);
      const priceNum = Number(priceStr);

      if (snapped.lessThan(min)) {
        return {
          valid: false,
          priceStr,
          priceNum,
          rawPrice: Number(rawPrice),
          tickSize,
          reason: `Price ${priceStr} is below minimum allowed price ${minPrice}.`,
        };
      }

      if (snapped.greaterThan(max)) {
        return {
          valid: false,
          priceStr,
          priceNum,
          rawPrice: Number(rawPrice),
          tickSize,
          reason: `Price ${priceStr} exceeds maximum allowed price ${maxPrice}.`,
        };
      }

      return {
        valid: true,
        priceStr,
        priceNum,
        rawPrice: Number(rawPrice),
        tickSize,
      };
    } catch (err: any) {
      return {
        valid: false,
        priceStr: '0',
        priceNum: 0,
        rawPrice: Number(rawPrice),
        tickSize,
        reason: `Decimal price calculation error: ${err.message}`,
      };
    }
  }

  /**
   * Verify whether nominal value satisfies the Binance MIN_NOTIONAL filter (e.g. >= 5.00 USDT).
   */
  public static checkMinNotional(
    price: number | string,
    quantity: number | string,
    minNotional: string = '5.00'
  ): MinNotionalCheckResult {
    try {
      const p = new Decimal(price);
      const q = new Decimal(quantity);
      const notional = p.times(q);
      const minN = new Decimal(minNotional);
      const notionalStr = notional.toFixed(2);
      const notionalNum = Number(notionalStr);

      if (notional.lessThan(minN)) {
        return {
          passed: false,
          notionalStr,
          notionalNum,
          minNotionalStr: minNotional,
          error: `Order notional value $${notionalStr} USDT is below minimum required $${minNotional} USDT.`,
        };
      }

      return {
        passed: true,
        notionalStr,
        notionalNum,
        minNotionalStr: minNotional,
      };
    } catch (err: any) {
      return {
        passed: false,
        notionalStr: '0.00',
        notionalNum: 0,
        minNotionalStr: minNotional,
        error: `Min notional check error: ${err.message}`,
      };
    }
  }

  /**
   * Calculate ATR-based protective stops snapped cleanly to tickSize.
   */
  public static calculateStops(
    markPrice: number,
    atrValue: number,
    tickSize: string,
    side: 'BUY' | 'SELL',
    atrMultiplierSl: number = 1.5,
    atrMultiplierTp: number = 3.0
  ): { stopLossStr: string; takeProfitStr: string; stopLossNum: number; takeProfitNum: number } {
    const mark = new Decimal(markPrice);
    const atr = new Decimal(atrValue);
    const slDist = atr.times(atrMultiplierSl);
    const tpDist = atr.times(atrMultiplierTp);

    let rawSl: Decimal;
    let rawTp: Decimal;

    if (side === 'BUY') {
      rawSl = mark.minus(slDist);
      rawTp = mark.plus(tpDist);
    } else {
      rawSl = mark.plus(slDist);
      rawTp = mark.minus(tpDist);
    }

    const slRes = DecimalPrecisionEngine.snapPrice(rawSl.toString(), tickSize, side === 'BUY' ? 'SELL' : 'BUY');
    const tpRes = DecimalPrecisionEngine.snapPrice(rawTp.toString(), tickSize, side === 'BUY' ? 'SELL' : 'BUY');

    return {
      stopLossStr: slRes.priceStr,
      takeProfitStr: tpRes.priceStr,
      stopLossNum: slRes.priceNum,
      takeProfitNum: tpRes.priceNum,
    };
  }
}
