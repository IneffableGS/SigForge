import { useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n';
import copy from '../i18n/messages/marketTape';
import { bookMetrics, frameAt, MAX_BYTES, parseTape, type TapeRow } from '../utils/marketTape';
import { Panel } from './ui/Panel';

const stamp = (ms: number) => new Date(ms).toISOString().replace('T',' ').slice(0,-1);
const button = 'sf-btn sf-btn-secondary sf-btn-sm';

export default function MarketTapeReplay() {
  const { locale } = useI18n();
  const t = locale === 'en' ? copy.en : copy.zh;
  const [rows, setRows] = useState<TapeRow[]>([]);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<'error' | 'broken' | null>(null);
  const [playing, setPlaying] = useState(false);
  const generation = useRef(0);
  const picker = useRef<HTMLInputElement>(null);

  async function select(file?: File) {
    const current = ++generation.current;
    setPlaying(false);
    setError(null);
    setRows([]);
    setIndex(0);
    if (!file) return;
    try {
      if (file.size > MAX_BYTES) throw Error('FILE_SIZE');
      const text = await file.text();
      if (current === generation.current) setRows(parseTape(text));
    } catch (cause) {
      if (current === generation.current) {
        setError(cause instanceof Error && cause.message === 'BROKEN_DEPTH_CHAIN' ? 'broken' : 'error');
      }
    }
  }
  const anchor = useRef(0);
  useEffect(() => {
    if (!playing) return;
    let cursor = anchor.current;
    const start = performance.now();
    const tick = window.setInterval(() => {
      const through = rows[anchor.current].E + (performance.now() - start);
      while (cursor + 1 < rows.length && rows[cursor+1].E <= through) ++cursor;
      setIndex(cursor);
      if (cursor === rows.length - 1) setPlaying(false);
    }, 100);
    const stop = () => { if (document.hidden) setPlaying(false); };
    document.addEventListener('visibilitychange', stop);
    return () => {
      window.clearInterval(tick);
      document.removeEventListener('visibilitychange', stop);
    };
  }, [playing, rows]);

  const row = rows[index];
  const { book, prints } = frameAt(rows, row ? index : -1);
  const metrics = book && bookMetrics(book);
  const max = book ? Math.max(...[...book.asks,...book.bids].map(l => Number(l.qty))) : 0;
  const ladder = (ask: boolean) => book && (ask ? [...book.asks].reverse() : book.bids).map(l => (
    <div key={book.id + ':' + l.price} className="relative flex justify-between gap-3 border-b border-line py-1">
      <span aria-hidden className={ask ? 'absolute inset-y-0 right-0 bg-down-soft' : 'absolute inset-y-0 right-0 bg-up-soft'}
        style={{width:(Number(l.qty) / max * 100) + '%'}} />
      <span className={ask ? 'relative text-down' : 'relative text-up'}>{ask ? t.ask : t.bid} {l.price}</span>
      <span className="relative">{l.qty}</span>
    </div>
  ));

  return <Panel title={t.title} meta={t.note} actions={<>
    <input hidden type="file" accept=".jsonl,.ndjson" ref={picker} onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = '';
      if (file) void select(file);
    }} />
    <button type="button" className={button} onClick={()=>picker.current?.click()}>{t.open}</button>
    {row && <button type="button" className={button} onClick={()=>void select()}>{t.clear}</button>}
  </>}>
    {error && <p role="alert" className="text-down">{t[error]}</p>}
    {!row ? <p className="text-sm text-ink-3">{t.hint}</p> : <>
      <div className="flex flex-wrap items-center gap-3 border-y border-line py-3">
        <strong className="text-warn">{t.offline}</strong>
        <span className="break-all font-code text-xs">{row.symbol} · {stamp(row.E)} UTC</span>
        <button type="button" className={button} disabled={rows.length < 2} onClick={()=>{
          if (!playing) {
            anchor.current = index === rows.length-1 ? 0 : index;
            setIndex(anchor.current);
          }
          setPlaying(!playing);
        }}>{playing ? t.pause : t.play}</button>
        <button type="button" className={button} disabled={index === rows.length-1}
          onClick={()=>{setPlaying(false); setIndex(index+1);}}>{t.next}</button>
        <input aria-label={t.position} type="range" min="0" max={rows.length-1} value={index}
          className="min-w-24 flex-1 accent-tide" onChange={event=>{setPlaying(false); setIndex(+event.target.value);}} />
        <span className="font-code text-xs">{index+1} / {rows.length}</span>
      </div>
      <div className="grid gap-6 py-4 tabular-nums lg:grid-cols-2">
        <div className="min-w-0 overflow-x-auto">
          <h4>{t.book} · {t.price} / {t.size}</h4>
          {metrics && <div className="flex flex-wrap items-center gap-x-4 py-2 text-sm">
            <span>{t.relative} <b>{metrics.spreadBps.toFixed(3)} bp</b></span>
            <span>{t.imbalance} <b>{(metrics.imbalance * 100).toFixed(2)}%</b></span>
            <span className="relative h-1 min-w-24 flex-1 bg-line" aria-hidden>
              <span className={'absolute inset-y-0 motion-safe:transition-[width] motion-safe:duration-100 ' +
                (metrics.imbalance >= 0 ? 'left-1/2 bg-up' : 'right-1/2 bg-down')}
                style={{width: Math.abs(metrics.imbalance) * 50 + '%'}} />
            </span>
          </div>}
          {!book ? t.empty : <div className="w-max min-w-full text-sm">
            <p className="font-code text-xs text-ink-3">{book.kind} #{book.id} · {stamp(book.E)} UTC</p>
            {ladder(true)}
            <p className="py-2 text-center">{t.spread} {Number((Number(book.asks[0].price)-Number(book.bids[0].price)).toPrecision(8))}</p>
            {ladder(false)}
          </div>}
        </div>
        <div className="min-w-0 overflow-x-auto">
          <h4>{t.tape} · {prints[0]?.kind} {t.price} / {t.size}</h4>
          {!prints.length ? t.empty : prints.map(p => <div key={p.id} className="w-max min-w-full border-b border-line py-1">
            <div className="font-code text-xs text-ink-3">{stamp(p.E)} UTC · #{p.id}</div>
            <div className="flex justify-between gap-3 text-sm">
              <span className={p.sell ? 'text-down':'text-up'}>{p.sell ? t.sell:t.buy} {p.price}</span>
              <span>{p.qty}</span>
            </div>
          </div>)}
        </div>
      </div>
      <p className="text-sm text-ink-3">{t.limit}</p>
    </>}
  </Panel>;
}
