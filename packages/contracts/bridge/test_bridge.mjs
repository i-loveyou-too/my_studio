// node packages/contracts/bridge/test_bridge.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const B = require('./prototype-bridge.js');
const snap = JSON.parse(readFileSync(new URL('../examples/codex_real_shape_snapshot.json', import.meta.url))).response;
const provs = JSON.parse(readFileSync(new URL('../examples/demo_providers.json', import.meta.url))).response;
const now = Date.parse(snap.generated_at);
const FR = [{ name: '치이카와', sess: [], ctx: {}, script: [] }, { name: '하치와레', sess: ['keep'] }];
const QUOTA = { codex: { old: true }, claude: { keep: true } };
const CAPV = { codex: {} }; const CAPN = {};
const r = B.applyTo({ FR, QUOTA, CAPV, CAPN }, snap, { now, providers: provs, label: '실제 모양 · 데모' });
assert.equal(FR[0].sess.length, 5);
assert.equal(FR[0].script[0].st, 'idle');
assert.match(FR[0].script[0].b, /세션 5개 · 모두 대기/);
assert.equal(FR[0].ctx.v, '—');                 // no context observed yet: no fake %
assert.deepEqual(FR[1].sess, ['keep']);          // other friends untouched
assert.equal(QUOTA.codex.w5h[0].r, 62);
assert.equal(QUOTA.codex.week[0].r, 94);
assert.equal(QUOTA.codex.q, 'verified');
assert.ok(QUOTA.claude.keep);
assert.equal(CAPV.codex.OBSERVE, 'real'); assert.equal(CAPV.codex.QUOTA, 'real'); assert.equal(CAPV.codex.DISPATCH, 'unv');
assert.equal(CAPN.real, '내 Mac에서 확인');
// unknown quota never becomes a number
assert.deepEqual(B.quotaView({ quotas: [{ provider: 'codex', status: 'unavailable', reason: 'x', windows: [] }] }, 'codex'), { na: true, reason: 'x' });
console.log('bridge ok');
