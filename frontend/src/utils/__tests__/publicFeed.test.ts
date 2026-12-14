import { expect, it, vi } from 'vitest';
import { readFeed, readServerFeed } from '../publicFeed';

const E = 1797150230000;
const book = { E, lastUpdateId: 10, bids:[['1','4']], asks:[['2','2']] };
const print = { E, e:'aggTrade', a:7, s:'BTCUSDT', m:false, p:'1', q:'2' };
const data = { status:'SYNCED', book, trades:[print], oi:{E,openInterest:'12'}, funding:{E,r:'0'} };
function parse(patch = {}, now=E, status='RUNNING') {
  return readFeed(JSON.stringify({updated_ms:now,status,symbols:{BTCUSDT:{...data,...patch}}}), 'BTCUSDT', now);
}
it('expires each stream separately and preserves reported zero', () => {
  expect(parse().funding).toBe(0);
  const tick = { ...print, e:'trade', t:84 };
  expect(parse({raw_trades:[tick]}).raw[0].id).toBe(84);
  expect(parse({raw_trades:[tick]}).prints[0].id).toBe(7);
  expect(parse({raw_trades:[tick]},E+16000).raw).toHaveLength(0);
  expect(() => parse({raw_trades:[print]})).toThrow();
  expect(parse({},E+6000).depth).toBeUndefined();
  expect(parse({},E+16000)).toMatchObject({prints:[],funding:null,interest:12});
  expect(parse({},E+31000).interest).toBeNull();
  expect(parse({status:'SYNCING'}).depth).toBeUndefined();
  expect(parse().depth?.id).toBe(10);
});
it('rejects crossed books, mixed trades and stopped sources', () => {
  expect(() => parse({book:{...book,asks:book.bids}})).toThrow();
  expect(() => parse({trades:[{...print,s:'ETHUSDT'}]})).toThrow();
  expect(() => parse({},E,'STOPPED')).toThrow();
});

it('matches only consecutive real seconds and drops a stale peer', () => {
  const now = E/1000;
  const values = Array.from({length:17}, (_,i)=>[now-16+i,100+i*i,0.5]);
  const payload = {
    updated_ms:E,status:'RUNNING',symbols:{BTCUSDT:data, ETHUSDT:data},
    window:{BTCUSDT:values,ETHUSDT:values.filter((_v,i)=>i!==5)}
  };
  const match = readFeed(JSON.stringify(payload),'BTCUSDT',E);
  expect(match.n).toBe(14);
  expect(match.r).toBeCloseTo(1);
  payload.symbols.ETHUSDT = {...data,status:'SYNCING'};
  expect(readFeed(JSON.stringify(payload),'BTCUSDT',E).n).toBe(0);
  values[2][2]=1.2;
  expect(() => readFeed(JSON.stringify(payload),'BTCUSDT',E)).toThrow();
});

it('only reads the isolated, same-origin, noncached public resource within the size cap', async () => {
  const source = vi.fn();
  vi.stubGlobal('fetch',source);
  try {
    const signal = new AbortController().signal;
    const json = (body:string)=>new Response(body,{headers:{'content-type':'application/json; charset=utf-8'}});
    source.mockResolvedValueOnce(json('{}')).mockResolvedValueOnce(json('x'.repeat(262145)))
      .mockResolvedValueOnce(new Response('<html>'));
    expect(await readServerFeed(signal)).toBe('{}');
    expect(source).toHaveBeenCalledWith('/ui/react/observation/live.json',{
      method:'GET', cache:'no-store', credentials:'same-origin', mode:'same-origin', redirect:'error', signal
    });
    await expect(readServerFeed(signal)).rejects.toThrow('size');
    await expect(readServerFeed(signal)).rejects.toThrow('unavailable');
  } finally { vi.unstubAllGlobals(); }
});
