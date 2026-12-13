import { expect, it } from 'vitest';
import { readFeed } from '../publicFeed';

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
