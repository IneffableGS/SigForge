import React, { useEffect, useRef, useState, useMemo } from 'react';
import { MarketSymbol, TimeFrame } from '../types';
import { ExternalLink, RefreshCw, Layers, ShieldCheck, PenTool, Sparkles, BarChart2 } from 'lucide-react';
import { useI18n } from '../i18n';
import { CHART } from '../theme/chartPalette';

interface TradingViewChartWidgetProps {
  symbol: MarketSymbol;
  timeframe: TimeFrame;
  height?: number;
}

// Convert SigForge symbol (e.g. 'BTC/USDT', 'DOGE/USDT') to the TradingView Binance
// USDⓈ-M perpetual ticker: 'BTC/USDT' -> 'BTCUSDT.P' (the quote is appended once, from
// the base asset; a bare 'BTCUSDT' is handled too).
export function mapSymbolToTradingViewTicker(sym: MarketSymbol): string {
  const raw = String(sym).toUpperCase();
  const base = raw.includes('/') ? raw.split('/')[0] : raw.replace(/USDT$/, '');
  return `${base}USDT.P`;
}

function mapSymbolToTradingView(sym: MarketSymbol): string {
  return `BINANCE:${mapSymbolToTradingViewTicker(sym)}`;
}

// Convert SigForge timeframe to TradingView interval string
function mapTimeframeToTradingView(tf: TimeFrame): string {
  switch (tf) {
    case '1s':
    case '1m':
      return '1';
    case '5m':
      return '5';
    case '15m':
      return '15';
    case '1h':
      return '60';
    case '4h':
      return '240';
    case '1d':
      return 'D';
    case '1w':
      return 'W';
    case '1M':
    case '6M':
    case '12M':
      return 'M';
    default:
      return '60';
  }
}

