/**
 * Layer 0: Multi-Year Historical Archive Store (`sigforge.historical_archive_store.v1`).
 *
 * Reads the content-addressed Binance Data Vision USD-M archive under
 * `data_runs/research_archive/binance_usdm_v1/`, enforces the prospective Holdout lock
 * (`< 2026-12-01T00:00:00Z`), constructs dynamic unbalanced PIT panels (including
 * real delisted contracts and curated PIT sector assignments), and caches panels in memory.
 */

import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { PROSPECTIVE_HOLDOUT_LOCK_UTC } from '../researchContracts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export const DEFAULT_ARCHIVE_DIR = path.resolve(
  ROOT_DIR,
  'data_runs/research_archive/binance_usdm_v1',
);
export const DEFAULT_SECTOR_TAXONOMY_PATH = path.resolve(
  ROOT_DIR,
  'config/research/crypto_sector_taxonomy.v1.json',
);

export type ArchiveInterval = '1d' | '4h' | '1h';

export interface ArchiveBar {
  openTime: number;
  closeTime: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  quoteVolume: number;
  tradeCount?: number;
  trades?: number;
  takerBuyBaseVolume?: number;
  takerBuyBase?: number;
  takerBuyQuoteVolume?: number;
  takerBuyQuote?: number;
}

export interface ArchiveFundingPoint {
  fundingTime: number;
  fundingIntervalHours: number;
  fundingRate: number;
}

export interface PitContractRecord {
  symbol: string;
  exchangeStatus: string;
  isDelisted: boolean;
  onboardDateMs: number;
  onboardDateUtc: string | null;
  firstObserved1dTs: number | null;
  lastObserved1dTs: number | null;
  delistedLastBarUtc: string | null;
  renameLineage: string | null;
  rows1d: number;
  rows4h: number;
  rows1h: number;
  rowsFunding: number;
  rowsMark1d: number;
  rowsIndex1d: number;
}

export interface PitRegistryV1 {
  schemaVersion: string;
  generatedAtUtc: string;
  source: string;
  cutoffUtc: string;
  prospectiveHoldoutExcluded: boolean;
  totalContractsWithData: number;
  activeContractsWithData: number;
  delistedContractsWithData: number;
  pitHonestyStatus: string;
  pitLimitationNote: string;
  contracts: Record<string, PitContractRecord>;
}

export interface ArchiveDatasetSummary {
  dataset: string;
  requestedMonths: [string, string];
  symbolsWithData: number;
  totalRows: number;
  totalBytes: number;
  firstTsUtc: string | null;
  lastTsUtc: string | null;
  missingBars: number;
  missingRate: number;
  anomalyRows: number;
  duplicateRows: number;
  zeroVolumeBars: number;
  non8hRows?: number;
  non8hSharePct?: number;
}

export interface ArchiveManifestV1 {
  schemaVersion: string;
  archiveId: string;
  generatedAtUtc: string;
  syncElapsedSec: number;
  rootSha256: string;
  pitRegistrySha256: string;
  cutoffUtc: string;
  prospectiveHoldoutLockUtc: string;
  readiness: {
    infrastructureReady: boolean;
    dataReady: boolean;
    researchReadyStatus: string;
    researchReadyNote: string;
  };
  universeSummary: {
    totalContracts: number;
    activeContracts: number;
    delistedContracts: number;
    delistedSymbols: string[];
  };
  datasets: {
    klines_1d: ArchiveDatasetSummary;
    klines_4h: ArchiveDatasetSummary;
    klines_1h: ArchiveDatasetSummary | null;
    funding: ArchiveDatasetSummary & { non8hRows: number; non8hSharePct: number };
    mark_1d: ArchiveDatasetSummary;
    index_1d: ArchiveDatasetSummary;
  };
  files: Record<string, Record<string, { symbol: string; path: string; sha256: string; rows: number }>>;
}

export interface SectorAssignment {
  sector: string;
  effectiveFrom: string;
  effectiveTo?: string;
  status?: string;
  renamedFrom?: string;
  renamedTo?: string;
}

