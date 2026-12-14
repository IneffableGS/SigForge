import copy from '../i18n/messages/publicFeed';
import { useState, useEffect } from 'react';
import { useI18n } from '../i18n';
import { contracts, readFeed, readServerFeed, type Contract } from '../utils/publicFeed';
import { bookMetrics } from '../utils/marketTape';
import { Panel } from './ui/Panel';

type Source = { getFile(): Promise<File> };
const picker = typeof window === 'undefined' ? undefined : (window as Window & { showOpenFilePicker?: () => Promise<Source[]> }).showOpenFilePicker;
const button = 'sf-btn sf-btn-secondary sf-btn-sm';
const time = (t:number) => new Date(t).toISOString().slice(11,23);

export default function PublicFeed() {
  const d = useI18n().locale === 'en' ? copy.en : copy.zh;
  const [source, setSource] = useState<Source|'server'>();
  const [raw, setRaw] = useState(false);
  const [symbol, setSymbol] = useState<Contract>('BTCUSDT');
  const [frame, setFrame] = useState<ReturnType<typeof readFeed>>();
  useEffect(() => {
    if (!source) return;
    let active = true, timer = 0, expire = 0, deadline = 0, latest = 0;
    let controller: AbortController | undefined;
    async function tick() {
      if (!active) return;
      try {
        if (document.hidden) throw Error();
        let text: string;
        if (source === 'server') {
          controller?.abort();
          window.clearTimeout(deadline);
          controller = new AbortController();
          deadline = window.setTimeout(()=>controller?.abort(),4000);
          try { text = await readServerFeed(controller.signal); }
          finally { window.clearTimeout(deadline); }
        } else {
          const f = await source!.getFile();
          if (f.name !== 'live.json' || f.size > 262144) throw Error();
          text = await f.text();
        }
        const parsed = readFeed(text,symbol,Date.now());
        if (!active) return;
        if (parsed.stamp < latest || document.hidden) throw Error();
        latest = parsed.stamp;
        setFrame(parsed);
        window.clearTimeout(expire);
        expire = window.setTimeout(() => setFrame(undefined),Math.max(0,latest+5000-Date.now()));
      } catch {
        if (active) setFrame(undefined);
      }
      if (active) timer = window.setTimeout(tick,document.hidden ? 2000 : 500);
    }
    void tick();
    const pause = () => {
      if (document.hidden) { controller?.abort(); window.clearTimeout(deadline); setFrame(undefined); }
    };
    document.addEventListener('visibilitychange',pause);
    return () => {
      active = false;
      controller?.abort();
      document.removeEventListener('visibilitychange',pause);
      window.clearTimeout(deadline);
      window.clearTimeout(timer);
      window.clearTimeout(expire);
    };
  },[source,symbol]);
  const prints = (raw ? frame?.raw : frame?.prints) ?? [];
  const depth = frame?.depth;
  const metrics = depth && bookMetrics(depth);
  const peak = depth ? Math.max(...[...depth.bids,...depth.asks].map(l => +l.qty)) : 1;
  return <Panel title={d.title} meta="Binance USDⓈ-M" actions={<>
    {contracts.map(s => <button className={button} key={s} aria-pressed={symbol===s} onClick={() => {
      if (s!==symbol) {setFrame(undefined); setSymbol(s);}
    }}>{s}</button>)}
    {!source && <button type="button" className={button} onClick={()=>setSource('server')}>{d.server}</button>}
    <button type="button" className={button} disabled={!picker && !source} onClick={async () => {
      if (source) { setFrame(undefined); setSource(undefined); return; }
      try { setSource((await picker!.call(window))[0]); } catch { setSource(undefined); }
    }}>{source ? (d.disconnect) : (d.connect)}</button>
  </>}>
    <p className="text-sm text-ink-3">{!picker && !source ? (d.unsupported)
      : !source ? (d.prompt)
      : !frame ? (d.invalid)
      : symbol+' · '+time(frame.stamp)+' UTC · '+(source==='server'?d.remote:d.local)}</p>
    {frame && <div className="font-code text-xs tabular-nums">
      <div className="flex flex-wrap gap-4 border-y border-line py-3 my-3">
        <span>Funding {frame.funding===null?'—':(100*frame.funding).toFixed(5)+'%'}</span>
        <span>OI {frame.interest??'—'}</span>
        <span>{d.spread} {metrics?.spreadBps.toFixed(3)??'—'} bp</span>
        <span>{d.imbalance} {metrics?(metrics.imbalance*100).toFixed(2)+'%':'—'}</span>
        <span>{d.gaps} {frame.missing??'—'}</span>
      </div>
      <div className="grid gap-4 border-b border-line pb-3 mb-3 lg:grid-cols-[2fr_1fr]">
        <div className="min-w-0">
          <div className="flex flex-wrap justify-between gap-1 text-ink-3">
            <span>{d.strips}</span><span>ρ {frame.r?.toFixed(3)??'—'} · n={frame.n}</span>
          </div>
          {frame.series.map(s=><div key={s.symbol} className="flex items-center gap-2 py-1">
            <span className="w-16">{s.symbol}</span>
            <div className="flex-1 grid gap-px h-6" style={{gridTemplateColumns:'repeat(61,minmax(0,1fr))'}}>
              {s.samples.map(v=>{
                const column = 61+v.time-Math.floor(frame.stamp/1000);
                return column<1 || column>61 ? null :
                  <span key={v.time} className={v.imbalance>=0?'bg-up':'bg-down'}
                    style={{gridColumn:column,gridRow:1,opacity:0.08+0.92*Math.abs(v.imbalance)}}
                    title={time(v.time*1000)+' UTC · '+v.mid+' · '+(v.imbalance*100).toFixed(2)+'%'}/>;
              })}
            </div>
            <span className="text-right">{s.samples.at(-1)?.mid.toFixed(2)??'—'}</span>
          </div>)}
          <p className="text-ink-3">{d.stripNote}</p>
        </div>
        <dl className="grid grid-cols-2 gap-2">
          {[[d.age,frame.age===null?'—':frame.age+' ms'],[d.updates, frame.applied],
            [d.snapshots,frame.snapshot],[d.aggregatedGaps,frame.gaps],[d.prints,frame.rawCount],[d.slot,frame.segment],
            [d.coverage,frame.coverageRatio===null?'—':(frame.coverageRatio*100).toFixed(2)+'%'],
            [d.headClipped,frame.headClipped],[d.resyncs,frame.resyncCount],
            [d.depthP95,frame.depthP95Ms===null?'—':frame.depthP95Ms.toFixed(0)+' ms']]
            .map(([label,value])=><div key={label} className="border-l border-line pl-2">
              <dt className="text-ink-3">{label}</dt><dd>{value??'—'}</dd>
            </div>)}
        </dl>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {depth ? [depth.bids,depth.asks].map((levels,i) => <div key={i}>
          <h4>{i?'ASK':'BID'} · {time(depth.E)} UTC</h4>
          {levels.map(l => <div className="relative flex justify-between border-b border-line py-1" key={l.price}>
            <span className={'absolute inset-y-0 right-0 opacity-10 transition-[width] motion-reduce:transition-none '+(i?'bg-down':'bg-up')} style={{width:(+l.qty/peak*100)+'%'}}/>
            <span className={i?'text-down':'text-up'}>{l.price}</span><span>{l.qty}</span>
          </div>)}
        </div>) : <p>{d.unavailable}</p>}
        <div>
          <div className="flex flex-wrap gap-1">
            <button className={button} aria-pressed={!raw} onClick={() => setRaw(false)}>{d.tape}</button>
            <button className={button} aria-pressed={raw} onClick={() => setRaw(true)}>{d.raw}</button>
          </div>
          <h4>{raw ? d.tradeTime : d.eventTime} UTC</h4>
          {prints.length===0?'—':prints.map(p => <div key={p.kind+p.id} title={'#'+p.id} className="flex justify-between border-b border-line py-1">
            <span>{time(p.E)}</span><span className={p.sell?'text-down':'text-up'}>{p.sell?'S':'B'} {p.price}</span><span>{p.qty}</span>
          </div>)}
        </div>
      </div>
    </div>}
  </Panel>;
}