export const TradingViewChartWidget: React.FC<TradingViewChartWidgetProps> = ({
  symbol,
  timeframe,
  height = 580,
}) => {
  const { t, locale } = useI18n();
  // The third-party chart follows the UI language.
  const tvLocale = locale === 'en' ? 'en' : 'zh_CN';
  const containerId = useMemo(() => `tradingview_widget_${Math.random().toString(36).substring(2, 9)}`, []);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [useIframeFallback, setUseIframeFallback] = useState<boolean>(false);
  const widgetContainerRef = useRef<HTMLDivElement>(null);

  const tvSymbol = useMemo(() => mapSymbolToTradingView(symbol), [symbol]);
  const tvInterval = useMemo(() => mapTimeframeToTradingView(timeframe), [timeframe]);

  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);
    setLoadError(null);

    // Timeout to switch to iframe fallback if tv.js script doesn't execute within 2500ms
    const fallbackTimer = setTimeout(() => {
      if (isMounted && isLoading) {
        setUseIframeFallback(true);
        setIsLoading(false);
      }
    }, 2500);

    const initWidget = () => {
      if (!isMounted) return;
      if (typeof (window as any).TradingView !== 'undefined' && (window as any).TradingView.widget) {
        try {
          if (widgetContainerRef.current) {
            widgetContainerRef.current.innerHTML = '';
          }
          new (window as any).TradingView.widget({
            autosize: true,
            symbol: tvSymbol,
            interval: tvInterval,
            timezone: 'Etc/UTC',
            theme: 'light',
            style: '1',
            locale: tvLocale,
            enable_publishing: false,
            allow_symbol_change: false,
            container_id: containerId,
            hide_side_toolbar: false,
            studies: [
              'MASimple@tv-basicstudies',
              'RSI@tv-basicstudies',
              'MACD@tv-basicstudies',
            ],
            disabled_features: [
              'header_symbol_search',
              'header_compare',
            ],
            enabled_features: [
              'study_templates',
              'use_localstorage_for_settings',
            ],
            overrides: {
              'paneProperties.background': CHART.background,
              'paneProperties.vertGridProperties.color': CHART.grid,
              'paneProperties.horzGridProperties.color': CHART.grid,
              'scalesProperties.textColor': CHART.text,
              'mainSeriesProperties.candleStyle.upColor': CHART.up,
              'mainSeriesProperties.candleStyle.downColor': CHART.down,
              'mainSeriesProperties.candleStyle.borderUpColor': CHART.up,
              'mainSeriesProperties.candleStyle.borderDownColor': CHART.down,
              'mainSeriesProperties.candleStyle.wickUpColor': CHART.up,
              'mainSeriesProperties.candleStyle.wickDownColor': CHART.down,
            },
          });
          clearTimeout(fallbackTimer);
          setIsLoading(false);
        } catch (err: any) {
          if (isMounted) {
            setUseIframeFallback(true);
            setIsLoading(false);
          }
        }
      } else {
        // Load tv.js script dynamically
        const existingScript = document.getElementById('tradingview-widget-script');
        if (!existingScript) {
          const script = document.createElement('script');
          script.id = 'tradingview-widget-script';
          script.src = 'https://s3.tradingview.com/tv.js';
          script.type = 'text/javascript';
          script.async = true;
          script.onload = () => {
            if (isMounted) initWidget();
          };
          script.onerror = () => {
            if (isMounted) {
              setUseIframeFallback(true);
              setIsLoading(false);
            }
          };
          document.head.appendChild(script);
        } else {
          existingScript.addEventListener('load', () => {
            if (isMounted) initWidget();
          });
        }
      }
    };

    initWidget();

    return () => {
      isMounted = false;
      clearTimeout(fallbackTimer);
    };
  }, [tvSymbol, tvInterval, containerId, tvLocale]);

  // Construct iframe embed URL for direct zero-failure fallback
  const iframeSrc = useMemo(() => {
    const tvTicker = mapSymbolToTradingViewTicker(symbol);
    return `https://s.tradingview.com/widgetembed/?frameElementId=tradingview_embed&symbol=BINANCE%3A${encodeURIComponent(tvTicker)}&interval=${tvInterval}&hidesidetoolbar=0&symboledit=0&saveimage=1&toolbarbg=f2f5f9&studies=%5B%5D&theme=light&style=1&timezone=Etc%2FUTC&studies_overrides=%7B%7D&overrides=%7B%7D&enabled_features=%5B%5D&disabled_features=%5B%5D&locale=${tvLocale}&utm_source=localhost`;
  }, [symbol, tvInterval, tvLocale]);

  return (
    <div className="relative w-full rounded-xl overflow-hidden bg-surface border border-slate-800">
      {/* Top Engine Features Capability Bar */}
      <div className="px-4 py-2 bg-slate-900/80 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
        <div className="flex items-center space-x-2">
          {/* Bound to the widget's own load state (DESIGN.md: The Bound-Indicator Rule): no breathing, no green. */}
          <span
            className={`px-2 py-0.5 rounded-md border text-[11px] font-bold flex items-center gap-1 ${
              isLoading
                ? 'bg-slate-900 text-slate-400 border-slate-800'
                : useIframeFallback
                ? 'bg-amber-950 text-amber-400 border-amber-800'
                : 'bg-surface text-slate-300 border-slate-800'
            }`}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${useIframeFallback && !isLoading ? 'bg-amber-500' : 'bg-slate-600'}`} />
            {isLoading
              ? t('tradingView.engineLoading')
              : useIframeFallback
              ? t('tradingView.engineFallback')
              : t('tradingView.engineActive')}
          </span>
          <span className="text-slate-400">
            {t('tradingView.symbol')}<strong className="text-slate-200">{tvSymbol}</strong>
          </span>
          <span className="text-slate-600">|</span>
          <span className="text-slate-400">
            {t('tradingView.interval')}<strong className="text-cyan-400">{timeframe}</strong>
          </span>
        </div>

        <div className="flex items-center space-x-3 text-[11px] text-slate-400">
          <span className="flex items-center gap-1 text-slate-300">
            <PenTool className="w-3 h-3 text-cyan-400" /> {t('tradingView.drawingTools')}
          </span>
          <span className="flex items-center gap-1 text-slate-300">
            <BarChart2 className="w-3 h-3 text-indigo-400" /> {t('tradingView.indicators')}
          </span>
          <span className="flex items-center gap-1 text-slate-300">
            <Sparkles className="w-3 h-3 text-amber-400" /> Pine Script
          </span>
          <a
            href={`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(tvSymbol)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-cyan-400 hover:text-cyan-300 flex items-center gap-1 hover:underline ml-2"
            title={t('tradingView.openTitle')}
          >
            <span>{t('tradingView.openWeb')}</span>
            <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      </div>

      {/* Loading state indicator */}
      {isLoading && (
        <div className="absolute inset-0 bg-surface/80 z-20 flex flex-col items-center justify-center space-y-2">
          <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin" />
          <div className="text-xs font-mono text-slate-300">
            {t('tradingView.initializing', { symbol: tvSymbol })}
          </div>
        </div>
      )}

      {/* Main Chart Viewport */}
      <div style={{ height: `${height}px` }} className="w-full relative">
        {useIframeFallback ? (
          <iframe
            title={t('tradingView.iframeTitle')}
            src={iframeSrc}
            className="w-full h-full border-0"
            allow="clipboard-write"
          />
        ) : (
          <div
            id={containerId}
            ref={widgetContainerRef}
            className="w-full h-full"
          />
        )}
      </div>

      {/* Bottom Hint */}
      <div className="px-4 py-1.5 bg-slate-950 border-t border-slate-800/80 flex items-center justify-between text-[11px] font-mono text-slate-400">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-3 h-3 text-emerald-400" />
          <span>{t('tradingView.source')}</span>
        </div>
        <div className="text-slate-500 text-[11px]">
          {t('tradingView.hint')}
        </div>
      </div>
    </div>
  );
};