export interface SectorTaxonomyConfig {
  schemaVersion: string;
  version: string;
  declaredAt: string;
  provenance: string;
  pitHonestyNotice: string;
  sectors: string[];
  minPeersExcludingSelf: number;
  assignments: Record<string, SectorAssignment>;
}

export interface FundingBarBucket {
  sum: number;
  count: number;
  expectedCount: number;
}

export interface UnbalancedPanel {
  interval: ArchiveInterval;
  stepMs: number;
  barsPerDay: number;
  archiveRootSha256: string;
  pitStatus: string;
  timestamps: number[];
  closeTimes: number[];
  symbols: string[];
  barsBySymbol: Record<string, Array<ArchiveBar | null>>;
  firstValidIdxBySymbol: Record<string, number>;
  lastValidIdxBySymbol: Record<string, number>;
  isDelistedBySymbol: Record<string, boolean>;
  onboardMsBySymbol: Record<string, number>;
  fundingBySymbol: Record<string, Array<FundingBarBucket | null>>;
  markCloseBySymbol: Record<string, Array<number | null>>;
  indexCloseBySymbol: Record<string, Array<number | null>>;
  sectorBySymbol: Record<string, { sector: string; effectiveFromMs: number }>;
}

const INTERVAL_STEP_MS: Record<ArchiveInterval, number> = {
  '1d': 86_400_000,
  '4h': 14_400_000,
  '1h': 3_600_000,
};

const INTERVAL_BARS_PER_DAY: Record<ArchiveInterval, number> = {
  '1d': 1,
  '4h': 6,
  '1h': 24,
};

const MAX_PANEL_CACHE_ENTRIES = 6;

function readGzipJson<T>(filePath: string): T | null {
  if (!fs.existsSync(filePath)) return null;
  try {
    const raw = zlib.gunzipSync(fs.readFileSync(filePath));
    return JSON.parse(raw.toString('utf-8')) as T;
  } catch {
    return null;
  }
}

function assertSafeChildPath(baseDir: string, relPath: string): string {
  const safeBase = path.resolve(baseDir);
  const resolved = path.resolve(safeBase, relPath);
  if (resolved !== safeBase && !resolved.startsWith(safeBase + path.sep)) {
    throw new Error(`UNSAFE_ARCHIVE_PATH: ${relPath}`);
  }
  return resolved;
}

export class HistoricalArchiveStore {
  private readonly archiveDir: string;
  private readonly sectorTaxonomyPath: string;
  private manifestCache: ArchiveManifestV1 | null | undefined = undefined;
  private pitCache: PitRegistryV1 | null | undefined = undefined;
  private sectorCache: SectorTaxonomyConfig | null | undefined = undefined;
  private readonly panelCache = new Map<string, UnbalancedPanel>();

  constructor(
    archiveDir = DEFAULT_ARCHIVE_DIR,
    sectorTaxonomyPath = DEFAULT_SECTOR_TAXONOMY_PATH,
  ) {
    this.archiveDir = path.resolve(archiveDir);
    this.sectorTaxonomyPath = path.resolve(sectorTaxonomyPath);
  }

  public clearCache(): void {
    this.manifestCache = undefined;
    this.pitCache = undefined;
    this.sectorCache = undefined;
    this.panelCache.clear();
  }

  public loadManifest(): ArchiveManifestV1 | null {
    if (this.manifestCache !== undefined) return this.manifestCache;
    const filePath = assertSafeChildPath(this.archiveDir, 'manifest.json');
    if (!fs.existsSync(filePath)) {
      return null;
    }
    try {
      const parsed = JSON.parse(fs.readFileSync(filePath, 'utf-8')) as ArchiveManifestV1;
      this.manifestCache = parsed;
      return parsed;
    } catch {
      return null;
    }
  }

  public loadPitRegistry(): PitRegistryV1 | null {
    if (this.pitCache !== undefined) return this.pitCache;
    const filePath = assertSafeChildPath(this.archiveDir, 'pit_registry.v1.json');
    if (!fs.existsSync(filePath)) {
      return null;
    }
    try {
      const parsed = JSON.parse(fs.readFileSync(filePath, 'utf-8')) as PitRegistryV1;
      this.pitCache = parsed;
      return parsed;
    } catch {
      return null;
    }
  }

