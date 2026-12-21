import assert from 'node:assert/strict';
import { once } from 'node:events';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import type { LoadedSymbolData } from '../strategyBacktestEngine';

test('preserves a snapshot and verifies its content before replay', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'sf-builder-snapshot-'));
  const { createStrategyBuilderStore } = await import('../strategyBuilderStore');
  const { computeDatasetsFingerprint } = await import('../strategyBacktestEngine');
  const snapshot: LoadedSymbolData[] = [{ symbol: 'BTCUSDT', bars: [], funding: [], htfBars: {} }];
  const store = createStrategyBuilderStore(dir);
  const hash = computeDatasetsFingerprint(snapshot);
  assert.equal(store.saveDataSnapshot(hash, snapshot), true);
  assert.deepEqual(store.loadDataSnapshot(hash), snapshot);
  const file = path.join(dir, 'snapshots', hash + '.json');
  const damaged = JSON.stringify({ datasets: [{ ...snapshot[0], symbol: 'ETHUSDT' }] });
  fs.writeFileSync(file, damaged);
  assert.equal(store.loadDataSnapshot(hash), null);
  assert.equal(store.saveDataSnapshot(hash, snapshot), false);
  assert.equal(fs.readFileSync(file, 'utf8'), damaged);
});

test('gates the builder, restores real draft operations, and refuses missing evidence', async () => {
  process.env.SIGFORGE_STRATEGY_BUILDER_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'sf-builder-route-'));
  const { createApp } = await import('../../server');
  const server = createApp('builder-test-key').listen(0, '127.0.0.1');
  await once(server, 'listening');
  const address = server.address();
  assert.ok(address && typeof address !== 'string');
  const root = 'http://127.0.0.1:' + address.port;
  const origin = root + '/api/strategy-builder';
  const key = { 'X-API-Key': 'builder-test-key' };
  const post = (name: string, body: unknown) => fetch(origin + '/' + name, {
    method: 'POST', headers: { ...key, 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  try {
    for (const name of ['catalog', 'sessions', 'sessions/no-such-session']) {
      const denied = await fetch(origin + '/' + name);
      assert.equal(denied.status, 401);
      await denied.text();
    }
    const catalog = await fetch(origin + '/catalog', { headers: key });
    assert.equal(catalog.status, 200);
    const contract = await catalog.json() as { executionAuthority: string; llmConfigured: boolean; indicators: unknown[] };
    assert.equal(contract.executionAuthority, 'OFFLINE_RESEARCH_ONLY');
    assert.equal(contract.llmConfigured, false);
    assert.ok(contract.indicators.length > 0);
    const parsed = await post('parse', { prompt: 'BTCUSDT 1h EMA 10 crosses above EMA 30, stop loss 3%, take profit 6%' });
    const draft = await parsed.json() as { session: { sessionId: string; activeVersion: number }; parseResult: { spec: Record<string, unknown> } };
    assert.equal(parsed.status, 200);
    const sessionId = draft.session.sessionId;
    assert.equal(draft.session.activeVersion, 1);
    const invalid = await post('validate', { spec: {} });
    assert.equal(invalid.status, 400);
    await invalid.text();
    const version = await post('validate', { sessionId, spec: draft.parseResult.spec, saveVersion: true });
    assert.equal(version.status, 200);
    assert.equal((await version.json() as { session: { activeVersion: number } }).session.activeVersion, 2);
    const modified = await post('modify', { sessionId, instruction: 'Set stop loss to 4%' });
    assert.equal(modified.status, 200);
    await modified.text();
    const detail = await fetch(origin + '/sessions/' + sessionId, { headers: key });
    assert.equal(detail.status, 200);
    await detail.text();

    const tampered = await post('backtest', { sessionId, versionNumber: 1, spec: {
      ...draft.parseResult.spec, symbols: ['ETHUSDT'],
    } });
    assert.equal(tampered.status, 409);
    await tampered.text();
    for (const endpoint of ['diagnose', 'reproduce']) {
      const missing = await post(endpoint, { sessionId, runId: 'unknown-run' });
      assert.equal(missing.status, 404);
      assert.equal((await missing.json() as { error: string }).error, 'RUN_NOT_FOUND');
    }
    assert.equal((await fetch(root + '/api/research/experiments', { headers: key })).status, 404);
  } finally {
    server.close();
    await once(server, 'close');
  }
});
