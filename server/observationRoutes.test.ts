import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';

test('observation and drafts use their actual local routes without a research worker', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'sigforge-drafts-'));
  process.env.SIGFORGE_STRATEGY_BUILDER_DIR = dir;
  const { createApp } = await import('../server');
  const server = createApp('test-key').listen(0, '127.0.0.1');
  await once(server, 'listening');
  const address = server.address();
  assert.ok(address && typeof address === 'object');
  const base = 'http://127.0.0.1:' + address.port;
  const get = (path: string, headers?: HeadersInit) => fetch(base + path, { headers });
  const headers = { 'X-API-Key': 'test-key', 'Content-Type': 'application/json' };
  const post = (action: string, payload: unknown) => fetch(base + '/api/strategy-builder/' + action, {
    method: 'POST', headers, body: JSON.stringify(payload),
  });
  try {
    for (const path of ['/api/topology/snapshot', '/api/docs/development-log']) {
      const response = await get(path);
      assert.equal(response.status, 200);
      assert.ok(await response.json());
    }
    assert.equal((await get('/api/market/historical-snapshot?ts=-1')).status, 400);
    assert.equal((await get('/api/strategy-builder/catalog')).status, 401);
    assert.equal((await get('/api/research/node/models/experiments', headers)).status, 200);
    assert.equal((await get('/api/research/experiments', headers)).status, 404);
    const parsed = await post('parse', { prompt: 'BTCUSDT 1h moving average of 20 and 60' });
    assert.equal(parsed.status, 200);
    const { session } = await parsed.json();
    const detail = await get('/api/strategy-builder/sessions/' + session.sessionId, headers);
    assert.equal(detail.status, 200);
    assert.equal((await detail.json()).session.sessionId, session.sessionId);
    const badReproduce = await post('reproduce', { sessionId: session.sessionId, runId: 'missing-run' });
    assert.equal(badReproduce.status, 404);
    assert.equal((await get('/api/research/node/health')).status, 200);
    const abort = new AbortController();
    try {
      const stream = await fetch(base + '/api/stream/topology', { signal: abort.signal });
      assert.equal(stream.status, 200);
      const first = await stream.body!.getReader().read();
      assert.match(new TextDecoder().decode(first.value), /^event: snapshot/);
    } finally {
      abort.abort();
    }
  } finally {
    server.closeAllConnections();
    await new Promise<void>((done, reject) => server.close(err => err ? reject(err) : done()));
    delete process.env.SIGFORGE_STRATEGY_BUILDER_DIR;
    await rm(dir, { recursive: true, force: true });
  }
});
