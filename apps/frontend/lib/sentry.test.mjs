import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FILTERED, scrubEvent } from './sentry.ts';

const TOKEN = 'ROa0OKefQGduIfrc1xRuk9uNfjC525hWjgMS9g27AP4';

test('jeton d\'un lien de partage masqué dans l\'URL, la transaction, le fil d\'Ariane et le message', () => {
  const event = scrubEvent({
    message: `fetch failed: http://backend:8000/api/public/documents/${TOKEN}/pdf/`,
    transaction: `GET /d/${TOKEN}`,
    request: { url: `https://mizan.example/d/${TOKEN}?utm=wa`, headers: { referer: `https://mizan.example/d/${TOKEN}` } },
    breadcrumbs: [{ category: 'fetch', data: { url: `/api/public/documents/${TOKEN}/pdf/` } }],
  });
  assert.ok(!JSON.stringify(event).includes(TOKEN));
  assert.equal(event.request.url, `https://mizan.example/d/${FILTERED}?utm=wa`);
  assert.equal(event.transaction, `GET /d/${FILTERED}`);
  assert.equal(event.message, `fetch failed: http://backend:8000/api/public/documents/${FILTERED}/pdf/`);
});

test('chemins proches laissés intacts', () => {
  const paths = ['/dashboard/settings', '/d/abc', '/documents/abcdefghijklmnopqrstuvwxyz', '/orders/3f2a9c1e-5b7d-4e2f-9a8b-1c2d3e4f5a6b'];
  for (const path of paths) assert.equal(scrubEvent({ request: { url: path } }).request.url, path);
});
