import {expect, it} from 'vitest';
import {parseTape, frameAt, bookMetrics} from '../marketTape';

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

const delta = {e:'depthUpdate', E:E+3, s:'X', pu:3, U:4, u:6, b:[['98.00','0'],['99','3']], a:[['100','1']]};
it('updates absolute quantities, preserves prior frames and reports visible imbalance', () => {
  const rows = parseTape(lines(depth,{...trade,E:E+2},delta,
    {...delta,pu:6,U:7,u:7,b:[['99','0.0']],a:[]}));
  expect(frameAt(rows,3).book?.bids).toEqual([{price:'97',qty:'3'}]);
  expect(frameAt(rows,0).book?.bids[0].price).toBe('98');
  const book = frameAt(rows,2).book!;
  expect(book.bids).toEqual([{price:'99',qty:'3'},{price:'97',qty:'3'}]);
  expect(book.asks).toEqual([{price:'100',qty:'1'}]);
  expect(bookMetrics(book).spreadBps).toBeCloseTo(10000/99.5);
  expect(bookMetrics(book).imbalance).toBeCloseTo(5/7);
});
it('promotes hidden snapshot levels after removal of the best bid', () => {
  const bids = Array.from({length:11},(_,i)=>[String(98-i),'1']);
  const events = parseTape(lines({...depth,bids},{...delta,b:[['98','0']]}));
  expect(frameAt(events,1).book?.bids.at(-1)?.price).toBe('88');
});
it('requires an unbroken snapshot chain and rejects unsafe or ambiguous deltas', () => {
  expect(()=>parseTape(lines(delta))).toThrow();
  expect(()=>parseTape(lines({...quote,u:3},delta))).toThrow();
  for (const patch of [
    {pu:2}, {pu:'3'}, {U:5}, {U:7}, {u:3}, {U:4.5}, {u:Number.MAX_SAFE_INTEGER+1},
    {b:[['100','1']]}, {a:[['100','0']]}, {b:[['98','1'],['98.0','0']]},
    {a:[['100','-1']]}, {a:[['100','NaN']]}, {a:[['100',0]]},
  ]) expect(()=>parseTape(lines(depth,{...delta,...patch}))).toThrow();
  expect(()=>parseTape(lines(depth,delta,delta))).toThrow();
});
