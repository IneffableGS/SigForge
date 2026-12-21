import assert from 'node:assert/strict';
import { once } from 'node:events';
import fs from 'node:fs';
import test from 'node:test';
import { createApp } from '../../server';

test('The standalone HTTP route table matches its characterization snapshot', () => {
  const app = createApp('');
  const actual = app.router.stack.flatMap(layer => {
    if (!layer.route) return [];
    const path = String(layer.route.path).replace(/:([A-Za-z]+)/g, '{$1}');
    return layer.route.stack.map(handler => String(handler.method).toUpperCase() + ' ' + path);
  });
  const golden = JSON.parse(fs.readFileSync(
    new URL('../../tests/characterization/golden/node_api_routes.json', import.meta.url), 'utf8',
  ));
  assert.deepEqual([...new Set(actual)].sort(), golden);
});

test('Holdout denial is mode-tagged and research writes require the configured key', async () => {
  const app = createApp('acceptance-test-key');
  const server = app.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const address = server.address();
  assert.ok(address && typeof address !== 'string');
  const origin = 'http://127.0.0.1:' + address.port;
  try {
    const holdout = await fetch(origin + '/api/market/multifactor-screener?mode=LOCKED_HOLDOUT');
    assert.equal(holdout.status, 403);
    assert.equal(holdout.headers.get('x-sigforge-research-mode'), 'LOCKED_HOLDOUT');
    assert.equal((await holdout.json() as { error: string }).error, 'HOLDOUT_LOCKED_UNTOUCHED');

    const routes = ['/api/research/factors/evaluate', '/api/research/portfolio/run', '/api/research/jobs', '/api/research/jobs/missing/cancel'];
    for (const route of routes) {
      const response = await fetch(origin + route, { method: 'POST' });
      assert.equal(response.status, 401, route);
      await response.text();
    }
    const acceptedKey = await fetch(origin + '/api/research/jobs/missing/cancel', {
      method: 'POST', headers: { 'X-API-Key': 'acceptance-test-key' },
    });
    assert.equal(acceptedKey.status, 404);
    assert.equal((await acceptedKey.json() as { error: string }).error, 'JOB_NOT_FOUND');

    for (const route of ['/api/binance/account', '/api/governance/kill-switch/status', '/api/models/experiments']) {
      const response = await fetch(origin + route);
      assert.equal(response.status, 404, route);
      await response.text();
    }
  } finally {
    server.close();
    await once(server, 'close');
  }
});
