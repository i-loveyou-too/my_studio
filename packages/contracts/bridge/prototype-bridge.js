/* 냥's 작업실 — snapshot → design-prototype bridge (no build step, plain script).
 *
 * Turns a GET /api/v1/workspace/snapshot response (or the example file
 * codex_real_shape_snapshot.js) into the shapes the prototype's app.js keeps in
 * FR / QUOTA / CAPV, for the Codex friend 치이카와. Only providers present in the
 * snapshot change; every other friend keeps its demo data.
 *
 * Usage (in the prototype, after FR/QUOTA/CAPV exist and before the first render):
 *   <script src=".../codex_real_shape_snapshot.js"></script>
 *   <script src=".../prototype-bridge.js"></script>
 *   NyangBridge.applyTo({ FR, QUOTA, CAPV, CAPN }, window.NYANG_CODEX_REAL_SHAPE.response, { label: '실제 모양 · 데모' });
 */
(function (root) {
  'use strict';
  var PROV_KEY = { codex: 'codex', claude_code: 'claude', antigravity: 'agy', muse: 'muse', pickle: 'pickle', chatgpt_dots: 'dots' };
  var STATE_TO_ST = {
    UNKNOWN: 'idle', IDLE: 'idle', ACTIVE: 'tool', THINKING: 'tool', WORKING: 'typing', READING: 'reading',
    TESTING: 'testing', REVIEWING: 'reviewing', WAITING_APPROVAL: 'waiting', WAITING_INPUT: 'waiting',
    LIMIT_PAUSED: 'rest', FAILED: 'failed', COMPLETED: 'happy', MANUAL: 'manual'
  };
  var STATE_KO = {
    UNKNOWN: '상태 모름', IDLE: '대기', ACTIVE: '진행 중', THINKING: '생각 중', WORKING: '작업 중', READING: '읽는 중',
    TESTING: '테스트 중', REVIEWING: '검수 중', WAITING_APPROVAL: '승인 대기', WAITING_INPUT: '답 기다림',
    LIMIT_PAUSED: '한도 휴식', FAILED: '실패', COMPLETED: '완료', MANUAL: '수동 연결'
  };
  // Busier / more urgent first: which session the character acts out.
  var RANK = { WAITING_APPROVAL: 9, WAITING_INPUT: 8, FAILED: 7, LIMIT_PAUSED: 6, TESTING: 5, WORKING: 5, REVIEWING: 4,
               READING: 4, THINKING: 3, ACTIVE: 3, COMPLETED: 2, IDLE: 1, UNKNOWN: 0, MANUAL: 0 };

  function minutesUntil(iso, now) { return iso ? Math.max(0, Math.round((Date.parse(iso) - now) / 60000)) : null; }
  function daysHours(mins) { return mins == null ? null : [Math.floor(mins / 1440), Math.floor((mins % 1440) / 60)]; }

  function stFor(s) {
    if (s.overlay === 'OFFLINE') return 'offline';
    return STATE_TO_ST[s.state] || 'idle';
  }

  function friendView(snapshot, empName, now) {
    now = now || Date.now();
    var emp = snapshot.employees.filter(function (e) { return e.display_name === empName; })[0];
    if (!emp) return null;
    var sess = snapshot.sessions.filter(function (s) { return s.employee_id === emp.id; });
    sess.sort(function (a, b) { return (RANK[b.state] || 0) - (RANK[a.state] || 0) || (Date.parse(b.last_activity_at || 0) - Date.parse(a.last_activity_at || 0)); });
    var head = sess[0];
    var busy = sess.filter(function (s) { return RANK[s.state] >= 3; }).length;
    var bubble = !head ? '연결된 세션 없음'
      : head.state === 'WAITING_APPROVAL' ? '승인 필요'
      : busy ? ('세션 ' + sess.length + '개 · ' + busy + '개 진행 중')
      : ('세션 ' + sess.length + '개 · 모두 대기');
    var c = head && head.context;
    var ctx = (c && c.used_pct != null)
      ? { v: '기억 ' + Math.round(c.used_pct) + '%', s: Math.round(c.used_tokens / 1000) + 'k / ' + Math.round(c.window_tokens / 1000) + 'k 토큰', q: c.quality, note: '현재 세션 입력 맥락 ÷ 공급자가 알려 준 창 크기' }
      : (c && c.used_tokens != null)
        ? { v: Math.round(c.used_tokens / 1000) + 'k 토큰', s: '창 크기 미제공', q: c.quality, note: '분모를 몰라서 %로 표시하지 않아요' }
        : { v: '—', s: '아직 관측 안 됨', q: 'na', note: '세션이 열려 있을 때 thread/tokenUsage/updated로 받아요' };
    return {
      st: head ? stFor(head) : 'idle',
      bubble: bubble,
      sess: sess.map(function (s) {
        return { ref: s.provider_session_ref, st: s.overlay === 'OFFLINE' ? '연결 끊김' : (STATE_KO[s.state] || s.state),
                 ctx: s.context && s.context.used_pct != null ? Math.round(s.context.used_pct) + '%' : '—',
                 model: s.model_id, lastActivity: s.last_activity_at };
      }),
      ctx: ctx
    };
  }

  function quotaView(snapshot, provider, now) {
    now = now || Date.now();
    var v = snapshot.quotas.filter(function (q) { return q.provider === provider; })[0];
    if (!v || v.status === 'manual') return { na: true };
    if (v.status !== 'ok') return { na: true, reason: v.reason };
    var w5h = [], week = [], obs = null, q = 'verified', src = '';
    v.windows.forEach(function (w) {
      var mins = minutesUntil(w.resets_at, now);
      var age = Math.round((now - Date.parse(w.observed_at)) / 60000);
      obs = obs == null ? age : Math.max(obs, age);
      if (w.quality !== 'verified') q = w.quality;
      src = (w.source || '').split(':').pop();
      var label = w.model_group === 'codex' ? '계정 전체' : w.model_group;
      if (w.remaining_pct == null) return;  // never invent a number
      if (w.window_minutes === 300) w5h.push({ l: label, r: Math.round(w.remaining_pct), reset: mins });
      else week.push({ l: label, r: Math.round(w.remaining_pct), resetAt: daysHours(mins), windowMinutes: w.window_minutes });
    });
    return { src: src, q: q, obs: obs, w5h: w5h.length ? w5h : null, week: week };
  }

  function capView(providers, provider) {
    var p = providers && providers.filter(function (x) { return x.descriptor.kind === provider; })[0];
    if (!p) return null;
    var out = {};
    p.descriptor.capabilities.forEach(function (c) {
      out[c.capability] = c.verification === 'device_verified' ? 'real'
        : c.level === 'manual' ? 'man'
        : (c.level === 'unsupported' || c.level === 'unknown') ? 'no' : 'unv';
    });
    return out;
  }

  function applyTo(target, snapshot, opts) {
    opts = opts || {};
    var now = opts.now || Date.now();
    var chii = target.FR.filter(function (f) { return f.name === '치이카와'; })[0];
    var fv = friendView(snapshot, '치이카와', now);
    if (chii && fv) {
      chii.sess = fv.sess;
      chii.ctx = fv.ctx;
      chii.script = [{ st: fv.st, b: fv.bubble + (opts.label ? ' · ' + opts.label : ''), sticky: true }];
    }
    var qv = quotaView(snapshot, 'codex', now);
    if (target.QUOTA && !qv.na) target.QUOTA.codex = qv;
    if (target.CAPN) target.CAPN.real = '내 Mac에서 확인';
    if (target.CAPV && opts.providers) {
      var cv = capView(opts.providers, 'codex');
      if (cv) target.CAPV.codex = cv;
    }
    return { friend: fv, quota: qv };
  }

  root.NyangBridge = { friendView: friendView, quotaView: quotaView, capView: capView, applyTo: applyTo, PROV_KEY: PROV_KEY };
  if (typeof module !== 'undefined') module.exports = root.NyangBridge;
})(typeof window !== 'undefined' ? window : globalThis);
