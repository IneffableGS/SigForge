import {expect, it} from 'vitest';
import {parseTape, frameAt} from '../marketTape';

// Synthetic file inputs only. Never forwarded to a feed or an account.
const E = 1700000000000;
const quote = {e:'bookTicker', E, s:'X', b:'99', B:'1', a:'101', A:'2', u:1};
const trade = {e:'aggTrade', E:E+1, s:'X', p:'99', q:'1', a:2, m:true};
const depth = {e:'snapshot', E:E+2, s:'X', lastUpdateId:3, bids:[['98','2'],['97','3']], asks:[['100','2']]};
const lines = (...rows: unknown[]) => rows.map(r=>JSON.stringify(r)).join('\n');

it('keeps the replay clock, source type, maker direction and book time independent', () => {
  const rows = parseTape(lines({stream:'x',data:quote},trade,depth));
  expect(frameAt(rows, 0).prints).toHaveLength(0);
  expect(frameAt(rows, 1).book?.E).toBe(E);
  expect(frameAt(rows, 1).prints[0]).toMatchObject({kind:'aggTrade',sell:true,id:2});
  expect(frameAt(rows, 2).book?.bids).toHaveLength(2);
  expect(frameAt(rows, 2).book?.E).toBe(E+2);
  expect(frameAt(rows, 0).book?.bids).toHaveLength(1);
});
it('rejects ambiguous streams as a whole', () => {
  for (const bad of [
    {...trade,s:'Y'}, {...trade,E:E-1}, {...trade,q:'Infinity'}, {...trade,p:0},
    {...trade,m:0}, {...trade,a:1.5}, {...depth,bids:[...depth.bids].reverse()},
    {...depth,asks:[['98','2']]}, {...depth,e:'depthUpdate'}, {...quote,u:1},
    {...quote,B:'0'}, {...quote,E:1700000000}, {...trade,e:'trade',t:3,m:null},
  ]) expect(()=>parseTape(lines(quote,bad))).toThrow();
  expect(()=>parseTape(lines(trade,trade))).toThrow();
  expect(()=>parseTape(lines(trade,{...trade,e:'trade',t:7}))).toThrow();
  expect(()=>parseTape('')).toThrow();
  expect(()=>parseTape('x'.repeat(2097153))).toThrow();
  expect(()=>parseTape(lines(...Array(5001).fill(trade)))).toThrow();
});
it('bounds print history and never looks ahead when seeking', () => {
  const rows = parseTape(lines(...Array.from({length:22},(_,t)=>({...trade,e:'trade',t})),depth));
  expect(frameAt(rows,20).book).toBeUndefined();
  expect(frameAt(rows,20).prints.map(x=>x.id)).toEqual([20,19,18,17,16,15,14,13,12,11]);
});
