import { describe, expect, it } from 'vitest';
import { councilRegime, forecastFromAnalysis, seatEvidence, stanceFromScore } from '../councilAnalysis';

// Shape of a real GET /api/decision/pipeline/analyze `analysis` (BTCUSDT 1h, trimmed).
const ANALYSIS = {
  symbol: 'BTCUSDT',
  timeframe: '1h',
  regime: 'LOW_VOLATILITY_RANGE',
  nativeRegime: 'ranging',
  forecast: { trend: 'up', forecastReturn: 0.004952, directionProb: null, confidence: 0.5942, horizon: 12 },
};

describe('councilRegime', () => {
  it('keeps the council regime as the backend named it', () => {
    expect(councilRegime('ranging')).toBe('ranging');
    expect(councilRegime('High_Volatility')).toBe('high_volatility');
  });

  it('reads anything else as unknown, never as a guessed regime', () => {
    expect(councilRegime('UNKNOWN')).toBe('unknown');
    expect(councilRegime('LOW_VOLATILITY_RANGE')).toBe('unknown');
    expect(councilRegime(undefined)).toBe('unknown');
  });
});

describe('forecastFromAnalysis', () => {
  it('passes the backend forecast through, return in bps, P(up) stays null when absent', () => {
    expect(forecastFromAnalysis(ANALYSIS)).toEqual({
      trend: 'up',
      returnBps: 49.5,
      directionProb: null,
      confidence: 0.5942,
      horizonBars: 12,
      timeframe: '1h',
    });
  });

  it('is null without a forecast block', () => {
    expect(forecastFromAnalysis({ ...ANALYSIS, forecast: null })).toBeNull();
    expect(forecastFromAnalysis(null)).toBeNull();
  });

  it('keeps missing numbers as null instead of 0', () => {
    const fc = forecastFromAnalysis({ timeframe: '4h', forecast: { trend: 'flat' } });
    expect(fc).toEqual({ trend: 'flat', returnBps: null, directionProb: null, confidence: null, horizonBars: null, timeframe: '4h' });
  });
});

describe('stanceFromScore', () => {
  it('bands the seat score', () => {
    expect(stanceFromScore(-0.95)).toBe('STRONG_SHORT');
    expect(stanceFromScore(-0.2)).toBe('LEAN_SHORT');
    expect(stanceFromScore(0)).toBe('NEUTRAL');
    expect(stanceFromScore(0.15)).toBe('LEAN_LONG');
    expect(stanceFromScore(0.8)).toBe('STRONG_LONG');
    expect(stanceFromScore(null)).toBe('NEUTRAL');
  });
});

describe('seatEvidence', () => {
  it('keeps the evidence lines verbatim and drops non-strings', () => {
    expect(seatEvidence(['MA20 below MA50', '', 3, null, 'Forecast trend up'])).toEqual(['MA20 below MA50', 'Forecast trend up']);
    expect(seatEvidence(undefined)).toEqual([]);
  });
});
