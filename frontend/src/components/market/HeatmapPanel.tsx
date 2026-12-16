import React, { useState } from 'react';

import { useI18n } from '../../i18n';
import { useElementWidth, type Resource } from '../../hooks/useMarketData';
import { CHANGE_LEGEND, changeFill, compact, squarify, type HeatTile } from '../../utils/marketOverview';
import { Panel } from '../ui/Panel';
import { BlockStatus } from './BlockStatus';

const pct = (v: number | null) => (v === null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`);
const price = (v: number | null) => (v === null ? '--' : v >= 100 ? v.toLocaleString('en-US', { maximumFractionDigits: 2 }) : String(Number(v.toPrecision(5))));

/** Treemap of the most-traded USDT perpetuals: area = 24h quote volume, colour = 24h change. */
export const HeatmapPanel: React.FC<{ res: Resource<HeatTile[]>; onSelectSymbol?: (symbol: string) => void }> = ({ res, onSelectSymbol }) => {
  const { t } = useI18n();
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const tiles = res.data ?? [];
  const height = width < 640 ? 420 : 460;
  const rects = squarify(tiles.map(x => x.quoteVolume), width, height);

  return (
    <Panel title={t('market.heatmap.title')} meta={t('market.heatmap.meta', { n: tiles.length || 60 })}>
      <BlockStatus res={res} />
      <div ref={ref} className="relative w-full" style={{ height: tiles.length ? height : undefined }}>
        {!tiles.length && !res.loading && <div className="sf-empty">{t('market.heatmap.empty')}</div>}
        {width > 0 &&
          tiles.map((tile, i) => {
            const r = rects[i];
            if (!r || r.w <= 0 || r.h <= 0) return null;
            const { fill, ink } = changeFill(tile.changePct);
            const label = t('market.heatmap.tile', {
              symbol: tile.symbol,
              change: pct(tile.changePct),
              volume: `$${compact(tile.quoteVolume)}`,
              price: price(tile.lastPrice),
            });
            const big = r.w >= 72 && r.h >= 44;
            const fits = r.w >= 34 && r.h >= 22;
            return (
              <div
                key={tile.symbol}
                role={onSelectSymbol ? 'button' : 'img'}
                aria-label={label}
                title={label}
                tabIndex={0}
                onClick={onSelectSymbol ? () => onSelectSymbol(tile.symbol) : undefined}
                onKeyDown={
                  onSelectSymbol
                    ? e => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectSymbol(tile.symbol);
                        }
                      }
                    : undefined
                }
                onPointerEnter={() => setHover(i)}
                onPointerLeave={() => setHover(null)}
                onFocus={() => setHover(i)}
                onBlur={() => setHover(null)}
                className={`absolute flex flex-col items-center justify-center overflow-hidden text-center outline-none focus-visible:ring-2 focus-visible:ring-focus ${onSelectSymbol ? 'cursor-pointer' : ''}`}
                style={{
                  left: r.x + 1,
                  top: r.y + 1,
                  width: Math.max(0, r.w - 2),
                  height: Math.max(0, r.h - 2),
                  background: fill,
                  color: ink,
                  borderRadius: 4,
                  filter: hover === i ? 'brightness(1.06)' : undefined,
                }}
              >
                {fits && (
                  <span className="font-semibold leading-tight" style={{ fontSize: big ? Math.min(28, Math.max(13, Math.sqrt(r.w * r.h) / 6)) : 12 }}>
                    {tile.base}
                  </span>
                )}
                {big && <span className="tabular-nums leading-tight" style={{ fontSize: 12 }}>{pct(tile.changePct)}</span>}
              </div>
            );
          })}
      </div>
      {tiles.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1 text-[12px] text-ink-3">
          {CHANGE_LEGEND.map(s => (
            <span key={s.label} className="inline-flex items-center gap-1 mr-2">
              <span className="inline-block w-3 h-3 rounded-[3px]" style={{ background: s.fill }} aria-hidden="true" />
              {s.label}
            </span>
          ))}
        </div>
      )}
    </Panel>
  );
};