  public loadSectorTaxonomy(): SectorTaxonomyConfig | null {
    if (this.sectorCache !== undefined) return this.sectorCache;
    if (!fs.existsSync(this.sectorTaxonomyPath)) {
      this.sectorCache = null;
      return null;
    }
    try {
      const parsed = JSON.parse(fs.readFileSync(this.sectorTaxonomyPath, 'utf-8')) as SectorTaxonomyConfig;
      this.sectorCache = parsed;
      return parsed;
    } catch {
      this.sectorCache = null;
      return null;
    }
  }

  public getCacheStats(): { entries: number; keys: string[] } {
    return {
      entries: this.panelCache.size,
      keys: Array.from(this.panelCache.keys()),
    };
  }

  public loadUnbalancedPanel(
    interval: ArchiveInterval = '1d',
    symbolsFilter?: string[],
  ): UnbalancedPanel {
    const manifest = this.loadManifest();
    const pit = this.loadPitRegistry();
    if (!manifest || !pit) {
      throw new Error('HISTORICAL_ARCHIVE_NOT_BUILT: manifest.json or pit_registry.v1.json missing');
    }

    const normalizedFilter =
      symbolsFilter && symbolsFilter.length > 0
        ? Array.from(new Set(symbolsFilter.map(s => s.trim().toUpperCase()).filter(Boolean)))
        : null;
    const cacheKey = `${interval}::${manifest.rootSha256}::${normalizedFilter ? normalizedFilter.join(',') : 'ALL'}`;
    const cached = this.panelCache.get(cacheKey);
    if (cached) return cached;

    const stepMs = INTERVAL_STEP_MS[interval];
    const barsPerDay = INTERVAL_BARS_PER_DAY[interval];
    const reservedHoldoutMs = Date.parse(PROSPECTIVE_HOLDOUT_LOCK_UTC);
    const cutoffMs = Math.min(
      reservedHoldoutMs,
      Date.parse(manifest.prospectiveHoldoutLockUtc),
      Date.parse(manifest.cutoffUtc),
    );
    if (!Number.isFinite(cutoffMs)) throw new Error('INVALID_ARCHIVE_CUTOFF');
    const datasetKey = `klines_${interval}`;

    const availableContracts = Object.keys(pit.contracts).sort((a, b) => a.localeCompare(b));
    const requestedSymbols = normalizedFilter
      ? normalizedFilter.filter(s => Boolean(pit.contracts[s]))
      : availableContracts;

    // Step 1: Load raw bars per symbol & enforce strict prospective Holdout cutoff (closeTime < cutoffMs)
    const rawBarsMap = new Map<string, ArchiveBar[]>();
    const tsSet = new Set<number>();

    for (const sym of requestedSymbols) {
      const klinePath = assertSafeChildPath(this.archiveDir, `${datasetKey}/${sym}.json.gz`);
      const payload = readGzipJson<{ bars?: ArchiveBar[] }>(klinePath);
      const rawBars = Array.isArray(payload?.bars) ? payload!.bars : [];
      const filtered: ArchiveBar[] = [];
      for (let i = 0; i < rawBars.length; i++) {
        const b = rawBars[i];
        if (!b || !Number.isFinite(b.openTime) || !Number.isFinite(b.close)) continue;
        const closeTime = Number.isFinite(b.closeTime) ? b.closeTime : b.openTime + stepMs - 1;
        if (closeTime >= cutoffMs || b.openTime >= cutoffMs) continue;
        filtered.push({
          ...b,
          closeTime,
          tradeCount: b.tradeCount ?? b.trades ?? 0,
          takerBuyBaseVolume: b.takerBuyBaseVolume ?? b.takerBuyBase ?? 0,
          takerBuyQuoteVolume: b.takerBuyQuoteVolume ?? b.takerBuyQuote ?? 0,
        });
        tsSet.add(b.openTime);
      }
      if (filtered.length > 0) {
        rawBarsMap.set(sym, filtered);
      }
    }

    const symbols = requestedSymbols.filter(s => rawBarsMap.has(s));
    const timestamps = Array.from(tsSet).sort((a, b) => a - b);
    const closeTimes = timestamps.map(ts => ts + stepMs - 1);
    const T = timestamps.length;

    const tsIndex = new Map<number, number>();
    for (let t = 0; t < T; t++) {
      tsIndex.set(timestamps[t], t);
    }

    const barsBySymbol: Record<string, Array<ArchiveBar | null>> = {};
    const firstValidIdxBySymbol: Record<string, number> = {};
    const lastValidIdxBySymbol: Record<string, number> = {};
    const isDelistedBySymbol: Record<string, boolean> = {};
    const onboardMsBySymbol: Record<string, number> = {};
    const fundingBySymbol: Record<string, Array<FundingBarBucket | null>> = {};
    const markCloseBySymbol: Record<string, Array<number | null>> = {};
    const indexCloseBySymbol: Record<string, Array<number | null>> = {};
    const sectorBySymbol: Record<string, { sector: string; effectiveFromMs: number }> = {};

    const taxonomy = this.loadSectorTaxonomy();
    const dayMs = 86_400_000;

    for (const sym of symbols) {
      const pitRec = pit.contracts[sym];
      const barArr = new Array<ArchiveBar | null>(T).fill(null);
      const loadedBars = rawBarsMap.get(sym)!;
      let firstIdx = -1;
      let lastIdx = -1;
      for (let i = 0; i < loadedBars.length; i++) {
        const b = loadedBars[i];
        const idx = tsIndex.get(b.openTime);
        if (idx === undefined) continue;
        barArr[idx] = b;
        if (firstIdx === -1) firstIdx = idx;
        lastIdx = idx;
      }
      barsBySymbol[sym] = barArr;
      firstValidIdxBySymbol[sym] = firstIdx;
      lastValidIdxBySymbol[sym] = lastIdx;
      isDelistedBySymbol[sym] = Boolean(pitRec?.isDelisted);
      onboardMsBySymbol[sym] =
        typeof pitRec?.onboardDateMs === 'number' && Number.isFinite(pitRec.onboardDateMs)
          ? pitRec.onboardDateMs
          : firstIdx >= 0
            ? timestamps[firstIdx]
            : 0;

      // Load settled funding points and bucket strictly by bar openTime floor (causal: all points in [openTime, closeTime])
      const fundArr = new Array<FundingBarBucket | null>(T).fill(null);
      const fundPath = assertSafeChildPath(this.archiveDir, `funding/${sym}.json.gz`);
      const fundPayload = readGzipJson<{ points?: ArchiveFundingPoint[] }>(fundPath);
      const points = Array.isArray(fundPayload?.points) ? fundPayload!.points : [];

      for (let i = 0; i < points.length; i++) {
        const pt = points[i];
        if (!pt || !Number.isFinite(pt.fundingTime) || !Number.isFinite(pt.fundingRate)) continue;
        if (pt.fundingTime >= cutoffMs) continue;
        const bucketOpen = Math.floor(pt.fundingTime / stepMs) * stepMs;
        const idx = tsIndex.get(bucketOpen);
        if (idx === undefined) continue;
        const intervalH =
          typeof pt.fundingIntervalHours === 'number' && pt.fundingIntervalHours > 0
            ? pt.fundingIntervalHours
            : 8;
        const barHours = stepMs / 3_600_000;
        const expectedForBar = Math.max(1, Math.round(barHours / intervalH));
        const cur = fundArr[idx];
        if (!cur) {
          fundArr[idx] = {
            sum: pt.fundingRate,
            count: 1,
            expectedCount: expectedForBar,
          };
        } else {
          cur.sum += pt.fundingRate;
          cur.count += 1;
          if (expectedForBar > cur.expectedCount) {
            cur.expectedCount = expectedForBar;
          }
        }
      }
      fundingBySymbol[sym] = fundArr;

      // Load mark_1d and index_1d closes (aligned to day boundary for both 1d and 4h panels)
      const markArr = new Array<number | null>(T).fill(null);
      const indexArr = new Array<number | null>(T).fill(null);

      const markPath = assertSafeChildPath(this.archiveDir, `mark_1d/${sym}.json.gz`);
      const markPayload = readGzipJson<{ bars?: Array<{ openTime: number; close: number }> }>(markPath);
      const markBars = Array.isArray(markPayload?.bars) ? markPayload!.bars : [];
      if (interval === '1d') {
        for (let i = 0; i < markBars.length; i++) {
          const mb = markBars[i];
          if (!mb || mb.openTime >= cutoffMs || !Number.isFinite(mb.close) || mb.close <= 0) continue;
          const idx = tsIndex.get(mb.openTime);
          if (idx !== undefined) markArr[idx] = mb.close;
        }
      } else {
        // Strictly causal for 4h/1h: only expose daily mark close AFTER that UTC day has closed
        // (i.e. bar.closeTime >= dayCloseTime, so intraday bars use previous completed day's mark/index basis)
        const markByDayClose = new Map<number, number>();
        for (let i = 0; i < markBars.length; i++) {
          const mb = markBars[i];
          if (!mb || mb.openTime >= cutoffMs || !Number.isFinite(mb.close) || mb.close <= 0) continue;
          markByDayClose.set(mb.openTime + dayMs - 1, mb.close);
        }
        let lastKnownMark: number | null = null;
        for (let t = 0; t < T; t++) {
          const completed = markByDayClose.get(closeTimes[t]);
          if (completed !== undefined) lastKnownMark = completed;
          if (barArr[t] !== null) markArr[t] = lastKnownMark;
        }
      }

      const indexPath = assertSafeChildPath(this.archiveDir, `index_1d/${sym}.json.gz`);
      const indexPayload = readGzipJson<{ bars?: Array<{ openTime: number; close: number }> }>(indexPath);
      const indexBars = Array.isArray(indexPayload?.bars) ? indexPayload!.bars : [];
      if (interval === '1d') {
        for (let i = 0; i < indexBars.length; i++) {
          const ib = indexBars[i];
          if (!ib || ib.openTime >= cutoffMs || !Number.isFinite(ib.close) || ib.close <= 0) continue;
          const idx = tsIndex.get(ib.openTime);
          if (idx !== undefined) indexArr[idx] = ib.close;
        }
      } else {
        const indexByDayClose = new Map<number, number>();
        for (let i = 0; i < indexBars.length; i++) {
          const ib = indexBars[i];
          if (!ib || ib.openTime >= cutoffMs || !Number.isFinite(ib.close) || ib.close <= 0) continue;
          indexByDayClose.set(ib.openTime + dayMs - 1, ib.close);
        }
        let lastKnownIndex: number | null = null;
        for (let t = 0; t < T; t++) {
          const completed = indexByDayClose.get(closeTimes[t]);
          if (completed !== undefined) lastKnownIndex = completed;
          if (barArr[t] !== null) indexArr[t] = lastKnownIndex;
        }
      }

      markCloseBySymbol[sym] = markArr;
      indexCloseBySymbol[sym] = indexArr;

      const assign = taxonomy?.assignments?.[sym];
      if (assign && assign.sector) {
        const effMs = Date.parse(assign.effectiveFrom);
        sectorBySymbol[sym] = {
          sector: assign.sector,
          effectiveFromMs: Number.isFinite(effMs) ? effMs : 0,
        };
      } else {
        sectorBySymbol[sym] = {
          sector: 'UNCLASSIFIED',
          effectiveFromMs: 0,
        };
      }
    }

    const panel: UnbalancedPanel = {
      interval,
      stepMs,
      barsPerDay,
      archiveRootSha256: manifest.rootSha256,
      pitStatus: pit.pitHonestyStatus || manifest.readiness.researchReadyStatus,
      timestamps,
      closeTimes,
      symbols,
      barsBySymbol,
      firstValidIdxBySymbol,
      lastValidIdxBySymbol,
      isDelistedBySymbol,
      onboardMsBySymbol,
      fundingBySymbol,
      markCloseBySymbol,
      indexCloseBySymbol,
      sectorBySymbol,
    };

    if (this.panelCache.size >= MAX_PANEL_CACHE_ENTRIES) {
      const oldestKey = this.panelCache.keys().next().value;
      if (oldestKey !== undefined) this.panelCache.delete(oldestKey);
    }
    this.panelCache.set(cacheKey, panel);
    return panel;
  }
}

export const defaultHistoricalArchiveStore = new HistoricalArchiveStore();
