import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
globalThis.location = { hash: '#pair=ABCD2345', pathname: '/' };
globalThis.history = { replaceState() { globalThis.location.hash = ''; } };
const calls = [];
let failOnce = true;
const fetch = async (url, init) => {
  calls.push({ url, init });
  if (url.includes('/messages') && failOnce) { failOnce = false; throw new TypeError('network'); }
  const body = url.includes('/auth/pair') ? { paired: true, csrf: 'C5RF' } : { ok: true };
  return { ok: true, status: 200, json: async () => body };
};
const { create } = require('./nyang-chat-client.js');
const api = create({ fetch });
await api.ready();
assert.equal(api.csrf, 'C5RF');
await assert.rejects(api.act(null, 'POST', '/conversations/c1/messages', { text: 'x' }), /real click/);
await assert.rejects(api.act({ isTrusted: false }, 'POST', '/conversations/c1/messages', { text: 'x' }), /real click/);
assert.throws(() => api.write('POST', '/conversations/c1/messages', {}), /user action/);
await api.act({ isTrusted: true }, 'POST', '/conversations/c1/messages', { text: 'x' });
const sends = calls.filter(c => c.url.includes('/messages'));
assert.equal(sends.length, 2);  // one network error, one retry
assert.equal(sends[0].init.headers['X-Nyang-User-Action'], sends[1].init.headers['X-Nyang-User-Action']);
assert.equal(sends[1].init.headers['X-Nyang-CSRF'], 'C5RF');
await api.write('POST', '/projects', { name: 'a', roots: ['/x'] });
assert.equal(calls.at(-1).init.headers['X-Nyang-User-Action'], undefined);
console.log('chat client ok');
// the client's action list must equal the server's (openapi header) list
const fs = await import('node:fs');
const spec = JSON.parse(fs.readFileSync(new URL('../openapi.json', import.meta.url)));
for (const [p, ops] of Object.entries(spec.paths)) {
  for (const [m, op] of Object.entries(ops)) {
    const needs = (op.parameters || []).some(x => x.in === 'header' && x.name.toLowerCase() === 'x-nyang-user-action');
    const sample = p.replace('/api/v1', '').replace(/\{[^}]+\}/g, 'x1');
    assert.equal(api.isAction(m.toUpperCase(), sample), needs, `${m} ${p}`);
  }
}
console.log('action list matches openapi');

// base path: files served under /nyangstudio/ call /nyangstudio/api/v1/...
{
  const { createRequire } = await import('node:module');
  const req = createRequire(import.meta.url);
  const calls = [];
  globalThis.location = { pathname: '/nyangstudio/', hash: '' };
  delete req.cache[req.resolve('./nyang-chat-client.js')];
  const C2 = req('./nyang-chat-client.js');
  if (C2.pageBase() !== '/nyangstudio') throw new Error('pageBase ' + C2.pageBase());
  const api2 = C2.create({ fetch: async (u) => { calls.push(u); return { ok: true, status: 200, json: async () => ({}) }; } });
  await api2.read('/conversations').catch(() => {});
  if (!calls[0] || !calls[0].startsWith('/nyangstudio/api/v1/conversations')) throw new Error('url ' + calls[0]);
  globalThis.location = { pathname: '/index.html', hash: '' };
  if (C2.pageBase() !== '') throw new Error('root pageBase');
  delete globalThis.location;
  console.log('base path ok');
}
