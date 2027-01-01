// 냥's 작업실 · AI 채팅 서랍 · 회의실 · 인수인계/검수 · 프로젝트 기록 · 대화 가져오기 · 알림 (계획 C3~C5 화면)
// 지키는 것
// 1) 모델을 부르는 동작(보내기·추가 지시·승인 답·회의 보내기·전달·인수인계 보내기)은 사용자가 직접 누른
//    클릭/Enter에서만 1회용 동작 id(X-Nyang-User-Action)를 만들어요. 다른 코드는 이걸 만들 수 없어요.
// 2) 자동 인사·자동 회의·자동 요약·테스트 프롬프트·백그라운드 호출 코드는 없어요. 타이머는 데모 재생과 화면에만 써요.
// 3) 상태 표시·캐릭터 움직임·알림·기록 보기·가져오기는 모델을 부르지 않아요.
// 4) 데모 모드는 백엔드 계약(packages/contracts)의 메시지 모양만 흉내 내요. 실제 모델에 닿지 않아요.
'use strict';
(() => {
const ST = window.Studio;
const { $, esc, hm, md, store, S, FR, byId, PROV, PROJECTS, SPOT, STM, MASCOT, REAL, NS, portrait, setSt, next, walkTo, toast, addEvent, select, copyBrief, pending } = ST;
const openDrawer = (h, k) => ST.openDrawer(h, k), openFriend = (id, keep) => ST.openFriend(id, keep), openInbox = () => ST.openInbox(), renderCounts = () => ST.renderCounts(), renderPanel = () => ST.renderPanel();
const SIM = /[?&]sim=1\b/.test(location.search);              // jsdom 자동 시험에서만 합성 클릭 허용
const SPEED = SIM ? 0.02 : 1;
const uuid = () => (window.crypto && crypto.randomUUID ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => { const r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 3 | 8)).toString(16); }));
const iso = () => new Date().toISOString();
const tm = s => hm(new Date(s));
const dt = s => md(new Date(s));
const PK = { codex: 'codex', claude: 'claude_code', agy: 'antigravity', muse: 'muse', pickle: 'pickle', dots: 'chatgpt_dots' };
const CHAT_P = ['codex', 'claude', 'agy'];
const STEER_P = ['codex', 'claude'];
const MODEL_KINDS = ['send', 'steer', 'approve', 'meeting_send', 'meeting_relay', 'handoff_send'];
const KIND_L = { relay_task: '업무 배정', relay_status: 'Crosswalk 상태 확인', delete: '기록 지우기', import: '가져오기 요청', send: '보내기', steer: '추가 지시', interrupt: '중단', approve: '승인 답', meeting_send: '회의 보내기', meeting_relay: '회의 답 전달', handoff_send: '인수인계 보내기', settings: '설정 바꾸기', relay_check: '답장 확인' };
const MAX_MEET = 4;
// 계약 예시(examples/chat_demo_transcripts.json → model_options)와 같은 모양
const OPTS = {
  codex: { model_select: true, effort_select: true, models: [], note: '모델 목록은 Mac Runner가 무료로 읽어 오면(model/list) 여기에 떠요. 그 전엔 계정 기본 모델로 보내요.' },
  claude_code: { model_select: true, effort_select: true, models: ['fable', 'opus', 'sonnet'].map(id => ({ id, label: id, efforts: ['low', 'medium', 'high', 'xhigh', 'max'] })), note: 'claude --help 2.1.358 기준 별칭이에요.' },
  antigravity: { model_select: false, effort_select: false, models: [], note: 'ACP 세션에서 모델·추론 강도를 바꾸는 방법은 아직 확인 전이라 막아 뒀어요.' },
};
const EFF_L = { low: '낮음', medium: '보통', high: '높음', xhigh: '아주 높음', max: '최대' };
const SLUG = { AIMON: 'aimon', 'AIMON CONCEPT': 'aimon-concept', '내신의 결': 'naesin', '냥핸드/Second Brain': 'second-brain', '공모전': 'contest', '마케팅·부수입': 'marketing' };
const RELAY = {
  muse: { fit: '셋 중 가장 잘 맞아요. Muse가 Crosswalk를 쓸 때마다 직접 허용할지 물어요.', how: 'Muse 설정 → Connectors → crosswalk 연결' },
  dots: { fit: '요밍 (dots)에게 글을 보내요. 요밍이 새 글에 깨어나도록 구독을 걸어 두면 내가 보낼 때마다 요밍 쪽 사용량을 써요. 예약 작업(주기 실행)은 쓰지 않아요.', how: 'ChatGPT에 crosswalk plugin 설치 후 dot에게 board를 알려 주기' },
  pickle: { fit: 'Pickle 쪽 공식 문서가 없어 실제로 되는지 확인 전이에요.', how: 'Crosswalk 안내대로 Pickle custom connector에 키 넣기 (미확인)' },
};

// ── 저장 (데모: 이 브라우저 IndexedDB · 라이브: 작업실 서버) ─────────────────
const kv = (() => {
  let p = null; const ok = typeof indexedDB !== 'undefined';
  const open = () => p || (p = new Promise((res, rej) => { try { const r = indexedDB.open('nyang-chat', 1); r.onupgradeneeded = () => r.result.createObjectStore('kv'); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); } catch (e) { rej(e); } }));
  return {
    ok,
    get: k => ok ? open().then(db => new Promise((res, rej) => { const q = db.transaction('kv').objectStore('kv').get(k); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); })) : Promise.resolve(undefined),
    put: (k, v) => ok ? open().then(db => new Promise((res, rej) => { const t = db.transaction('kv', 'readwrite'); t.objectStore('kv').put(v, k); t.oncomplete = () => res(); t.onerror = () => rej(t.error); })) : Promise.resolve(),
  };
})();
const emptyDb = () => ({ v: 1, projects: [], convs: [], msgs: {}, atts: {}, meetings: [], handoffs: [], runs: [], imports: [], targets: {}, cw: {} });
// Crosswalk: 경림님이 12/29 Muse와 Dots(요밍)를 직접 연결했다고 알려 줬어요. Pickle은 아직 아니에요.
const CW_ON = { muse: true, dots: true };
const CW_SINCE = '2026-12-29T07:35:57Z';
const CW_DEFAULT = { fox: { agent_name: '요밍 (dots)' }, dora: { agent_name: 'Muse' }, ham: { agent_name: 'Muse' } };   // Muse 이름은 Crosswalk 기본 이름 · 다르면 화면에서 바꿔요
const RELAY_P = ['muse', 'dots', 'pickle'];
const isCw = f => !!(f && CW_ON[f.prov]);
const tgt = f => (D.targets || {})[f.id] || null;
let D = emptyDb();
const C = { calls: false, mode: 'demo', ledger: [], tickets: [], browserNotif: store.get('chat.bnotif', false), saved: null, saveErr: false, live: null };
const V = { tab: {}, cur: {}, atts: {}, ho: null, meet: null, histProj: null, note: {} };
const N = {};   // 알림: 친구별 { done, ap }
let saveT = 0;
function save() {
  clearTimeout(saveT);
  saveT = setTimeout(() => { if (C.mode !== 'demo') return; kv.put('db', D).then(() => { C.saved = new Date(); C.saveErr = false; }).catch(() => { C.saveErr = true; }); }, 300);
}

// ── 1회용 동작 표 (사용자 지시 위조 방지, 화면 쪽) ─────────────────────────
// 사람이 직접 만든 이벤트(isTrusted)에서만 만들어요. 한 번 쓰면 끝이에요. 서버는 이 값을 헤더로 받아 UserAction을 만들고,
// 모델을 부르는 명령은 그 동작에 묶인 1회용 표(서명·2분 만료·내용 해시)가 있어야만 Mac 실행기가 실행해요.
function act(e, kind, convId) {
  if (!e || !(e.isTrusted || SIM)) { toast('직접 누른 동작만 보낼 수 있어요.'); return null; }
  const a = { id: uuid(), kind, client_action_id: uuid(), origin: 'user_request', conversation_id: convId || null, created_at: iso(), used: false, model: MODEL_KINDS.includes(kind) };
  C.ledger.unshift(a); if (C.ledger.length > 200) C.ledger.pop();
  return a;
}
function spend(a) { if (!a || a.used) throw err('action_reused', '이 동작은 이미 쓰였어요. 다시 눌러 주세요.'); a.used = true; }
const err = (code, message, status = 409) => Object.assign(new Error(message), { code, status });
const NEED_LOGIN = ['login_required', 'pairing_required'];
const deviceLabel = () => { const u = navigator.userAgent || ''; return "냥's 작업실 · " + (/iPhone|Android.+Mobile/.test(u) ? '휴대폰' : /iPad|Android/.test(u) ? '태블릿' : '컴퓨터'); };
function fnv(s) { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; } return h.toString(16).padStart(8, '0'); }
function mintTicket(a, cmd, convId, payload) {
  if (!C.calls) throw err('model_calls_off', '모델 호출이 꺼져 있어요. 켜야 보낼 수 있어요.');
  if (!a.model) throw err('not_model_action', '이 동작으로는 모델을 부를 수 없어요.');
  const t = { id: uuid().slice(0, 8), user_action_id: a.id, conversation_id: convId, command_type: cmd, payload_sha: fnv(JSON.stringify(payload)), exp: Date.now() + 120000, used: false, at: iso() };
  t.sig = fnv(t.id + t.user_action_id + t.conversation_id + t.command_type + t.payload_sha + t.exp + 'demo-key');
  C.tickets.unshift(t); if (C.tickets.length > 200) C.tickets.pop();
  a.ticket = t.id; return t;
}
function useTicket(t, cmd, convId, payload) {   // 데모 실행기도 Mac 실행기처럼 다시 검사해요
  const sig = fnv(t.id + t.user_action_id + t.conversation_id + t.command_type + t.payload_sha + t.exp + 'demo-key');
  if (t.used || sig !== t.sig || Date.now() > t.exp || t.command_type !== cmd || t.conversation_id !== convId || t.payload_sha !== fnv(JSON.stringify(payload))) throw err('bad_ticket', '1회용 표 검사에 실패해서 실행하지 않았어요.');
  t.used = true;
}
const modelCallsToday = () => C.mode === 'live' ? C.ledger.filter(a => a.model && a.used && new Date(a.created_at).toDateString() === new Date().toDateString()).length : C.tickets.filter(t => new Date(t.at).toDateString() === new Date().toDateString()).length;

// ── 데모 백엔드 (계약 모양만, 실제 모델 없음) ─────────────────────────────
const RUN = {};      // convId → { timers, stream }
const sched = (cid, ms, fn) => { const r = RUN[cid] || (RUN[cid] = { timers: [] }); r.timers.push(setTimeout(fn, ms * SPEED)); };
const convOf = id => D.convs.find(c => c.id === id);
const fOf = c => c && byId[c.fid];
const msgs = cid => D.msgs[cid] || (D.msgs[cid] = []);
function addMsg(cid, m) {
  const list = msgs(cid);
  const msg = { id: uuid(), conversation_id: cid, seq: list.length + 1, role: m.role, text: m.text || '', attachments: m.attachments || [], data: m.data || {}, streaming: !!m.streaming, user_action_id: m.user_action_id || null, run_id: m.run_id || null, created_at: iso() };
  list.push(msg); const c = convOf(cid); if (c) c.updated_at = msg.created_at;
  changed(cid, msg); save(); return msg;
}
function setStatus(c, st) { c.status = st; c.updated_at = iso(); changed(c.id); save(); }
const short = t => { const s = String(t).replace(/^\[회의: [^\]]*\]\n/, '').split('\n')[0]; return s.length > 26 ? s.slice(0, 26) + '…' : s; };
function streamText(c, m, full, done) {
  let i = 0; const r = RUN[c.id] || (RUN[c.id] = { timers: [] });
  r.stream = setInterval(() => {
    i = Math.min(full.length, i + 3); m.text = full.slice(0, i); changedText(c.id, m);
    if (i >= full.length) { clearInterval(r.stream); r.stream = null; m.streaming = false; changed(c.id, m); save(); done && done(); }
  }, SIM ? 1 : 35);
}
function newRun(c, a, cmd) { const r = { id: uuid(), conversation_id: c.id, user_action_id: a.id, command_type: cmd, status: 'running', started_at: iso(), ended_at: null, artifacts: [] }; D.runs.push(r); return r; }
function endRun(c, rid, st) { const r = D.runs.find(x => x.id === rid); if (r) { r.status = st; r.ended_at = iso(); } }
function finish(c, rid, extra) {
  addMsg(c.id, { role: 'system', text: '작업 끝', run_id: rid, data: { demo: true, ...(extra || {}) } });
  endRun(c, rid, 'completed'); setStatus(c, 'idle');
  mot(c, 'happy', '작업 끝 · 확인해 주세요'); sched(c.id, 4500, () => { if (c.status === 'idle') mot(c, 'idle', '다음 지시 기다리는 중'); });
  notify(fOf(c), 'done', c, `${fOf(c).name}의 작업이 끝났어요`);
}
const demoSay = (c, text) => {
  const tag = text.startsWith('[회의') ? '회의 주제를 받았어요. ' : text.startsWith('[검수 요청]') ? '검수 요청을 받았어요. ' : text.startsWith('[업무 인수인계]') ? '인수인계를 받았어요. ' : '';
  return `(데모 응답) ${tag}'${short(text)}' 요청을 확인했어요.`;
};
const PLAYS = {
  codex(c, rid, text) {
    mot(c, 'reading', '요청 읽는 중');
    sched(c.id, 700, () => addMsg(c.id, { role: 'progress', text: short(text), run_id: rid, data: { demo: true, plan: [{ step: '원인 찾기', status: 'completed' }, { step: '수정하고 테스트', status: 'inProgress' }] } }));
    sched(c.id, 1300, () => { mot(c, 'typing', '고치는 중'); const m = addMsg(c.id, { role: 'assistant', text: '', streaming: true, run_id: rid, data: { demo: true } }); streamText(c, m, demoSay(c, text) + ' 고칠 곳을 찾았고, 수정한 뒤 테스트로 확인할게요.', () => {
      addMsg(c.id, { role: 'tool', text: 'fileChange', run_id: rid, data: { phase: 'started', item_id: 'fc_' + rid.slice(0, 4), status: 'inProgress' } }); mot(c, 'tool', '파일 고치는 중');
      sched(c.id, 900, () => {
        addMsg(c.id, { role: 'tool', text: 'fileChange', run_id: rid, data: { phase: 'completed', item_id: 'fc_' + rid.slice(0, 4), status: 'completed' } });
        addMsg(c.id, { role: 'artifact', text: '변경 내용(diff)', run_id: rid, data: { demo: true, diff: '--- a/src/demo.tsx\n+++ b/src/demo.tsx\n@@\n-  onClick={save}\n+  onClick={once(save)}\n' } });
        const key = c.id + ':' + (msgs(c.id).length + 1);
        addMsg(c.id, { role: 'approval', text: '테스트 실행', run_id: rid, data: { approval_key: key, options: ['approve', 'approve_session', 'deny'], command: 'pnpm test' } });
        setStatus(c, 'waiting_approval'); endRun(c, rid, 'waiting_approval');
        mot(c, 'waiting', '승인 필요 · 테스트 실행'); notify(fOf(c), 'ap', c, `${fOf(c).name}이(가) 테스트 실행 승인을 기다려요`);
      });
    }); });
  },
  claude(c, rid, text) {
    mot(c, 'reading', '설계 문서 읽는 중');
    sched(c.id, 600, () => addMsg(c.id, { role: 'tool', text: 'docs/plan.md', run_id: rid, data: { phase: 'started', item_id: 'tu_' + rid.slice(0, 4), status: null } }));
    sched(c.id, 1500, () => { addMsg(c.id, { role: 'tool', text: 'docs/plan.md', run_id: rid, data: { phase: 'completed', item_id: 'tu_' + rid.slice(0, 4), status: 'completed' } }); mot(c, 'reviewing', '검토 의견 쓰는 중');
      const m = addMsg(c.id, { role: 'assistant', text: '', streaming: true, run_id: rid, data: { demo: true } }); streamText(c, m, demoSay(c, text) + ' 두 군데 고칠 점이 있어요. 하나는 에러 처리, 하나는 이름 정리예요.', () => sched(c.id, 400, () => finish(c, rid, { cost_estimate_usd: 0.03 }))); });
  },
  agy(c, rid, text) {
    mot(c, 'tool', '자료 찾는 중');
    sched(c.id, 600, () => addMsg(c.id, { role: 'progress', text: '', run_id: rid, data: { demo: true, plan: [{ content: '관련 자료 찾기', status: 'in_progress' }] } }));
    sched(c.id, 1000, () => addMsg(c.id, { role: 'tool', text: '자료 검색', run_id: rid, data: { phase: 'started', item_id: 't_' + rid.slice(0, 4), status: null } }));
    sched(c.id, 2000, () => { addMsg(c.id, { role: 'tool', text: '자료 검색', run_id: rid, data: { phase: 'completed', item_id: 't_' + rid.slice(0, 4), status: 'completed' } }); mot(c, 'typing', '정리하는 중');
      const m = addMsg(c.id, { role: 'assistant', text: '', streaming: true, run_id: rid, data: { demo: true } }); streamText(c, m, demoSay(c, text) + ' 조건에 맞는 자료 3개를 찾았어요.', () => sched(c.id, 400, () => finish(c, rid, { stop_reason: 'end_turn' }))); });
  },
};
function stopRun(c) { const r = RUN[c.id]; if (r) { r.timers.forEach(clearTimeout); r.timers = []; if (r.stream) { clearInterval(r.stream); r.stream = null; } } msgs(c.id).forEach(m => { if (m.streaming) { m.streaming = false; changed(c.id, m); } }); }
function demoStart(c, a, text, attIds, cmd = 'send') {
  if (['queued', 'running', 'waiting_approval'].includes(c.status)) throw err('busy', '지금 작업 중이에요. 추가 지시나 중단을 써 주세요.');
  if (!String(text).trim()) throw err('empty_message', '보낼 내용을 적어 주세요.');
  const payload = { provider: c.provider, text, attIds, model: c.choice.model, effort: c.choice.effort, folder: c.work_folder, resume: c.provider_session_ref };
  const t = mintTicket(a, 'start_turn', c.id, payload); spend(a);
  const r = newRun(c, a, 'start_turn');
  addMsg(c.id, { role: 'user', text, attachments: attIds, user_action_id: a.id, run_id: r.id, data: { ticket: t.id, via: cmd } });
  setStatus(c, 'queued'); mot(c, 'reading', '지시 받음');
  if (!c.provider_session_ref) c.provider_session_ref = { codex: 'thr_demo_', claude: 'ses_demo_', agy: 'acp_demo_' }[c.fid && byId[c.fid].prov] + c.id.slice(0, 4);
  sched(c.id, 400, () => { useTicket(t, 'start_turn', c.id, payload); setStatus(c, 'running'); PLAYS[byId[c.fid].prov](c, r.id, text); });
  return { run_id: r.id };
}
function demoRelaySend(c, a, text, attIds) {
  if (attIds && attIds.length) throw err('relay_no_attachments', 'Crosswalk로는 파일·이미지 보내기가 확인되지 않아 글만 보낼 수 있어요');
  if (!String(text).trim()) throw err('empty_message', '보낼 내용을 적어 주세요.');
  const f = byId[c.fid], payload = { relay: 'crosswalk', target: tgt(f), text };
  const t = mintTicket(a, 'start_turn', c.id, payload); spend(a); useTicket(t, 'start_turn', c.id, payload);
  addMsg(c.id, { role: 'user', text, user_action_id: a.id, data: { ticket: t.id, via: 'crosswalk' } });
  addMsg(c.id, { role: 'system', text: 'Crosswalk에 보냈어요 (데모라 실제로 보내지 않았어요). 답은 상대가 확인해야 오고, 내가 답장 확인을 누를 때만 읽어요.', data: { relay: 'crosswalk', demo: true } });
  c.provider_session_ref = c.provider_session_ref || 'post_demo_' + c.id.slice(0, 4);
  cwMot(f, 'handoff', 'Crosswalk로 보냄'); sched(c.id, 2500, () => cwMot(f, 'manual', '답 기다리는 중 · 보낸 ' + hm(new Date())));
  addEvent(f, `Crosswalk로 업무 보냄 · '${short(text)}'`, 'man');
  return { relay: { post_id: c.provider_session_ref } };
}
const Demo = {
  name: 'demo',
  init() {
    return kv.get('db').then(v => { if (v && v.v === 1) D = v; }).catch(() => {}).then(() => {
      D.targets = D.targets || {}; D.cw = D.cw || {}; Object.keys(CW_DEFAULT).forEach(k => { const t = D.targets[k]; if (!t || (!t.agent_name && !t.crosswalk)) D.targets[k] = { ...CW_DEFAULT[k], crosswalk: t && t.crosswalk || null, at: CW_SINCE, relay_connected: null, from: 'default' }; });
      if (!D.projects.length) D.projects = PROJECTS.map(n => ({ id: uuid(), name: n, roots: ['/demo/projects/' + SLUG[n]], created_at: iso() }));
      // 새로고침으로 끊긴 데모 작업은 멈춤으로 정리해요 (다시 실행하지 않아요)
      D.convs.forEach(c => { if (['queued', 'running'].includes(c.status)) { c.status = 'interrupted'; addMsg(c.id, { role: 'system', text: '화면을 새로 열어서 데모 작업이 멈췄어요. 다시 실행하지 않아요.', data: { demo: true } }); } msgs(c.id).forEach(m => { m.streaming = false; }); });
      if (!D.convs.length) seed();
    });
  },
  setCalls(a, on) { spend(a); C.calls = on; return Promise.resolve({ enabled: on }); },
  estop(a) { spend(a); C.calls = false; let n = 0; D.convs.forEach(c => { if (['queued', 'running', 'waiting_approval'].includes(c.status)) { stopRun(c); addMsg(c.id, { role: 'system', text: '비상 정지로 멈췄어요', data: { interrupted: true } }); setStatus(c, 'interrupted'); mot(c, 'idle', '비상 정지로 멈춤'); n++; } }); return Promise.resolve({ stopped: n }); },
  addProject(name, roots) { const p = { id: uuid(), name, roots, created_at: iso() }; D.projects.push(p); save(); return Promise.resolve(p); },
  addRoot(pj, root) { if (!pj.roots.includes(root)) pj.roots.push(root); save(); return Promise.resolve(pj); },
  createConv(o) {
    const f = byId[o.fid], prov = PK[f.prov];
    const relay = RELAY_P.includes(f.prov);
    if (!CHAT_P.includes(f.prov) && !relay) return Promise.reject(err('no_chat_for_provider', '이 친구는 채팅 연동이 없어요'));
    if (relay && !(isCw(f) && tgt(f))) return Promise.reject(err('relay_not_configured', '이 친구는 공식 채팅 연동이 없어요. Crosswalk를 연결하고 받는 곳을 정하면 글을 보낼 수 있어요 (아니면 브리프 복사)'));
    const p = D.projects.find(x => x.id === o.project_id); if (!p) return Promise.reject(err('project_not_found', '프로젝트가 없어요', 404));
    if (!inRoots(p, o.work_folder)) return Promise.reject(err('folder_outside_project', '작업 폴더는 프로젝트에 등록한 폴더 안이어야 해요'));
    if (o.mode === 'resume' && !o.resume_ref) return Promise.reject(err('resume_ref_required', '이어갈 세션을 골라 주세요'));
    const op = OPTS[prov] || { model_select: false, effort_select: false }; if ((o.model && !op.model_select) || (o.effort && !op.effort_select)) return Promise.reject(err('model_select_unsupported', op.note));
    const c = { id: uuid(), project_id: p.id, employee_id: f.id, fid: f.id, provider: prov, work_folder: normPath(o.work_folder), mode: o.mode || 'new', provider_session_ref: o.mode === 'resume' ? o.resume_ref : null, choice: { model: o.model || null, effort: o.effort || null }, status: 'idle', meeting_id: o.meeting_id || null, created_at: iso(), updated_at: iso(), imported: o.imported || null, title: o.title || null };
    D.convs.push(c); D.msgs[c.id] = []; save(); return Promise.resolve(c);
  },
  setChoice(c, model, effort) { const op = OPTS[c.provider]; if ((model && !op.model_select) || (effort && !op.effort_select)) return Promise.reject(err('model_select_unsupported', op.note)); c.choice = { model: model || null, effort: effort || null }; save(); return Promise.resolve(c); },
  attach(file, dataUrl, sha) { const a = { id: uuid(), filename: file.name, mime: file.type || 'application/octet-stream', size: file.size, sha256: sha, kind: /^image\//.test(file.type) ? 'image' : 'file', stored_path: '(데모) 이 브라우저', created_at: iso(), url: file.size <= 3e6 ? dataUrl : null }; D.atts[a.id] = a; save(); return Promise.resolve(a); },
  send(a, c, text, attIds) { try { return Promise.resolve(RELAY_P.includes(byId[c.fid].prov) ? demoRelaySend(c, a, text, attIds) : demoStart(c, a, text, attIds)); } catch (e) { return Promise.reject(e); } },
  setTarget(fid, t) { D.targets[fid] = { agent_name: t.agent_name || null, crosswalk: t.crosswalk || null, at: iso(), relay_connected: null, from: 'user' }; save(); return Promise.resolve({ configured: true, relay_connected: null }); },
  relayTask(a, c, title, note, wake) {
    try {
      const f = byId[c.fid], payload = { relay: 'crosswalk', task: title, note, wake };
      let t = null; if (wake) { t = mintTicket(a, 'start_turn', c.id, payload); useTicket(t, 'start_turn', c.id, payload); } spend(a);
      addMsg(c.id, { role: 'user', text: title + (note ? '\n' + note : ''), user_action_id: a.id, data: { via: 'crosswalk_task', wake, ticket: t && t.id } });
      addMsg(c.id, { role: 'system', text: `업무를 Crosswalk에 올렸어요 (데모라 실제로 올리지 않았어요). ${wake ? '바로 깨우기를 켜서 상대가 곧 볼 수 있어요.' : '깨우지 않았어요. 상대가 다음에 확인할 때 가져가요.'}`, data: { relay: 'crosswalk', demo: true } });
      cwMot(f, 'handoff', '업무 올림'); sched(c.id, 2500, () => cwMot(f, 'manual', '업무 올림 · ' + hm(new Date())));
      addEvent(f, `Crosswalk 업무 배정 · '${short(title)}'${wake ? ' · 깨움' : ''}`, 'man'); return Promise.resolve({ ok: true });
    } catch (e) { return Promise.reject(e); }
  },
  relayStatus(a, f) { spend(a); D.cw[f.id] = { ...(D.cw[f.id] || {}), status_text: `(데모) board 멤버 글 원문이 여기에 그대로 보여요.\n${(tgt(f) || {}).agent_name || f.name} · 마지막 글 ${hm(new Date())}`, status_at: iso() }; save(); return Promise.resolve(cwCard(f)); },
  relayCheck(a, c) {
    spend(a); D.cw[c.fid] = { ...(D.cw[c.fid] || {}), checked_at: iso() };
    const list = msgs(c.id), lu = list.map(m => m.role).lastIndexOf('user'), la = list.map(m => m.role).lastIndexOf('assistant');
    if (lu > la) { const u = list[lu]; addMsg(c.id, { role: 'assistant', text: `(데모 답장) '${short(u.text)}' 받았어요. 정리해서 결과를 보내 드릴게요.`, data: { relay: 'crosswalk', demo: true } }); cwMot(byId[c.fid], 'happy', '답 받음'); notify(byId[c.fid], 'done', c, `${byId[c.fid].name}에게서 답이 왔어요`); save(); return Promise.resolve({ checked: true, new_text: true }); }
    save(); return Promise.resolve({ checked: true, new_text: false });
  },
  steer(a, c, text) {
    try {
      if (!['running', 'waiting_approval', 'queued'].includes(c.status)) throw err('not_running', '진행 중인 작업이 없어요. 새 메시지로 보내 주세요');
      if (!STEER_P.includes(byId[c.fid].prov)) throw err('steer_unsupported', '이 친구는 작업 중 추가 지시를 지원하지 않아요. 중단 후 다시 보내 주세요');
      const t = mintTicket(a, 'steer', c.id, { text }); spend(a);
      addMsg(c.id, { role: 'user', text, user_action_id: a.id, data: { steer: true, ticket: t.id } });
      sched(c.id, 500, () => { useTicket(t, 'steer', c.id, { text }); addMsg(c.id, { role: 'assistant', text: `(데모 응답) 추가 지시 '${short(text)}'를 지금 작업에 반영할게요.`, data: { demo: true } }); });
      return Promise.resolve({ ok: true });
    } catch (e) { return Promise.reject(e); }
  },
  interrupt(a, c) {
    spend(a);
    if (!['queued', 'running', 'waiting_approval'].includes(c.status)) return Promise.resolve({ status: c.status, note: '멈출 작업이 없어요' });
    stopRun(c); addMsg(c.id, { role: 'system', text: '중단했어요', data: { interrupted: true } });
    D.runs.filter(r => r.conversation_id === c.id && ['running', 'waiting_approval', 'queued'].includes(r.status)).forEach(r => { r.status = 'interrupted'; r.ended_at = iso(); });
    setStatus(c, 'interrupted'); mot(c, 'idle', '중단함 · 다음 지시 기다리는 중'); return Promise.resolve({ status: 'interrupt_sent' });
  },
  approve(a, c, key, decision) {
    try {
      const ap = msgs(c.id).find(m => m.role === 'approval' && m.data.approval_key === key && !m.data.decision);
      if (!ap || decidedKey(c.id, key)) throw err('approval_not_pending', '이미 처리했거나 없는 승인 요청이에요');
      const payload = { key, decision };
      const t = decision === 'deny' ? null : mintTicket(a, 'approval_response', c.id, payload); spend(a);
      addMsg(c.id, { role: 'approval', text: '승인 결정: ' + decision, user_action_id: a.id, data: { approval_key: key, decision, ticket: t && t.id } });
      clearApNotice(c);
      if (decision === 'deny') { addMsg(c.id, { role: 'system', text: '거절해서 실행하지 않았어요', data: {} }); setStatus(c, 'idle'); mot(c, 'idle', '거절됨 · 다음 지시 기다리는 중'); return Promise.resolve({ ok: true }); }
      const r = newRun(c, a, 'approval_response'); setStatus(c, 'running'); mot(c, 'testing', '테스트 실행 중');
      sched(c.id, 400, () => { useTicket(t, 'approval_response', c.id, payload); addMsg(c.id, { role: 'tool', text: ap.data.command || '명령', run_id: r.id, data: { phase: 'started', item_id: 'ce_' + r.id.slice(0, 4), status: 'inProgress' } }); });
      sched(c.id, 1800, () => { addMsg(c.id, { role: 'tool', text: ap.data.command || '명령', run_id: r.id, data: { phase: 'completed', item_id: 'ce_' + r.id.slice(0, 4), status: 'completed' } }); const m = addMsg(c.id, { role: 'assistant', text: '', streaming: true, run_id: r.id, data: { demo: true } }); streamText(c, m, '(데모 응답) 테스트 14개가 모두 통과했어요.', () => finish(c, r.id)); });
      return Promise.resolve({ ok: true });
    } catch (e) { return Promise.reject(e); }
  },
  createMeeting(pid, topic, convIds) {
    if (convIds.length < 2 || convIds.length > MAX_MEET) return Promise.reject(err('meeting_size', `회의에는 2~${MAX_MEET}명이 참여해요`));
    const m = { id: uuid(), project_id: pid, topic, participants: convIds, created_at: iso() }; D.meetings.push(m); convIds.forEach(id => { convOf(id).meeting_id = m.id; }); save(); return Promise.resolve(m);
  },
  meetingSend(a, mt, text, to) {
    try {
      if (!to.length || to.some(id => !mt.participants.includes(id))) throw err('meeting_bad_recipients', '이 회의 참여자에게만 보낼 수 있어요');
      const busy = to.filter(id => ['queued', 'running', 'waiting_approval'].includes(convOf(id).status)); if (busy.length) throw err('busy', '작업 중인 참여자가 있어요. 끝난 뒤 보내 주세요');
      if (!C.calls) throw err('model_calls_off', '모델 호출이 꺼져 있어요. 켜야 보낼 수 있어요.');
      const tks = [], runs = to.map(id => { const sub = { ...a, client_action_id: a.client_action_id + ':' + id, used: false }; const r = demoStart(convOf(id), sub, `[회의: ${mt.topic}]\n${text}`, [], 'meeting').run_id; tks.push(sub.ticket); return r; });
      spend(a); a.ticket = tks.join(', #'); return Promise.resolve({ meeting_id: mt.id, runs });
    } catch (e) { return Promise.reject(e); }
  },
  meetingRelay(a, mt, msgId, to, note) {
    const src = Object.values(D.msgs).flat().find(m => m.id === msgId);
    if (!src || !mt.participants.includes(src.conversation_id) || src.role !== 'assistant') return Promise.reject(err('relay_bad_source', '회의 참여자의 답변만 전달할 수 있어요'));
    const who = fOf(convOf(src.conversation_id)).name;
    return Demo.meetingSend(a, mt, `${who}의 답변을 전달해요${note ? ' — ' + note : ''}:\n\n${src.text}`, to.filter(id => id !== src.conversation_id));
  },
  draftHandoff(o) {
    const a = convOf(o.from), b = convOf(o.to);
    if (a.project_id !== b.project_id) return Promise.reject(err('handoff_project_mismatch', '같은 프로젝트 안에서만 넘길 수 있어요'));
    const h = { id: uuid(), project_id: a.project_id, kind: o.kind, from_conversation_id: a.id, to_conversation_id: b.id, goal: o.goal, note: o.note || '', include_message_ids: o.ids, package_text: packageText(o.kind, a, b, o.goal, o.note, o.ids), status: 'draft', created_at: iso() };
    D.handoffs.push(h); save(); return Promise.resolve(h);
  },
  sendHandoff(a, h) {
    if (h.status !== 'draft') return Promise.reject(err('handoff_already_sent', '이미 보냈어요'));
    try { const out = demoStart(convOf(h.to_conversation_id), a, h.package_text, [], 'handoff'); h.status = 'sent'; save(); return Promise.resolve({ ...out, handoff_id: h.id }); } catch (e) { return Promise.reject(e); }
  },
  importConv(o) { return Demo.createConv(o).then(c => { (o.messages || []).forEach(m => addMsg(c.id, m)); D.imports.push({ id: uuid(), conversation_id: c.id, source: o.imported.source, count: (o.messages || []).length, at: iso() }); save(); return c; }); },
  clearProject(pid) {
    const ids = D.convs.filter(c => c.project_id === pid).map(c => c.id);
    ids.forEach(id => { const c = convOf(id); stopRun(c); delete D.msgs[id]; });
    D.convs = D.convs.filter(c => c.project_id !== pid); D.meetings = D.meetings.filter(m => m.project_id !== pid); D.handoffs = D.handoffs.filter(h => h.project_id !== pid); D.runs = D.runs.filter(r => !ids.includes(r.conversation_id)); D.imports = D.imports.filter(i => !ids.includes(i.conversation_id));
    save(); return Promise.resolve({ removed: ids.length });
  },
};
function packageText(kind, a, b, goal, note, ids) {
  const picked = ids.map(id => msgs(a.id).find(m => m.id === id)).filter(Boolean);
  const diffs = msgs(a.id).filter(m => m.role === 'artifact');
  const lines = [`[${kind === 'review' ? '검수 요청' : '업무 인수인계'}] ${byId[a.fid].name} → ${byId[b.fid].name}`, `목표: ${goal}`, `작업 폴더: ${a.work_folder}`];
  if (note) lines.push(`메모: ${note}`);
  picked.forEach(m => lines.push(`\n--- ${m.role} #${m.seq} ---\n${m.text.slice(0, 4000)}`));
  if (diffs.length) lines.push(`\n--- 최근 변경 내용 ---\n${(diffs[diffs.length - 1].data.diff || '').slice(0, 8000)}`);
  if (kind === 'review') lines.push('\n검수 기준: 버그·누락·테스트 여부를 확인하고, 통과/수정 필요 중 하나로 답해 주세요.');
  return lines.join('\n');
}
const normPath = p => String(p || '').trim().replace(/\/+$/, '').replace(/\/{2,}/g, '/');
function inRoots(p, folder) { const f = normPath(folder); if (!f.startsWith('/') || /(^|\/)\.\.(\/|$)/.test(f)) return false; return p.roots.some(r => { r = normPath(r); return f === r || f.startsWith(r + '/'); }); }
const decidedKey = (cid, key) => msgs(cid).some(m => m.role === 'approval' && m.data.approval_key === key && m.data.decision);

// 계약 예시 대화를 데모 기록으로 넣어요 (DEMO 표시 · 실제 모델이 만든 글이 아니에요)
function seed() {
  const p = n => D.projects.find(x => x.name === n);
  const mk = (fid, pn, status, ref, list, title) => {
    const pr = p(pn), c = { id: uuid(), project_id: pr.id, employee_id: fid, fid, provider: PK[byId[fid].prov], work_folder: pr.roots[0], mode: 'new', provider_session_ref: ref, choice: { model: null, effort: null }, status: 'idle', meeting_id: null, created_at: iso(), updated_at: iso(), imported: null, title, seeded: true };
    D.convs.push(c); D.msgs[c.id] = [];
    list.forEach(m => addMsg(c.id, { ...m, data: { ...(m.data || {}), demo: true } }));
    c.status = status; return c;
  };
  const c1 = mk('chii', 'AIMON', 'waiting_approval', 'thr_chat_01', [
    { role: 'user', text: '출석 버튼이 두 번 눌려요. 고쳐 줘' },
    { role: 'progress', text: '출석 화면 버튼 고치기', data: { plan: [{ step: '원인 찾기', status: 'completed' }, { step: '수정하고 테스트', status: 'inProgress' }] } },
    { role: 'assistant', text: '버튼이 두 번 눌리는 원인을 찾았어요. 수정한 뒤 테스트를 돌릴게요.' },
    { role: 'tool', text: 'fileChange', data: { phase: 'started', item_id: 'fc_1', status: 'inProgress' } },
    { role: 'artifact', text: '변경 내용(diff)', data: { diff: '--- a/attendance.tsx\n+++ b/attendance.tsx\n@@\n-  onClick={save}\n+  onClick={once(save)}\n' } },
  ], '출석 버튼 두 번 눌림');
  addMsg(c1.id, { role: 'approval', text: '테스트 실행', data: { demo: true, approval_key: c1.id + ':6', options: ['approve', 'approve_session', 'deny'], command: 'pnpm test' } });
  mk('hachi', 'AIMON', 'idle', 'ses_demo_b7', [
    { role: 'user', text: '설계 검토해 줘' }, { role: 'tool', text: 'docs/plan.md', data: { phase: 'completed', item_id: 'tu_1', status: 'completed' } },
    { role: 'assistant', text: '설계를 검토했어요. 두 군데 고칠 점이 있어요.' }, { role: 'system', text: '작업 끝', data: { cost_estimate_usd: 0.03 } },
  ], '설계 검토');
  mk('usagi', '내신의 결', 'idle', 'acp_demo_1', [
    { role: 'user', text: '공모전 찾아 줘' }, { role: 'progress', text: '', data: { plan: [{ content: '관련 자료 찾기', status: 'completed' }] } },
    { role: 'tool', text: '공모전 공고 검색', data: { phase: 'completed', item_id: 't1', status: 'completed' } },
    { role: 'assistant', text: '조건에 맞는 공모전 3개를 찾았어요.' }, { role: 'system', text: '작업 끝', data: { stop_reason: 'end_turn' } },
  ], '공모전 찾기');
}

// ── 라이브 백엔드 (작업실 서버가 이 화면을 띄울 때만 · 계약 openapi.json 경로 그대로) ──────────
// 작업실 서버(냥핸드 운영 서버의 HTTPS 주소, 또는 개발용 127.0.0.1)가 이 화면을 직접 내보낼 때만 라이브예요. claude.ai 시안은 늘 데모예요.
const LIVE_OK = /^https?:$/.test(location.protocol) && !/(^|\.)(claude\.ai|claude\.site|claudeusercontent\.com)$/.test(location.hostname) && !/[?&]demo=1\b/.test(location.search) && typeof fetch === 'function';
const BUSY_ST = ['queued', 'running', 'waiting_approval'];
const Http = (() => {
  // 작업실이 하위 경로(예: https://aimon.teamzsoft.com/nyangstudio/)에 있어도 같은 경로 밑의 /api/v1을 불러요. nginx가 /nyangstudio를 떼고 서버에 넘겨요.
  const ROOT = (location.pathname || '/').replace(/[^/]*$/, '').replace(/\/+$/, '');
  const base = () => location.origin + ROOT + '/api/v1', q = '?workspace=live'; let csrf = null;
  const req = (method, path, body, a) => {
    const h = { 'Content-Type': 'application/json' }; if (a) { spend(a); h['X-Nyang-User-Action'] = a.client_action_id; } if (method !== 'GET' && csrf) h['X-Nyang-CSRF'] = csrf;
    return fetch(base() + path + (path.includes('?') ? '&' : '?') + 'workspace=live', { method, headers: h, body: body == null ? undefined : JSON.stringify(body) })
      .then(r => r.json().catch(() => ({})).then(j => { if (!r.ok) { const e = err((j.error && j.error.code) || j.code || 'http_' + r.status, (j.error && j.error.message) || j.message || j.detail || `서버 오류 ${r.status}`, r.status); if (r.status === 401 && NEED_LOGIN.includes(e.code) && !path.startsWith('/auth/') && C.ready) openLogin(true); throw e; } return j; }));
  };
  const emp = {}; const streams = {};
  const toConv = c => ({ ...c, fid: Object.keys(emp).find(k => emp[k] === c.employee_id) || null });
  function listen(c, after) {
    if (streams[c.id] || typeof EventSource === 'undefined') return;
    const es = new EventSource(`${base()}/conversations/${c.id}/stream${q}&after_seq=${after || 0}`); streams[c.id] = es;
    es.addEventListener('message', ev => { const m = JSON.parse(ev.data), list = msgs(c.id), i = list.findIndex(x => x.id === m.id); if (i >= 0) list[i] = m; else list.push(m); list.sort((x, y) => x.seq - y.seq); onLiveMsg(c, m); changed(c.id, m); });
    es.addEventListener('status', ev => { const s = JSON.parse(ev.data).status; if (s !== c.status) { c.status = s; liveMotion(c); changed(c.id); } if (!['queued', 'running', 'waiting_approval'].includes(s) && msgs(c.id).length) { es.close(); delete streams[c.id]; } });
  }
  return {
    name: 'live',
    init() {
      const pm = (location.hash || '').match(/pair=([A-Za-z0-9-]{6,20})/);
      return (pm ? Http.pair(pm[1]).then(() => { if (history.replaceState) history.replaceState(null, '', location.pathname + location.search); }) : Promise.resolve()).then(() => req('GET', '/auth/session')).then(s => { csrf = s.csrf || null; C.pwLogin = s.password_login !== false; if (s.required && !s.paired) throw err('login_required', '먼저 로그인해 주세요', 401); })
        .then(() => req('GET', '/workspace/snapshot')).then(s => { (s.employees || []).forEach(e => { const f = FR.find(x => x.name === e.display_name); if (f) emp[f.id] = e.id; }); })
        .then(() => Promise.all([req('GET', '/projects'), req('GET', '/conversations'), req('GET', '/settings/model-calls')]))
        .then(([ps, cs, mc]) => { D = emptyDb(); D.projects = ps; D.convs = cs.map(toConv); C.calls = !!mc.enabled; C.live = { at: new Date(), minted: mc.tickets_minted }; Http.friends().catch(() => {}); return Promise.all([Http.settings().catch(() => {}), ...D.convs.filter(c => BUSY_ST.includes(c.status)).map(c => Http.loadMessages(c).catch(() => {})), ...['codex', 'claude_code', 'antigravity'].map(p => req('GET', `/providers/${p}/model-options`).then(o => { OPTS[p] = o; }).catch(() => {}))]); });
    },
    setCalls: (a, on) => req('PATCH', '/settings/model-calls', { enabled: on }, a).then(r => { C.calls = !!r.enabled; return r; }),
    estop: a => req('POST', '/settings/emergency-stop', {}, a).then(r => { C.calls = false; return r; }),
    addProject: (name, roots) => req('POST', '/projects', { name, roots }).then(p => { D.projects.push(p); return p; }),
    addRoot: (pj, root) => req('POST', `/projects/${pj.id}/roots`, { root }).then(p => Object.assign(pj, { roots: p.roots })),
    settings: () => req('GET', '/settings').then(st => { C.settings = st; return st; }),
    createConv: o => req('POST', '/conversations', { project_id: o.project_id, employee_id: emp[o.fid], work_folder: o.work_folder, mode: o.mode, resume_ref: o.resume_ref || null, model: o.model || null, effort: o.effort || null }).then(c => { c = toConv(c); c.title = o.title || null; D.convs.push(c); D.msgs[c.id] = []; return c; }),
    setChoice: (c, model, effort) => req('PATCH', `/conversations/${c.id}/choice`, { model: model || null, effort: effort || null }).then(n => Object.assign(c, { choice: n.choice || { model, effort } })),
    loadMessages: c => req('GET', `/conversations/${c.id}/messages`).then(list => { D.msgs[c.id] = list; changed(c.id); if (['queued', 'running', 'waiting_approval'].includes(c.status)) listen(c, list.length ? list[list.length - 1].seq : 0); }),
    attach: (file, dataUrl) => req('POST', '/attachments', { filename: file.name, mime: file.type || 'application/octet-stream', data_base64: dataUrl.split(',')[1] }).then(a => { a.url = /^image\//.test(a.mime) && file.size <= 3e6 ? dataUrl : null; D.atts[a.id] = a; return a; }),
    send: (a, c, text, attIds) => req('POST', `/conversations/${c.id}/messages`, { text, attachment_ids: attIds }, a).then(r => { c.status = 'queued'; listen(c, (r.message && r.message.seq - 1) || 0); return r; }),
    steer: (a, c, text) => req('POST', `/conversations/${c.id}/steer`, { text }, a),
    interrupt: (a, c) => req('POST', `/conversations/${c.id}/interrupt`, null, a),
    approve: (a, c, key, decision) => req('POST', `/conversations/${c.id}/approvals`, { approval_key: key, decision }, a).then(r => { listen(c, 0); return r; }),
    createMeeting: (pid, topic, convIds) => req('POST', '/meetings', { project_id: pid, topic, participants: convIds }).then(m => { D.meetings.push(m); convIds.forEach(id => { const c = convOf(id); if (c) c.meeting_id = m.id; }); return m; }),
    meetingSend: (a, mt, text, to) => req('POST', `/meetings/${mt.id}/messages`, { text, to }, a).then(r => { to.forEach(id => listen(convOf(id), 0)); return r; }),
    meetingRelay: (a, mt, msgId, to, note) => req('POST', `/meetings/${mt.id}/relay`, { message_id: msgId, to, note: note || '' }, a).then(r => { to.forEach(id => listen(convOf(id), 0)); return r; }),
    draftHandoff: o => req('POST', '/handoffs', { kind: o.kind, from_conversation_id: o.from, to_conversation_id: o.to, goal: o.goal, note: o.note || '', include_message_ids: o.ids }).then(h => { D.handoffs.push(h); return h; }),
    sendHandoff: (a, h) => req('POST', `/handoffs/${h.id}/send`, null, a).then(r => { h.status = 'sent'; listen(convOf(h.to_conversation_id), 0); return r; }),
    history: pid => req('GET', `/projects/${pid}/history`),
    importConv: o => Http.createConv(o).then(c => { c.imported = o.imported; (o.messages || []).forEach(m => addMsg(c.id, m)); return c; }),
    clearProject: () => Promise.reject(err('not_in_contract', '프로젝트 전체 지우기는 서버에 없어요. 대화마다 지워 주세요')),
    pair: code => req('POST', '/auth/pair', { code, label: "냥's 작업실 화면" }).then(r => { csrf = r.csrf; return r; }),
    snapshot: () => req('GET', '/workspace/snapshot'),
    events: cur => req('GET', `/events?cursor=${cur || 0}&limit=200`),
    login: pw => req('POST', '/auth/login', { password: pw, label: deviceLabel() }).then(r => { csrf = r.csrf; return r; }),
    reloadConvs: () => req('GET', '/conversations').then(cs => { D.convs = cs.map(toConv).map(c => ({ ...(convOf(c.id) || {}), ...c })); }),
    setTarget: (fid, t) => req('PUT', `/relay/crosswalk/targets/${emp[fid]}`, { agent_name: t.agent_name || null, crosswalk: t.crosswalk || null, to: t.agent_name || null }).then(r => { D.targets[fid] = { agent_name: t.agent_name || null, crosswalk: t.crosswalk || null, at: iso(), relay_connected: r && r.relay_connected, from: 'server' }; return r; }),
    friends: () => req('GET', '/relay/crosswalk/friends').then(list => { C.friends = {}; (list || []).forEach(k => { const fid = Object.keys(emp).find(x => emp[x] === k.employee_id); if (fid) { C.friends[fid] = k; if (k.agent_name || k.crosswalk) D.targets[fid] = { agent_name: k.agent_name, crosswalk: k.crosswalk, from: 'server' }; } }); renderPanel(); return C.friends; }),
    relayStatus: (a, f) => req('POST', `/relay/crosswalk/friends/${emp[f.id]}/status`, null, a).then(k => { C.friends = C.friends || {}; C.friends[f.id] = k; return k; }),
    relayTask: (a, c, title, note, wake) => req('POST', `/conversations/${c.id}/relay/tasks`, { title, note: note || '', wake: !!wake }, a).then(r => Http.loadMessages(c).then(() => r)),
    relayCheck: (a, c) => req('POST', `/conversations/${c.id}/relay/check`, null, a).then(r => { if (r && r.friend) { C.friends = C.friends || {}; C.friends[c.fid] = r.friend; } return Http.loadMessages(c).then(() => r); }),
    notifications: after => req('GET', `/notifications?after_seq=${after || 0}`),
    markRead: seq => req('POST', '/notifications/read', { up_to_seq: seq }),
    importReq: (a, o) => req('POST', '/imports', { project_id: o.project_id, employee_id: emp[o.fid], op: o.op, source_ref: o.source_ref || null, work_folder: o.work_folder || null }, a),
    importGet: id => req('GET', `/imports/${id}`),
    manualPreview: (fmt, content) => req('POST', '/imports/manual/preview', { format: fmt, content }),
    manualImport: (a, o) => req('POST', '/imports/manual', { project_id: o.project_id, employee_id: emp[o.fid], format: o.format, content: o.content, index: o.index || 0, work_folder: o.work_folder || null }, a).then(c => { c = toConv(c); D.convs.push(c); return c; }),
    exportProject: pid => req('GET', `/projects/${pid}/export`),
    deleteConv: (a, c) => req('DELETE', `/conversations/${c.id}`, null, a).then(r => { D.convs = D.convs.filter(x => x.id !== c.id); delete D.msgs[c.id]; return r; }),
    patchSettings: (a, body) => req('PATCH', '/settings', body, a).then(r => { C.settings = { ...(C.settings || {}), ...body }; return r; }),
    backup: a => req('POST', '/settings/backup', null, a),
    tokens: () => req('GET', '/agent-link/tokens'),
    createToken: (a, fid, label, days) => req('POST', '/agent-link/tokens', { employee_id: emp[fid], label: label || '', days: days || 30 }, a),
    revokeToken: (a, ref) => req('DELETE', `/agent-link/tokens/${encodeURIComponent(ref)}`, null, a),
    agentTask: (a, c, text) => req('POST', `/conversations/${c.id}/agent-tasks`, { text }, a).then(r => Http.loadMessages(c).then(() => r)),
    agentTasks: c => req('GET', `/conversations/${c.id}/agent-tasks`),
    fidOf: eid => Object.keys(emp).find(k => emp[k] === eid) || null,
    _paths: { req },
  };
})();
let B = Demo;
// ── Mac Runner 상태 (서버가 아는 값만 읽어요 · 모델 호출 없음) ──────────────────
const CLI_OF = { codex: 'codex', claude: 'claude', agy: 'agy' };
const ON_MAC = /^(127\.0\.0\.1|localhost|\[::1\])$/.test(location.hostname);   // 작업실 서버가 이 Mac에 있는지
const START_TIP = ON_MAC ? 'Mac의 작업실 폴더에서 <b>start-nyang.command</b>를 더블클릭하면 켜져요.' : 'Mac에서 Runner를 켜 주세요 (docs/USER_STEPS.md의 M 단계).';
const CHAT_TIP = ON_MAC ? 'Runner를 끄고 <b>start-nyang.command</b>로 다시 켜면 채팅이 돼요.' : 'Runner에 <b>--chat</b>을 붙여 다시 켜면 채팅이 돼요.';
function macState() { const r = (C.settings || {}).runner; return !r ? 'unknown' : !r.online ? 'off' : !r.chat ? 'watch' : 'on'; }
function cliMissing(f) { const r = (C.settings || {}).runner; return !!(r && r.clis && CLI_OF[f.prov] && r.clis[CLI_OF[f.prov]] === false); }
function macWhy(f) {   // 지금 이 친구에게 보내면 Mac이 실행할 수 있는지. 안 되면 이유(HTML)
  if (C.mode !== 'live' || !CHAT_P.includes(f.prov)) return '';
  const st = macState();
  if (st === 'off') return `Mac의 Runner가 꺼져 있어서 지금은 보낼 수 없어요. ${START_TIP}`;
  if (st === 'watch') return 'Runner가 보기만 하는 상태로 켜져 있어요. ' + CHAT_TIP;
  if (st === 'on' && cliMissing(f)) return `이 Mac에서 ${esc(PROV[f.prov].name)}(<span class="mono">${CLI_OF[f.prov]}</span>)를 찾지 못했어요. 설치하고 구독 계정으로 로그인해 주세요.`;
  return '';
}
function macSync() {
  if (C.mode !== 'live') return;
  const st = macState(), r = (C.settings || {}).runner || {}, n = st === 'on' ? CHAT_P.filter(k => !(r.clis && r.clis[CLI_OF[k]] === false)).length : 0;
  $('connTxt').innerHTML = st === 'unknown' ? 'Mac <b>확인 중</b>' : st === 'off' ? 'Mac <b>꺼짐</b>' : st === 'watch' ? 'Mac <b>보기만</b>' : `AI 연결 <b>${n}</b>/3`;
  document.querySelector('#connBtn .dot').classList.toggle('ok', st === 'on');
  CHAT_P.forEach(k => { PROV[k].modeL = st === 'unknown' ? '확인 중' : st === 'off' ? 'Mac 꺼짐' : r.clis && r.clis[CLI_OF[k]] === false ? 'Mac에 설치 안 됨' : st === 'watch' ? '보기만' : '구독으로 사용 중'; });
  const f = S.drawer === 'chat' && S.chatFid && byId[S.chatFid], el = $('macNote'); if (f && el) { const w = macWhy(f); el.innerHTML = w; el.hidden = !w; }
  if (S.drawer === 'conn' && !$('drawer').hidden) openConn(true);
}
const readMac = () => Http.settings().then(() => { macSync(); renderPanel(); });
// ── 실제 프로젝트를 위쪽 선택 칸과 친구에게 맞춰요 ──────────────────────────
function syncProjects() {
  if (C.mode !== 'live' || !ST.setProjects) return;
  FR.forEach(f => { const c = D.convs.filter(x => x.fid === f.id).sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0], p = c && D.projects.find(x => x.id === c.project_id); f.project = p ? p.name : ''; });
  ST.setProjects([...new Set(D.projects.map(p => p.name))]);
}
function onLiveMsg() { clearTimeout(C.npT); C.npT = setTimeout(pollNotes, 600); }   // 알림은 서버의 알림 목록(무료 읽기)에서 받아요
function liveMotion(c) { const s = { queued: ['reading', '지시 받음'], running: ['typing', '작업 중'], waiting_approval: ['waiting', '승인 필요'], interrupted: ['idle', '중단함'], failed: ['failed', '실패 · 눌러서 이유 보기'], idle: ['happy', '작업 끝'] }[c.status]; if (s) mot(c, s[0], s[1]);
  if (['idle', 'interrupted'].includes(c.status)) setTimeout(() => { const f = fOf(c); if (f && f.el && !BUSY_ST.includes(c.status) && !f.walking) { f.forced = false; setSt(f, 'idle', '다음 지시 기다리는 중'); } }, 6000); }

// ── 캐릭터 움직임 (로컬 코드만) ──────────────────────────────────────────
function mot(c, st, b) { const f = fOf(c); if (!f || !f.el) return; f.forced = true; clearTimeout(f.timer); if (f.walking) { f.after = [st, b]; return; } setSt(f, st, b); headSync(f); }
SPOT.meetC = { x: 1.9, y: 11.3, room: 'meet' }; SPOT.meetD = { x: 4.2, y: 11.4, room: 'meet' };
FR.forEach(f => { const h = SPOT[f.home]; SPOT['near_' + f.id] = { x: Math.max(0.6, h.x - 1.1), y: h.y + 0.8, room: h.room }; });
function walkThen(f, key, st, b, cb) { if (!f.el) return cb && cb(); f.forced = true; clearTimeout(f.timer); walkTo(f, key, { st, b }, () => { setSt(f, st, b); if (f.after) { const [s2, b2] = f.after; f.after = null; setSt(f, s2, b2); } cb && cb(); }); }
function goHome(f) { if (f.target.x !== SPOT[f.home].x || f.target.y !== SPOT[f.home].y) walkThen(f, f.home, f.st, f.b); }

// ── 알림 (작업 끝 · 승인 요청 · 모델 호출 없음) ────────────────────────────
function notify(f, kind, c, text) {
  if (!f) return;
  const watching = S.drawer === 'chat' && S.chatFid === f.id && V.cur[f.id] === c.id && !$('drawer').hidden;
  N[f.id] = N[f.id] || { done: 0, ap: 0 };
  const bad = kind === 'bad'; if (bad) kind = 'done';
  if (!watching || kind === 'ap') N[f.id][kind]++;
  badge(f); renderCounts(); addEvent(f, text.replace(f.name + ': ', ''), kind === 'ap' ? 'wait' : bad ? 'bad' : 'work');
  if (!watching) toast(text + (kind === 'ap' ? ' · 우편함이나 캐릭터를 눌러 보세요.' : '.'));
  const m = MASCOT; if (m.el && !S.sleep) { clearTimeout(m.timer); setSt(m, 'notify', kind === 'ap' ? '사장님, 승인 편지 왔어요' : bad ? `사장님, ${f.name} 일이 막혔어요` : `사장님, ${f.name} 작업 끝났어요`); m.timer = setTimeout(() => { setSt(m, 'idle', null); next(m); }, 6000); }
  if (C.browserNotif && document.hidden && typeof Notification !== 'undefined' && Notification.permission === 'granted') { try { new Notification("냥's 작업실", { body: text, tag: 'nyang-' + f.id }); } catch (e) {} }
}
function clearApNotice(c) { const f = fOf(c); if (f && N[f.id]) { N[f.id].ap = Math.max(0, N[f.id].ap - 1); badge(f); renderCounts(); } }
function badge(f) {
  if (!f.el) return; let g = f.el.querySelector('.nbadge');
  if (!g) { g = document.createElementNS(NS, 'g'); g.setAttribute('class', 'nbadge'); f.el.appendChild(g); }
  const n = N[f.id] || { done: 0, ap: 0 }, ap = chatPending().filter(x => x.c.fid === f.id).length, tot = ap + n.done;
  if (!tot) { g.innerHTML = ''; return; }
  const col = ap ? '#E8892C' : '#FF7FA6', x = [...f.name].length * 6.4 + 30;   // 이름표 오른쪽 (말풍선과 겹치지 않게)
  g.setAttribute('transform', `translate(${x.toFixed(1)} 26)`);
  g.innerHTML = `<title>${ap ? `승인 요청 ${ap}건` : ''}${ap && n.done ? ' · ' : ''}${n.done ? `작업 끝 ${n.done}건` : ''}</title><rect x="-13" y="-10" width="26" height="19" rx="5" fill="#FFFFFF" stroke="${col}" stroke-width="1.6"/><path d="M-9 -6 L0 1 L9 -6" fill="none" stroke="${col}" stroke-width="1.6" stroke-linejoin="round"/><circle cx="12" cy="-10" r="7.5" fill="${col}"/><text x="12" y="-6.6" text-anchor="middle" font-size="10" font-weight="700" fill="#fff">${tot}</text>`;
}
const chatPending = () => D.convs.flatMap(c => msgs(c.id).filter(m => m.role === 'approval' && !m.data.decision && !decidedKey(c.id, m.data.approval_key) && c.status === 'waiting_approval').map(m => ({ c, m })));
function clearDone(f) { if (N[f.id]) { N[f.id].done = 0; badge(f); } }

// ── 화면 갱신 ──────────────────────────────────────────────────────────
function changed(cid, m) {
  if (S.drawer === 'chat' && !$('drawer').hidden) { const c = convOf(cid); if (c && V.cur[c.fid] === cid && S.chatFid === c.fid) { renderMsgs(c); renderComposer(c); headSync(byId[c.fid]); } }
  if (S.drawer === 'meeting' && V.meet && !$('drawer').hidden) { const mt = D.meetings.find(x => x.id === V.meet); if (mt && mt.participants.includes(cid)) renderMeetingTimeline(mt); }
  if (S.drawer === 'inbox' && !$('drawer').hidden && m && m.role === 'approval') openInbox();
}
function changedText(cid, m) { const el = document.getElementById('m-' + m.id); if (el) { const tx = el.querySelector('.tx'); if (tx) tx.innerHTML = fmt(m.text) + (m.streaming ? '<i class="caret"></i>' : ''); stick(); } else changed(cid, m); }
const fmt = t => esc(t).replace(/\n/g, '<br>');
function stick() { const box = $('msgs') || $('mtList'); if (box && box.dataset.stick !== '0') box.scrollTop = box.scrollHeight; }

// ── 친구 상세: 대화 탭 / 정보 탭 ────────────────────────────────────────
const openInfo = ST.openFriend;
ST.openFriend = function (id, keep) {
  const f = byId[id]; if (!f.prov) { openInfo(id, keep); return; }
  if ((V.tab[id] || 'chat') === 'info') { openInfo(id, keep); S.chatFid = null; const b = $('drawerBody'); b.firstElementChild.insertAdjacentHTML('afterend', tabs(f, 'info')); return; }
  if (keep && S.drawer === 'chat' && S.chatFid === id) { headSync(f); return; }
  openChat(f);
};
const od = ST.openDrawer;
ST.openDrawer = function (html, kind) { const d = $('drawer'); d.classList.toggle('chatw', ['chat', 'history', 'import', 'calls'].includes(kind)); if (kind !== 'meeting') d.classList.remove('wide'); od(html, kind); };
const tabs = (f, on) => `<div class="ftabs" role="tablist" aria-label="${esc(f.name)} 보기"><button type="button" role="tab" data-ftab="chat" data-fid="${f.id}" aria-selected="${on === 'chat'}">대화</button><button type="button" role="tab" data-ftab="info" data-fid="${f.id}" aria-selected="${on === 'info'}">정보·스킨</button></div>`;
const stLabel = { idle: '대기', queued: '보내는 중', running: '작업 중', waiting_approval: '승인 대기', interrupted: '멈춤', failed: '실패' };
const stKind = { idle: 'off', queued: 'work', running: 'work', waiting_approval: 'wait', interrupted: 'off', failed: 'bad' };
function headSync(f) { const el = $('chSt'); if (!el || S.chatFid !== f.id) return; const k = f.walking ? 'work' : STM[f.st][1]; el.className = 'st st-' + k; el.innerHTML = `<i></i>${esc(f.walking ? '이동 중' : STM[f.st][0])}${f.b ? ' · ' + esc(f.b) : ''}`; }
const convTitle = c => c.title || (msgs(c.id).find(m => m.role === 'user') || {}).text || '새 대화';
const projOf = c => D.projects.find(p => p.id === c.project_id) || { name: '—', roots: [] };
function openChat(f, convId) {
  V.tab[f.id] = 'chat'; if (convId !== undefined) V.cur[f.id] = convId;
  const p = PROV[f.prov], manual = p.mode === 'manual';
  const convs = D.convs.filter(c => c.fid === f.id).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  let cur = V.cur[f.id]; if (cur === undefined) cur = convs[0] ? convs[0].id : null; if (cur && !convOf(cur)) cur = null; V.cur[f.id] = cur;
  const c = cur ? convOf(cur) : null;
  const head = `<div class="ch-h">${portrait(f, 'cav')}<div class="ch-t"><h2>${esc(f.name)}</h2><p>${esc(p.name)} · ${esc(f.role)}</p></div></div><p class="ch-st"><span id="chSt" class="st"></span></p>${tabs(f, 'chat')}`;
  let body;
  if (manual) body = isCw(f) ? relayView(f) : f.prov === 'pickle' ? pickleView(f) : manualView(f);
  else {
    const bar = `<div class="cv-bar"><label class="vh" for="cvSel">대화 고르기</label><select id="cvSel" class="dsel">${convs.map(x => `<option value="${x.id}"${x.id === cur ? ' selected' : ''}>${esc(short(convTitle(x)))} · ${stLabel[x.status]}${x.imported ? ' · 가져옴' : ''}${x.meeting_id ? ' · 회의' : ''}</option>`).join('')}<option value=""${!cur ? ' selected' : ''}>+ 새 대화</option></select><button class="btn sm" type="button" data-go="history">기록</button><button class="btn sm" type="button" data-go="import" data-fid="${f.id}">가져오기</button></div>`;
    body = bar + (c ? convView(f, c) : newConvForm(f));
  }
  openDrawer(head + body, 'chat'); S.chatFid = f.id; headSync(f);
  if (manual) { if (B === Http) Http.markRead(C.noteSeq || 0).catch(() => {}); clearDone(f); if (isCw(f)) bindRelay(f); else if (f.prov === 'pickle') bindPickle(f); return; }
  if (B === Http && C.noteSeq) Http.markRead(C.noteSeq).catch(() => {});
  clearDone(f);
  if (c) { if (B === Http && !D.msgs[c.id]) Http.loadMessages(c).catch(showErr); renderMsgs(c); renderComposer(c); const box = $('msgs'); if (box) { box.scrollTop = box.scrollHeight; box.onscroll = () => { box.dataset.stick = box.scrollTop + box.clientHeight > box.scrollHeight - 40 ? '1' : '0'; }; } }
  const sel = $('cvSel'); if (sel) sel.onchange = () => openChat(f, sel.value || null);
  bindFirstProject(f);
}
// 프로젝트가 없을 때 친구를 누르면: 여기서 바로 만들고, 만들면 그 친구와의 대화로 이어져요
const ROOT_TIP = '<p class="sm">친구가 일할 폴더예요. Finder에서 폴더를 오른쪽 클릭한 채 <b>Option(⌥)</b> 키를 누르면 <b>경로 이름 복사</b>가 나와요.</p>';
const cleanRoot = v => normPath(String(v || '').trim().replace(/^file:\/\//, '').replace(/^(['"])(.*)\1$/, '$2').replace(/\\ /g, ' '));
const badRoot = r => !r.startsWith('/') || r === '/' || /(^|\/)\.\.(\/|$)/.test(r);
function firstProjectForm(f) {
  return `<form class="nc" id="fpForm"><h3>${esc(f.name)}와 시작하기</h3><p class="sm">친구가 일할 폴더를 한 번만 알려 주세요. 만들면 바로 대화가 열려요. 여기까지는 모델을 부르지 않아요.</p>
    <label>프로젝트 이름<input id="fpName" class="dsel" value="기본 프로젝트" autocomplete="off"></label>
    <label>작업 폴더<input id="fpRoot" class="dsel" placeholder="/Users/나/projects/내폴더" autocomplete="off" autocapitalize="off" spellcheck="false"></label>${ROOT_TIP}
    <div class="acts"><button class="btn sm primary" type="submit">만들고 대화 열기</button></div><p class="err" id="fpErr" hidden></p></form>`;
}
function bindFirstProject(f) {
  const fm = $('fpForm'); if (!fm) return;
  const bad = t => { const e = $('fpErr'); if (e) { e.hidden = false; e.textContent = t; } };
  fm.onsubmit = e => {
    e.preventDefault(); const n = $('fpName').value.trim(), r = cleanRoot($('fpRoot').value), b = fm.querySelector('button[type=submit]');
    if (!n) return bad('프로젝트 이름을 적어 주세요.');
    if (badRoot(r)) return bad('폴더는 /로 시작하는 전체 경로로 적어 주세요.');
    b.disabled = true;
    B.addProject(n, [r]).then(p => { syncProjects(); return B.createConv({ fid: f.id, project_id: p.id, work_folder: p.roots[0], mode: 'new' }); })
      .then(c => { openChat(f, c.id); const t = $('cmpIn'); if (t) t.focus(); }).catch(x => { b.disabled = false; bad(x && x.message ? x.message : '만들지 못했어요. 잠시 뒤 다시 해 주세요.'); });
  };
}
function newConvForm(f) {
  if (!D.projects.length) return firstProjectForm(f);
  const prov = PK[f.prov], op = OPTS[prov];
  const projs = D.projects, dp = projs.find(x => x.name === (V.wantProj || f.project)) || projs[0]; V.wantProj = null;
  const sess = (f.sess || []).map(s => s.ref).concat(D.convs.filter(c => c.fid === f.id && c.provider_session_ref).map(c => c.provider_session_ref)).filter((v, i, a) => v && a.indexOf(v) === i);
  return `<form class="nc" id="ncForm">
    <h3>새 대화</h3>
    <label>프로젝트<select id="ncProj" class="dsel">${projs.map(x => `<option value="${x.id}"${x === dp ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>
    <label>작업 폴더<div class="row2"><select id="ncRoot" class="dsel">${dp.roots.map(r => `<option>${esc(r)}</option>`).join('')}</select><input id="ncSub" class="dsel" placeholder="하위 폴더 (선택)" autocomplete="off"></div></label>
    <p class="sm">프로젝트에 등록한 폴더 안에서만 일해요. 폴더 등록은 <button type="button" class="lnk" data-go="history">프로젝트·기록</button>에서 해요.</p>
    <fieldset><legend>시작 방식</legend><label class="rd"><input type="radio" name="ncMode" value="new" checked> 새 세션</label><label class="rd"><input type="radio" name="ncMode" value="resume"${sess.length ? '' : ' disabled'}> 기존 세션 이어 쓰기</label>
    <select id="ncRef" class="dsel" ${sess.length ? '' : 'disabled'}>${sess.length ? sess.map(s => `<option>${esc(s)}</option>`).join('') : '<option>이어 쓸 세션이 없어요</option>'}</select></fieldset>
    ${modelPick(prov, { model: null, effort: null }, 'nc')}
    <div class="acts"><button class="btn sm primary" type="submit">대화 만들기</button><span class="sm">만들기만 해요. 모델은 부르지 않아요.</span></div>
    <p class="err" id="ncErr" hidden></p>
  </form>`;
}
function modelPick(prov, ch, px) {
  const op = OPTS[prov] || { model_select: false, effort_select: false, models: [] };
  const models = op.models || [], cur = models.find(m => m.id === ch.model);
  const allEff = [...new Set(models.flatMap(m => m.efforts || []))];
  const mSel = op.model_select && models.length ? `<select id="${px}Model" class="dsel"><option value="">계정 기본</option>${models.map(m => `<option value="${esc(m.id)}"${m.id === ch.model ? ' selected' : ''}>${esc(m.label || m.id)}</option>`).join('')}</select>` : `<select id="${px}Model" class="dsel" disabled><option>계정 기본</option></select>`;
  const eList = cur ? cur.efforts : allEff;
  const eSel = op.effort_select && eList.length ? `<select id="${px}Eff" class="dsel"><option value="">기본</option>${eList.map(e => `<option value="${e}"${e === ch.effort ? ' selected' : ''}>${EFF_L[e] || e}</option>`).join('')}</select>` : `<select id="${px}Eff" class="dsel" disabled><option>기본</option></select>`;
  return `<div class="mp"><label>모델${mSel}</label><label>추론 강도${eSel}</label></div>${op.note && (!op.model_select || !models.length) ? `<p class="sm">${esc(op.note)}</p>` : ''}`;
}
function convView(f, c) {
  const pr = projOf(c);
  return `<div class="cv-meta"><span id="cvSt" class="st st-${stKind[c.status]}"><i></i>${stLabel[c.status]}</span><span class="tagc">${esc(pr.name)}</span><span class="tagc mono" title="작업 폴더">${esc(c.work_folder)}</span><span class="tagc">${c.mode === 'resume' ? '이어 쓰기' : '새 세션'}${c.provider_session_ref ? ' · ' + esc(c.provider_session_ref) : ''}</span>${c.imported ? `<span class="tagc">가져온 대화 · ${esc(c.imported.source)}</span>` : ''}${c.meeting_id ? `<button type="button" class="tagc lnk" data-meet="${c.meeting_id}">회의실에서 보기</button>` : ''}</div>
  <details class="cv-opt"><summary>모델 · 추론 강도 <span class="sm" id="cvChoice">${esc(c.choice.model || '계정 기본')} · ${esc(c.choice.effort ? EFF_L[c.choice.effort] || c.choice.effort : '기본')}</span></summary>${modelPick(c.provider, c.choice, 'cv')}<p class="sm">바꾸기만 해요. 다음에 보낼 때부터 적용되고, 지금은 모델을 부르지 않아요.</p></details>
  <div class="msgs" id="msgs" aria-live="polite" aria-label="${esc(f.name)}와의 대화"></div>
  <div id="hoSheet"></div>
  <form class="cmp" id="cmp" autocomplete="off"></form>`;
}
function manualView(f) {
  const r = RELAY[f.prov], p = PROV[f.prov];
  return `<div class="dsec man"><h3>채팅 연동</h3>
    <p>${esc(p.name)}는 작업실에서 바로 채팅하는 공식 연동이 없어요. 대신 <b>Crosswalk 게시판</b>을 내가 직접 연결하면 글을 보내고, 상대가 확인할 때 답을 받을 수 있어요.</p>
    <p class="sm">${esc(r.fit)}</p>
    <dl class="kv"><dt>Crosswalk 키</dt><dd>설정 안 됨 · 작업실 서버에만 둬요</dd><dt>받는 board</dt><dd>설정 안 됨</dd><dt>보낼 수 있는 것</dt><dd>글만 (파일·이미지는 확인 전이라 막음)</dd><dt>상태·한도 조회</dt><dd>없음</dd><dt>연결 방법</dt><dd>${esc(r.how)}</dd></dl>
    <div class="acts" style="margin-top:10px"><button class="btn sm" type="button" disabled title="Crosswalk를 연결하고 받는 board를 정한 뒤 열려요">Crosswalk로 보내기</button><button class="btn sm" type="button" disabled title="Crosswalk를 연결한 뒤, 내가 누를 때만 확인해요">답장 확인</button></div>
    <p class="warnb">외부 서비스로 나가요. 학생 개인정보·성적·AIMON 데이터·비밀 키는 보내지 마세요.</p>
  </div>
  <div class="dsec"><h3>지금 쓸 수 있는 방법 · 브리프 복사</h3><label class="vh" for="mbGoal">업무 목표</label><textarea id="mbGoal" class="ta" rows="3" placeholder="${esc(p.name)}에게 맡길 일을 적어 주세요"></textarea><div class="acts"><button class="btn sm primary" type="button" id="mbCopy">업무 브리프 복사</button><button class="btn sm" type="button" data-go="import" data-fid="${f.id}">받은 결과 붙여 넣어 기록</button></div><p class="sm">복사해서 ${esc(p.name)}에 직접 붙여 넣어요. 작업실은 아무것도 보내지 않아요.</p></div>`;
}
const APV_L = { approve: '이번만 승인', approve_session: '이 대화에서 계속 승인', deny: '거절', expired: '작업이 끝나서 닫힌 요청' };
const APV_K = { allow_once: '이번만 승인', allow_always: '계속 승인', reject_once: '거절', reject_always: '계속 거절' };   // Antigravity가 알려 준 선택지 종류
const denies = (m, o) => o === 'deny' || /^reject/.test((m.data.option_kinds || {})[o] || '');
function renderMsgs(c) {
  const box = $('msgs'); if (!box) return;
  const list = msgs(c.id), lastTool = {};
  list.forEach(m => { if (m.role === 'tool' && m.data.item_id) lastTool[m.data.item_id] = m.id; });
  const shown = list.filter(m => !(m.role === 'tool' && m.data.item_id && lastTool[m.data.item_id] !== m.id) && !(m.role === 'approval' && m.data.decision));
  box.innerHTML = shown.length ? shown.map(m => msgHtml(c, m)).join('') : RELAY_P.includes(byId[c.fid].prov) ? relayEmpty(byId[c.fid]) : `<div class="empty"><p>아직 대화가 없어요.</p><p class="sm">아래에 지시를 적고 <b>보내기</b>를 누르면 그때 한 번만 모델을 불러요. 먼저 인사하거나 요약하지 않아요.</p></div>`;
  stick();
}
function msgHtml(c, m) {
  const t = `<time>${tm(m.created_at)}</time>`, demo = m.data && m.data.demo ? '<span class="dm">DEMO</span>' : '';
  const atts = (m.attachments || []).map(id => D.atts[id]).filter(Boolean).map(a => a.url && a.kind === 'image' ? `<img class="ath" src="${esc(a.url)}" alt="${esc(a.filename)}">` : `<span class="atc">${esc(a.filename)} · ${Math.ceil(a.size / 1024)}KB</span>`).join('');
  if (m.role === 'user') return `<div class="cm u" id="m-${m.id}"><div class="bb"><div class="tx">${fmt(m.text)}</div>${atts ? `<div class="atl">${atts}</div>` : ''}</div><div class="mt">${m.data.steer ? '추가 지시 · ' : m.data.via === 'handoff' ? '인수인계 · ' : m.data.via === 'meeting' ? '회의 · ' : ''}${m.data.imported ? '가져온 기록 · ' : '내가 보냄 · '}${t}${m.data.ticket ? ` · <span title="이 클릭에 묶인 1회용 표">표 #${esc(m.data.ticket)}</span>` : ''}</div></div>`;
  if (m.role === 'assistant') return `<div class="cm a" id="m-${m.id}"><div class="bb"><div class="tx">${fmt(m.text)}${m.streaming ? '<i class="caret"></i>' : ''}</div></div><div class="mt">${demo}${m.data.imported ? '가져온 기록 · ' : m.data.manual ? '수동 기록 · ' : ''}${t}${m.streaming || m.data.imported || m.data.manual ? '' : ` · <button type="button" class="lnk" data-ho="${m.id}" data-kind="handoff">다른 친구에게 전달</button> · <button type="button" class="lnk" data-ho="${m.id}" data-kind="review">검수 요청</button>`}</div></div>`;
  if (m.role === 'progress') return `<div class="cm card pg" id="m-${m.id}"><b>진행 계획${m.text ? ' · ' + esc(m.text) : ''}</b><ul>${(m.data.plan || []).map(s => { const st = s.status; const k = /complete/.test(st) ? 'ok' : /progress/i.test(st) ? 'now' : ''; return `<li class="${k}"><i></i>${esc(s.step || s.content || '')}</li>`; }).join('')}</ul><div class="mt">${demo}${t}</div></div>`;
  if (m.role === 'tool') { const done = m.data.phase === 'completed'; return `<div class="cm tl ${done ? 'ok' : 'now'}" id="m-${m.id}"><i></i><span>${esc(m.text || '도구')}</span><span class="sm">${done ? '끝' : '실행 중'}</span>${t}</div>`; }
  if (m.role === 'artifact') return `<div class="cm card af" id="m-${m.id}"><b>${esc(m.text || '결과물')}</b>${m.data.diff ? `<pre class="diff">${esc(m.data.diff).split('\n').map(l => `<span class="${l.startsWith('+') && !l.startsWith('+++') ? 'ad' : l.startsWith('-') && !l.startsWith('---') ? 'rm' : ''}">${l}</span>`).join('\n')}</pre>` : ''}${(m.data.files || []).map(x => `<div class="sm">${esc(x)}</div>`).join('')}<div class="mt">${demo}${t} · <button type="button" class="lnk" data-ho="${m.id}" data-kind="review">이 변경 검수 요청</button></div></div>`;
  if (m.role === 'approval') {
    const done = decidedKey(c.id, m.data.approval_key), dec = done ? msgs(c.id).find(x => x.role === 'approval' && x.data.approval_key === m.data.approval_key && x.data.decision) : null;
    const lbl = { ...APV_L, approve_session: c.provider === 'claude_code' ? '이번 작업 동안 계속 승인' : APV_L.approve_session }, kinds = m.data.option_kinds || {};
    const name = o => lbl[o] || APV_K[kinds[o]] || o, main = (m.data.options || []).find(o => o === 'approve' || kinds[o] === 'allow_once');
    return `<div class="cm card apv${done ? ' done' : ''}" id="m-${m.id}"><b>승인 요청 · ${esc(m.text)}</b>${m.data.command ? `<code>${esc(m.data.command)}</code>` : ''}${m.data.detail ? `<details class="cv-opt"><summary>바꿀 내용 보기</summary><pre class="pkg">${esc(m.data.detail)}</pre></details>` : ''}<p class="sm">작업 폴더 ${esc(c.work_folder)} 에서 하는 일이에요. 승인하면 그 결과를 이어서 처리하려고 모델을 한 번 더 불러요.</p>${done ? `<p class="sm"><b>${dec ? esc(name(dec.data.decision)) : '처리함'}</b> · ${dec ? tm(dec.created_at) : ''}</p>` : `<div class="acts">${(m.data.options || ['approve', 'deny']).map(o => `<button type="button" class="btn sm${o === main ? ' primary' : ''}" data-apv="${esc(m.data.approval_key)}" data-dec="${esc(o)}" data-cid="${c.id}">${esc(name(o))}</button>`).join('')}</div>`}<div class="mt">${t}</div></div>`;
  }
  const cost = m.data.cost_estimate_usd != null ? ` · CLI가 알려 준 추정 비용 $${m.data.cost_estimate_usd}${m.data.demo ? ' (데모)' : ''}` : '';
  if (m.data.help || m.data.message) return `<div class="cm card fail" id="m-${m.id}" role="alert"><b>${esc(m.text)}</b><p>${esc(m.data.help || m.data.message)}</p>${m.data.help && m.data.message ? `<details class="cv-opt"><summary>자세한 오류 글</summary><pre class="pkg">${esc(m.data.message)}</pre></details>` : ''}<div class="mt">${tm(m.created_at)}</div></div>`;
  return `<div class="cm sys" id="m-${m.id}"><span>${esc(m.text)}${cost} · ${tm(m.created_at)}</span></div>`;
}
function renderComposer(c) {
  if (c && RELAY_P.includes(byId[c.fid].prov)) { if (isCw(byId[c.fid])) renderRelayComposer(c, byId[c.fid]); return; }
  const el = $('cmp'); if (!el) return;
  const cs = $('cvSt'); if (cs) { cs.className = 'st st-' + stKind[c.status]; cs.innerHTML = `<i></i>${stLabel[c.status]}`; }
  const busy = ['queued', 'running', 'waiting_approval'].includes(c.status), f = byId[c.fid], canSteer = STEER_P.includes(f.prov);
  const keep = $('cmpIn') ? $('cmpIn').value : (V.note['pre_' + f.id] || ''); V.note['pre_' + f.id] = '';
  const atts = (V.atts[c.id] || []).map(id => D.atts[id]).filter(Boolean);
  el.innerHTML = `${atts.length ? `<div class="atl">${atts.map(a => `<span class="atc">${a.url && a.kind === 'image' ? `<img src="${esc(a.url)}" alt="">` : ''}${esc(a.filename)}<button type="button" data-unatt="${a.id}" aria-label="${esc(a.filename)} 빼기">×</button></span>`).join('')}</div>` : ''}
    <label class="vh" for="cmpIn">${esc(f.name)}에게 보낼 내용</label>
    <textarea id="cmpIn" rows="2" placeholder="${busy ? (canSteer ? '작업 중이에요 · 추가 지시를 적을 수 있어요' : '작업 중이에요 · 이 친구는 추가 지시를 지원하지 않아요') : `${esc(f.name)}에게 지시하기 · Enter 보내기, Shift+Enter 줄바꿈`}">${esc(keep)}</textarea>
    <div class="cmp-b">
      <label class="btn sm file-btn${busy ? ' dis' : ''}">첨부<input type="file" id="cmpFile" multiple ${busy ? 'disabled' : ''} aria-label="파일이나 이미지 첨부"></label>
      <span class="gl ${C.calls ? 'on' : 'off'}">${C.calls ? `보내기 1번 = 모델 호출 1번 · ${esc(f.name)}만` : '모델 호출 꺼짐 · 켜야 보낼 수 있어요'}</span>
      ${busy ? `${canSteer ? '<button type="button" class="btn sm" id="btnSteer">추가 지시</button>' : ''}<button type="button" class="btn sm danger" id="btnStop">중단</button>` : '<button type="submit" class="btn sm primary" id="btnSend">보내기</button>'}
    </div>
    <div class="offb" id="macNote" role="status"${macWhy(f) ? '' : ' hidden'}>${macWhy(f)}</div><div class="cmp-note" id="cmpNote">${V.note[c.id] || ''}</div>`;
  V.note[c.id] = '';
  const ta = $('cmpIn');
  ta.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); if (busy) { if (canSteer) doSteer(e, c); } else doSend(e, c); } };
  el.onsubmit = e => { e.preventDefault(); doSend(e, c); };
  const st = $('btnSteer'); if (st) st.onclick = e => doSteer(e, c);
  const sp = $('btnStop'); if (sp) sp.onclick = e => { const a = act(e, 'interrupt', c.id); if (a) B.interrupt(a, c).then(r => note(c, r.note || '멈췄어요. 큐에 남은 명령도 지웠어요.')).catch(showErr); };
  const fi = $('cmpFile'); if (fi) fi.onchange = () => addFiles(c, [...fi.files]);
}
function note(c, html) { const n = $('cmpNote'); if (n && S.chatFid === c.fid) n.innerHTML = html; else V.note[c.id] = html; }
function offNote(c) { note(c, `<div class="offb">모델 호출이 꺼져 있어서 보내지 않았어요. <button type="button" class="btn sm pink" data-callson="1">모델 호출 켜기</button> 켠 뒤 <b>보내기</b>를 한 번 더 눌러 주세요.</div>`); }
function doSend(e, c) {
  const ta = $('cmpIn'), text = ta.value.trim(); if (!text) { note(c, '보낼 내용을 적어 주세요.'); ta.focus(); return; }
  if (!C.calls) { offNote(c); return; }
  const a = act(e, 'send', c.id); if (!a) return;
  const ids = V.atts[c.id] || [];
  if (V.sending === c.id) return; V.sending = c.id;   // 두 번 눌러도 한 번만 보내요
  // 보내기 직전에 Mac이 켜져 있는지 확인해요. 꺼져 있으면 보내지 않고 글을 남겨 둬요 (표가 2분이면 만료돼요)
  (C.mode === 'live' ? readMac().catch(() => {}) : Promise.resolve()).then(() => { if (macWhy(byId[c.fid])) throw err('mac_off', '아직 보내지 않았어요. 적은 글은 그대로 뒀으니 Mac이 준비되면 다시 보내 주세요.'); return B.send(a, c, text, ids); }).finally(() => { V.sending = null; }).then(() => { const ta = $('cmpIn'); if (ta && V.cur[S.chatFid] === c.id) ta.value = ''; V.atts[c.id] = []; renderComposer(c); }).catch(x => { if (x.code === 'model_calls_off') offNote(c); else showErr(x, c); });
}
function doSteer(e, c) {
  const ta = $('cmpIn'), text = ta.value.trim(); if (!text) { note(c, '추가로 할 말을 적어 주세요.'); ta.focus(); return; }
  if (!C.calls) { offNote(c); return; }
  const a = act(e, 'steer', c.id); if (!a) return;
  B.steer(a, c, text).then(() => { ta.value = ''; }).catch(x => showErr(x, c));
}
function showErr(x, c) { const msg = esc(x && x.message ? x.message : String(x)); if (c && $('cmpNote')) note(c, `<span class="err">${msg}</span>`); else toast(x && x.message ? x.message : String(x)); }
function sha256(buf) { try { return crypto.subtle.digest('SHA-256', buf).then(h => [...new Uint8Array(h)].map(b => b.toString(16).padStart(2, '0')).join('')); } catch (e) { return Promise.resolve('—'); } }
function addFiles(c, files) {
  const list = V.atts[c.id] || (V.atts[c.id] = []);
  files.slice(0, Math.max(0, 8 - list.length)).forEach(file => {
    if (file.size > 20 * 1024 * 1024) { note(c, `<span class="err">${esc(file.name)}은(는) 20MB보다 커서 넣지 않았어요.</span>`); return; }
    const r = new FileReader();
    r.onload = () => { const url = String(r.result); const bin = atob(url.split(',')[1] || ''), u8 = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      Promise.resolve(sha256(u8.buffer)).catch(() => '—').then(h => B.attach(file, url, h)).then(a => { list.push(a.id); renderComposer(c); }).catch(x => showErr(x, c)); };
    r.readAsDataURL(file);
  });
}

// ── 인수인계 · 검수 요청 ────────────────────────────────────────────────
function hoSheet(c, msgId, kind) {
  const f = byId[c.fid], others = FR.filter(x => CHAT_P.includes(x.prov) && x.id !== f.id);
  const recent = msgs(c.id).filter(m => ['assistant', 'artifact', 'user'].includes(m.role)).slice(-6);
  V.ho = { cid: c.id, kind, ids: [msgId] };
  $('hoSheet').innerHTML = `<div class="sheet"><div class="sh-h"><b>${kind === 'review' ? '검수 요청' : '다른 친구에게 전달'}</b><button type="button" class="icon-btn ghost" data-hoclose="1" aria-label="닫기">×</button></div>
    <div class="seg"><label class="rd"><input type="radio" name="hoKind" value="handoff"${kind !== 'review' ? ' checked' : ''}> 인수인계</label><label class="rd"><input type="radio" name="hoKind" value="review"${kind === 'review' ? ' checked' : ''}> 검수 요청</label></div>
    <label>받는 친구<select id="hoTo" class="dsel">${others.map(x => `<option value="${x.id}">${esc(x.name)} · ${PROV[x.prov].name}</option>`).join('')}</select></label>
    <label>목표<input id="hoGoal" class="dsel" placeholder="예: 바뀐 출석 버튼 코드 검수" autocomplete="off"></label>
    <label>메모 (선택)<input id="hoNote" class="dsel" autocomplete="off"></label>
    <fieldset><legend>함께 보낼 메시지</legend>${recent.map(m => `<label class="ck"><input type="checkbox" data-hoid="${m.id}"${m.id === msgId ? ' checked' : ''}> #${m.seq} ${esc({ user: '내 지시', assistant: '답', artifact: '결과물' }[m.role])} · ${esc(short(m.text))}</label>`).join('')}</fieldset>
    <div class="acts"><button type="button" class="btn sm" id="hoDraft">미리 보기 만들기</button><span class="sm">미리 보기는 모델을 부르지 않아요.</span></div>
    <div id="hoPrev"></div></div>`;
  $('hoSheet').scrollIntoView({ block: 'nearest' });
}
function hoPickTarget(c, toFid) {   // 받는 친구의 같은 프로젝트 대화 중 쉬고 있는 것, 없으면 새로 만들어요 (무료)
  const ex = D.convs.filter(x => x.fid === toFid && x.project_id === c.project_id && !x.meeting_id && !['queued', 'running', 'waiting_approval'].includes(x.status)).sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0];
  if (ex) return Promise.resolve(ex);
  const pr = projOf(c), folder = inRoots(pr, c.work_folder) ? c.work_folder : pr.roots[0];
  return B.createConv({ fid: toFid, project_id: c.project_id, work_folder: folder, mode: 'new', title: '받은 일' });
}
function hoDraft(c) {
  const kind = (document.querySelector('[name=hoKind]:checked') || {}).value || 'handoff', toFid = $('hoTo').value, goal = $('hoGoal').value.trim();
  const ids = [...document.querySelectorAll('[data-hoid]:checked')].map(x => x.dataset.hoid);
  if (!goal) { $('hoPrev').innerHTML = '<p class="err">목표를 적어 주세요.</p>'; $('hoGoal').focus(); return; }
  hoPickTarget(c, toFid).then(to => B.draftHandoff({ kind, from: c.id, to: to.id, goal, note: $('hoNote').value.trim(), ids })).then(h => {
    V.ho.h = h.id;
    $('hoPrev').innerHTML = `<pre class="pkg">${esc(h.package_text)}</pre><div class="acts"><button type="button" class="btn sm primary" id="hoSend">${esc(byId[toFid].name)}에게 보내기 · 모델 호출 1번</button><button type="button" class="btn sm" data-hoclose="1">취소</button></div><p class="sm">보내면 ${esc(byId[c.fid].name)}이(가) 서류를 들고 ${esc(byId[toFid].name)}에게 걸어가요. 답은 ${esc(byId[toFid].name)}와의 대화에 쌓여요.</p>`;
  }).catch(x => { $('hoPrev').innerHTML = `<p class="err">${esc(x.message)}</p>`; });
}
function hoSend(e, c) {
  const h = D.handoffs.find(x => x.id === V.ho.h); if (!h) return;
  if (!C.calls) { $('hoPrev').insertAdjacentHTML('beforeend', '<div class="offb">모델 호출이 꺼져 있어서 보내지 않았어요. <button type="button" class="btn sm pink" data-callson="1">모델 호출 켜기</button></div>'); return; }
  const a = act(e, 'handoff_send', h.to_conversation_id); if (!a) return;
  const from = byId[c.fid], to = fOf(convOf(h.to_conversation_id));
  B.sendHandoff(a, h).then(() => {
    $('hoSheet').innerHTML = `<p class="okb">${esc(to.name)}에게 ${h.kind === 'review' ? '검수 요청을' : '인수인계를'} 보냈어요. <button type="button" class="lnk" data-openconv="${h.to_conversation_id}">${esc(to.name)}와의 대화 보기</button></p>`;
    addEvent(from, `${to.name}에게 ${h.kind === 'review' ? '검수 요청' : '인수인계'} 보냄`, 'work');
    walkThen(from, 'near_' + to.id, 'handoff', `${to.name}에게 서류 전달`, () => setTimeout(() => goHome(from), 1800 * SPEED));
  }).catch(x => { $('hoPrev').insertAdjacentHTML('beforeend', `<p class="err">${esc(x.message)}</p>`); });
}

// ── 회의실 ─────────────────────────────────────────────────────────────
function openMeeting(id) {
  if (!D.projects.length) { firstProject(); toast('회의를 만들려면 프로젝트가 먼저 있어야 해요.'); return; }
  V.meet = id || null; const mt = id ? D.meetings.find(x => x.id === id) : null;
  const pj = D.projects.find(p => p.name === S.proj) || D.projects[0];
  const list = D.meetings.slice().sort((a, b) => b.created_at.localeCompare(a.created_at));
  const left = `<div class="mt-list"><button type="button" class="btn sm${!mt ? ' pink' : ''}" data-meetnew="1">+ 새 회의</button>${list.map(m => `<button type="button" class="mt-i${mt && mt.id === m.id ? ' on' : ''}" data-meet="${m.id}"><b>${esc(m.topic)}</b><span class="sm">${esc((D.projects.find(p => p.id === m.project_id) || {}).name || '')} · ${m.participants.map(id => fOf(convOf(id)) ? fOf(convOf(id)).name : '?').join('·')}</span></button>`).join('')}</div>`;
  let right;
  if (!mt) right = `<form id="mtForm" class="nc"><h3>새 회의</h3><label>프로젝트<select id="mtProj" class="dsel">${D.projects.map(p => `<option value="${p.id}"${p === pj ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select></label><label>주제<input id="mtTopic" class="dsel" placeholder="예: 출석 기능 설계 확인" autocomplete="off"></label>
    <fieldset><legend>참여할 친구 (2~${MAX_MEET}명)</legend>${FR.map(f => { const ok = CHAT_P.includes(f.prov); return `<label class="ck${ok ? '' : ' dis'}"><input type="checkbox" data-mtf="${f.id}"${ok ? '' : ' disabled'}> ${esc(f.name)} · ${PROV[f.prov].name}${ok ? '' : ' · Crosswalk 연결 전이라 못 들어와요'}</label>`; }).join('')}</fieldset>
    <div class="acts"><button type="submit" class="btn sm primary">회의 만들기</button><span class="sm">만들기만 해요. 아무도 자동으로 말하지 않아요.</span></div><p class="err" id="mtErr" hidden></p></form>`;
  else {
    const parts = mt.participants.map(convOf).filter(Boolean);
    right = `<div class="mt-h"><h3>${esc(mt.topic)}</h3><p class="sm">${esc((D.projects.find(p => p.id === mt.project_id) || {}).name || '')} · 참여 ${parts.map(c => esc(fOf(c).name)).join(', ')} · ${dt(mt.created_at)}</p><button type="button" class="btn sm" data-gather="${mt.id}">회의실로 모이기</button></div>
      <div class="msgs mtl" id="mtList" aria-live="polite"></div>
      <form class="cmp" id="mtCmp"><label class="vh" for="mtIn">회의에 보낼 말</label><textarea id="mtIn" rows="2" placeholder="회의에 할 말 · 받는 친구를 직접 골라요"></textarea>
      <div class="cmp-b"><span class="sm">받는 친구</span>${parts.map(c => `<label class="ck in"><input type="checkbox" data-mto="${c.id}"> ${esc(fOf(c).name)}</label>`).join('')}<span class="gl ${C.calls ? 'on' : 'off'}" id="mtGl"></span><button type="submit" class="btn sm primary" id="mtSend">보내기</button></div><div class="cmp-note" id="mtNote"></div></form>`;
  }
  openDrawer(`<h2 class="inbox-h">회의실</h2><p class="sm">내가 고른 친구에게만, 내가 보낼 때만 말이 가요. 한 친구의 답을 다른 친구에게 넘기는 것도 내가 눌러야 해요.</p><div class="mt-wrap">${left}<div class="mt-r">${right}</div></div>`, 'meeting');
  $('drawer').classList.add('wide');
  if (mt) { renderMeetingTimeline(mt); mtGl(mt); document.querySelectorAll('[data-mto]').forEach(x => x.onchange = () => mtGl(mt)); $('mtCmp').onsubmit = e => { e.preventDefault(); meetSend(e, mt); }; $('mtIn').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); meetSend(e, mt); } }; }
  else $('mtForm').onsubmit = e => { e.preventDefault(); meetCreate(); };
}
function mtGl(mt) { const n = document.querySelectorAll('[data-mto]:checked').length, el = $('mtGl'); if (el) { el.className = 'gl ' + (C.calls ? 'on' : 'off'); el.textContent = !C.calls ? '모델 호출 꺼짐' : n ? `모델 호출 ${n}번 · 고른 친구만` : '받는 친구를 골라 주세요'; } }
function renderMeetingTimeline(mt) {
  const box = $('mtList'); if (!box) return;
  const all = mt.participants.flatMap(id => msgs(id).map(m => ({ m, c: convOf(id) }))).filter(x => ['user', 'assistant', 'system'].includes(x.m.role) && x.m.created_at >= mt.created_at).sort((a, b) => a.m.created_at.localeCompare(b.m.created_at));
  const seen = new Set();
  box.innerHTML = all.length ? all.filter(x => { if (x.m.role !== 'user') return true; const k = x.m.text; if (seen.has(k)) return false; seen.add(k); return true; }).map(({ m, c }) => {
    const f = fOf(c);
    if (m.role === 'user') { const to = all.filter(y => y.m.role === 'user' && y.m.text === m.text).map(y => fOf(y.c).name); return `<div class="cm u"><div class="bb"><div class="tx">${fmt(m.text.replace(/^\[회의: [^\]]*\]\n/, ''))}</div></div><div class="mt">받는 친구 ${esc(to.join(', '))} · ${tm(m.created_at)}</div></div>`; }
    if (m.role === 'system') return `<div class="cm sys"><span>${esc(f.name)} · ${esc(m.text)} · ${tm(m.created_at)}</span></div>`;
    return `<div class="cm a who" id="m-${m.id}">${portrait(f, 'mav')}<div><div class="bb"><b class="nm">${esc(f.name)}</b><div class="tx">${fmt(m.text)}${m.streaming ? '<i class="caret"></i>' : ''}</div></div><div class="mt">${m.data.demo ? '<span class="dm">DEMO</span>' : ''}${tm(m.created_at)}${m.streaming ? '' : ` · <button type="button" class="lnk" data-relay="${m.id}">이 답을 다른 친구에게 전달</button>`}</div><div class="rl" id="rl-${m.id}"></div></div></div>`;
  }).join('') : '<div class="empty"><p>아직 아무도 말하지 않았어요.</p><p class="sm">회의를 만들어도 자동으로 인사하거나 회의를 시작하지 않아요. 아래에 할 말을 적고 받는 친구를 골라 보내세요.</p></div>';
  box.scrollTop = box.scrollHeight;
}
function meetCreate() {
  const pid = $('mtProj').value, topic = $('mtTopic').value.trim(), fids = [...document.querySelectorAll('[data-mtf]:checked')].map(x => x.dataset.mtf), e = $('mtErr');
  const fail = t => { e.hidden = false; e.textContent = t; };
  if (!topic) return fail('주제를 적어 주세요.');
  if (fids.length < 2 || fids.length > MAX_MEET) return fail(`참여할 친구를 2~${MAX_MEET}명 골라 주세요.`);
  const pr = D.projects.find(p => p.id === pid);
  Promise.all(fids.map(fid => B.createConv({ fid, project_id: pid, work_folder: pr.roots[0], mode: 'new', title: '회의: ' + topic })))
    .then(cs => B.createMeeting(pid, topic, cs.map(c => c.id))).then(mt => { gather(mt); openMeeting(mt.id); addEvent(null, `회의 '${topic}' 만듦 · 참여 ${fids.map(id => byId[id].name).join(', ')}`, 'info'); }).catch(x => fail(x.message));
}
function gather(mt) { mt.participants.map(convOf).map(fOf).filter(Boolean).forEach((f, i) => walkThen(f, ['meetA', 'meetB', 'meetC', 'meetD'][i], 'meeting', '회의실 · ' + mt.topic)); }
function meetSend(e, mt) {
  const text = $('mtIn').value.trim(), to = [...document.querySelectorAll('[data-mto]:checked')].map(x => x.dataset.mto), n = $('mtNote');
  if (!text) { n.textContent = '할 말을 적어 주세요.'; return; }
  if (!to.length) { n.textContent = '받는 친구를 골라 주세요. 고른 친구에게만 보내요.'; return; }
  if (!C.calls) { n.innerHTML = '<div class="offb">모델 호출이 꺼져 있어서 보내지 않았어요. <button type="button" class="btn sm pink" data-callson="1">모델 호출 켜기</button></div>'; return; }
  const a = act(e, 'meeting_send'); if (!a) return;
  B.meetingSend(a, mt, text, to).then(() => { $('mtIn').value = ''; n.textContent = ''; }).catch(x => { n.innerHTML = `<span class="err">${esc(x.message)}</span>`; });
}
function relaySheet(mt, msgId) {
  const src = Object.values(D.msgs).flat().find(m => m.id === msgId), from = convOf(src.conversation_id);
  const box = $('rl-' + msgId); if (!box) return;
  box.innerHTML = `<div class="sheet sm-sheet">${mt.participants.filter(id => id !== from.id).map(id => `<label class="ck in"><input type="checkbox" data-rlto="${id}"> ${esc(fOf(convOf(id)).name)}</label>`).join('')}<input class="dsel" id="rlNote-${msgId}" placeholder="한마디 (선택)" autocomplete="off"><button type="button" class="btn sm primary" data-rlsend="${msgId}">전달 · 고른 친구만</button></div>`;
}
function relaySend(e, mt, msgId) {
  const box = $('rl-' + msgId), to = [...box.querySelectorAll('[data-rlto]:checked')].map(x => x.dataset.rlto);
  if (!to.length) { box.insertAdjacentHTML('beforeend', '<p class="err">받는 친구를 골라 주세요.</p>'); return; }
  if (!C.calls) { box.insertAdjacentHTML('beforeend', '<div class="offb">모델 호출이 꺼져 있어요. <button type="button" class="btn sm pink" data-callson="1">모델 호출 켜기</button></div>'); return; }
  const a = act(e, 'meeting_relay'); if (!a) return;
  B.meetingRelay(a, mt, msgId, to, $('rlNote-' + msgId).value.trim()).then(() => { box.innerHTML = '<p class="okb">전달했어요.</p>'; }).catch(x => box.insertAdjacentHTML('beforeend', `<p class="err">${esc(x.message)}</p>`));
}

// ── 모델 호출 켜기·끄기 · 비상 정지 · 동작 기록 · 알림 · 작업실 서버 ────────────────────
function syncTop() {
  const b = $('mcBtn'); if (!b) return;
  b.classList.toggle('on', C.calls); $('mcTxt').innerHTML = C.calls ? `모델 호출 켜짐 <b>${modelCallsToday()}</b>` : '모델 호출 꺼짐';
  b.setAttribute('aria-label', C.calls ? `모델 호출 켜짐, 오늘 ${modelCallsToday()}번. 눌러서 설정 보기` : '모델 호출 꺼짐. 눌러서 설정 보기');
}
function setCalls(e, on) {
  const a = act(e, 'settings'); if (!a) return Promise.resolve();
  return B.setCalls(a, on).then(() => { syncTop(); addEvent(null, on ? '모델 호출 켬 · 내가 보낼 때만 불러요' : '모델 호출 끔', 'info'); toast(on ? '모델 호출을 켰어요. 내가 보내기를 누를 때만 불러요.' : '모델 호출을 껐어요.'); refreshOpen(); }).catch(showErr);
}
function estop(e) {
  const a = act(e, 'interrupt'); if (!a) return;
  B.estop(a).then(r => { syncTop(); addEvent(null, `비상 정지 · 진행 중이던 대화 ${r.stopped != null ? r.stopped : ''}개 멈춤 · 모델 호출 끔`, 'bad'); toast(`비상 정지했어요. 진행 중이던 대화 ${r.stopped != null ? r.stopped + '개를' : '를'} 멈추고 모델 호출을 껐어요.`); refreshOpen(); }).catch(showErr);
}
function refreshOpen() {
  if ($('drawer').hidden) return;
  if (S.drawer === 'chat' && S.chatFid) { const c = convOf(V.cur[S.chatFid]); if (c) renderComposer(c); }
  else if (S.drawer === 'calls') openCalls(true);
  else if (S.drawer === 'meeting' && V.meet) mtGl(D.meetings.find(x => x.id === V.meet));
}
function openCalls(keep) {
  const sc = $('drawer').scrollTop, used = C.ledger.slice(0, 30);
  const html = `<h2 class="inbox-h">모델 호출</h2>
  <div class="mc-card ${C.calls ? 'on' : ''}"><div><b>${C.calls ? '켜짐' : '꺼짐'}</b><p class="sm">${C.calls ? '내가 보내기·승인·전달을 누를 때만 모델을 불러요.' : '지금은 어떤 동작도 모델을 부르지 않아요. 대화 만들기, 기록 보기, 캐릭터 움직임은 그대로 돼요.'}</p></div><button type="button" class="sw" role="switch" aria-checked="${C.calls}" id="mcSw"><i></i><span class="vh">모델 호출</span></button></div>
  <div class="acts" style="margin-top:10px"><button type="button" class="btn sm danger" id="mcStop">비상 정지</button><span class="sm">진행 중인 모든 대화를 멈추고 모델 호출을 꺼요.</span></div>
  <div class="dsec"><h3>오늘</h3><dl class="kv"><dt>모델 호출</dt><dd><b>${modelCallsToday()}번</b> · ${C.mode === 'live' ? '이 화면에서 ' : '전부 '}내가 누른 동작</dd><dt>자동 호출</dt><dd><b>0번</b> · 자동 인사·회의·요약·테스트 프롬프트 코드 없음</dd><dt>저장</dt><dd>${C.mode === 'demo' ? (kv.ok ? `이 브라우저에 영구 저장${C.saved ? ' · ' + hm(C.saved) : ''}${C.saveErr ? ' · 저장 실패' : ''}` : '이 화면에서는 저장소를 쓸 수 없어요') : '작업실 서버'}</dd></dl></div>
  <div class="dsec"><h3>지시 위조 방지</h3><ul class="evs"><li>보내기·추가 지시·승인 답·회의·전달은 사람이 직접 누른 클릭이나 Enter에서만 1회용 동작 id를 만들어요.</li><li>서버는 그 id로만 동작 기록을 만들고, 모델을 부르는 명령마다 서명된 1회용 표(2분 만료·내용 해시)를 붙여요.</li><li>Mac 실행기가 표를 다시 검사해요. 서명·만료·사용 이력·내용 중 하나라도 어긋나면 실행하지 않아요.</li><li>답이 와도 다음 지시를 스스로 보내는 코드가 없어요.</li></ul></div>
  <div class="dsec"><h3>최근 내 동작 ${used.length}개</h3>${used.length ? `<ul class="evs ledger">${used.map(a => `<li><time>${tm(a.created_at)}</time><b>${esc(KIND_L[a.kind] || a.kind)}</b>${a.conversation_id && convOf(a.conversation_id) ? ' · ' + esc(fOf(convOf(a.conversation_id)).name) : ''}${a.ticket ? ` · 표 #${esc(a.ticket)}` : ''} · ${a.model ? (a.ticket ? '모델 호출' : a.used ? '모델 호출' : '보내지 않음') : '모델 안 부름'}</li>`).join('')}</ul>` : '<p class="sm">아직 없어요.</p>'}</div>
  <div class="dsec"><h3>알림</h3><label class="ck"><input type="checkbox" id="bnSw"${C.browserNotif ? ' checked' : ''}> 다른 창을 보고 있을 때 브라우저 알림 받기</label><p class="sm">작업 끝·승인 요청이 오면 캐릭터 위에 편지가 뜨고 머랭이 알려 줘요. 알림은 이 화면 코드로만 처리해서 모델을 부르지 않아요.</p></div>
  <div class="dsec"><h3>작업실 서버 · Mac Runner</h3><dl class="kv"><dt>모드</dt><dd>${C.mode === 'live' ? '라이브 · 내 작업실' : '데모 · 가짜 실행기 (실제 모델 없음)'}</dd><dt>작업실 서버</dt><dd>${C.mode === 'live' ? esc(location.origin) : 'claude.ai 시안이라 작업실 서버에 닿지 않아요'}</dd><dt>휴대폰</dt><dd>같은 주소로 열고 한 번 연결하면 휴대폰에서도 지시·업무 배정을 할 수 있어요.</dd><dt>Mac Runner</dt><dd>Codex·Claude Code·Antigravity 실행과 상태 확인만 해요. 켜져 있어도 내가 보낸 것만 실행해요. Mac이 잠들거나 Runner가 꺼지면 위쪽에 <b>Mac 꺼짐</b>이라고 보여요.</dd></dl>
  ${LIVE_OK ? `<div class="acts" style="margin-top:8px"><button type="button" class="btn sm" id="modeSw">${C.mode === 'live' ? '데모로 바꾸기' : '라이브로 바꾸기'}</button></div>` : '<p class="sm">냥핸드 서버에 올린 작업실 주소로 열면 라이브로 움직여요.</p>'}</div>`;
  openDrawer(html, 'calls'); if (keep) $('drawer').scrollTop = sc;
  $('mcSw').onclick = e => setCalls(e, !C.calls); $('mcStop').onclick = estop;
  $('bnSw').onchange = e => {
    if (!e.target.checked) { C.browserNotif = false; store.set('chat.bnotif', false); return; }
    if (typeof Notification === 'undefined') { e.target.checked = false; toast('이 브라우저는 알림을 지원하지 않아요.'); return; }
    Notification.requestPermission().then(p => { C.browserNotif = p === 'granted'; store.set('chat.bnotif', C.browserNotif); e.target.checked = C.browserNotif; if (!C.browserNotif) toast('브라우저에서 알림을 허용하지 않았어요.'); });
  };
  const ms = $('modeSw'); if (ms) ms.onclick = () => { store.set('chat.mode', C.mode === 'live' ? 'demo' : 'live'); location.reload(); };
}

// ── 프로젝트 · 기록 ─────────────────────────────────────────────────────
function firstProject() {
  openDrawer(`<h2 class="inbox-h">프로젝트 · 기록</h2><div class="dsec"><h3>첫 프로젝트 만들기</h3><p class="sm">아직 프로젝트가 없어요. 친구에게 일을 보내거나 대화를 가져오려면 먼저 하나 만들어 주세요. 만들기만 하고 AI는 부르지 않아요.</p>
    <form id="projForm" class="nc"><label>이름<input id="pjName" class="dsel" value="기본 프로젝트" autocomplete="off"></label><label>작업 폴더 (Mac Runner가 쓰는 전체 경로)<input id="pjRoot" class="dsel" placeholder="/Users/나/projects/aimon" autocomplete="off" autocapitalize="off"></label>${ROOT_TIP}<div class="acts"><button class="btn sm primary" type="submit">만들기</button></div><p class="err" id="pjErr" hidden></p></form></div>`, 'history');
  const pjErr = t => { const e = $('pjErr'); e.hidden = false; e.textContent = t; };
  $('projForm').onsubmit = e => { e.preventDefault(); const n = $('pjName').value.trim(), r = cleanRoot($('pjRoot').value); if (!n || badRoot(r)) { pjErr('이름과 /로 시작하는 폴더 전체 경로를 적어 주세요.'); return; } const b = e.target.querySelector('button[type=submit]'); b.disabled = true; B.addProject(n, [r]).then(p => { syncProjects(); toast(`'${p.name}' 프로젝트를 만들었어요.`); openHistory(p.id); }).catch(x => { b.disabled = false; pjErr(x && x.message ? x.message : '만들지 못했어요. 잠시 뒤 다시 해 주세요.'); }); };
}
function openHistory(pid) {
  const pj = D.projects.find(p => p.id === (pid || V.histProj)) || D.projects.find(p => p.name === S.proj) || D.projects[0]; V.histProj = pj && pj.id;
  if (!pj) { firstProject(); return; }
  const render = h => {
    const convs = h ? h.conversations.map(x => ({ ...x.conversation, fid: (D.convs.find(c => c.id === x.conversation.id) || {}).fid, n: x.message_count, runs: x.runs.length })) : D.convs.filter(c => c.project_id === pj.id).map(c => ({ ...c, n: msgs(c.id).length, runs: D.runs.filter(r => r.conversation_id === c.id).length })).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
    const mts = h ? h.meetings : D.meetings.filter(m => m.project_id === pj.id), hos = h ? h.handoffs : D.handoffs.filter(x => x.project_id === pj.id);
    const imps = convs.filter(c => c.imported);
    const html = `<h2 class="inbox-h">프로젝트 · 기록</h2>
    <div class="cv-bar"><label class="vh" for="hpSel">프로젝트</label><select id="hpSel" class="dsel">${D.projects.map(p => `<option value="${p.id}"${p === pj ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select></div>
    <div class="dsec"><h3>작업 폴더</h3><ul class="evs">${pj.roots.map(r => `<li class="mono">${esc(r)}</li>`).join('')}</ul>
      <form id="rootForm" class="row2"><label class="vh" for="rootIn">폴더 추가</label><input id="rootIn" class="dsel" placeholder="/Users/나/projects/새폴더" autocomplete="off"><button class="btn sm" type="submit">폴더 추가</button></form>
      <details class="cv-opt"><summary>새 프로젝트</summary><form id="projForm" class="row2"><input id="pjName" class="dsel" placeholder="이름" autocomplete="off"><input id="pjRoot" class="dsel" placeholder="작업 폴더 경로" autocomplete="off"><button class="btn sm" type="submit">만들기</button></form></details><p class="err" id="pjErr" hidden></p></div>
    <div class="dsec"><h3>대화 ${convs.length}개</h3>${convs.length ? `<ul class="hl">${convs.map(c => `<li><button type="button" data-openconv="${c.id}">${c.fid ? portrait(byId[c.fid], 'mav') : ''}<span><b>${esc(c.fid ? byId[c.fid].name : '?')} · ${esc(short(convTitle(c)))}</b><span class="sm">${stLabel[c.status] || c.status} · 메시지 ${c.n} · 실행 ${c.runs}${c.imported ? ' · 가져옴' : ''}${c.meeting_id ? ' · 회의' : ''} · ${dt(c.updated_at)}</span></span></button><button type="button" class="lnk del" data-delconv="${c.id}">지우기</button></li>`).join('')}</ul>` : '<p class="sm">아직 없어요.</p>'}</div>
    <div class="dsec"><h3>회의 ${mts.length}개</h3>${mts.length ? `<ul class="hl">${mts.map(m => `<li><button type="button" data-meet="${m.id}"><span><b>${esc(m.topic)}</b><span class="sm">참여 ${m.participants.length}명 · ${dt(m.created_at)}</span></span></button></li>`).join('')}</ul>` : '<p class="sm">아직 없어요.</p>'}</div>
    <div class="dsec"><h3>인수인계 · 검수 ${hos.length}개</h3>${hos.length ? `<ul class="evs">${hos.map(x => { const a = convOf(x.from_conversation_id), b = convOf(x.to_conversation_id); return `<li><b>${x.kind === 'review' ? '검수' : '인수인계'}</b> · ${esc(a && fOf(a) ? fOf(a).name : '?')} → ${esc(b && fOf(b) ? fOf(b).name : '?')} · ${esc(x.goal)} · ${{ draft: '초안', sent: '보냄', replied: '답 옴' }[x.status]} · ${dt(x.created_at)}</li>`; }).join('')}</ul>` : '<p class="sm">아직 없어요.</p>'}</div>
    <div class="dsec"><h3>가져온 대화 ${imps.length}개</h3><div class="acts"><button type="button" class="btn sm" data-go="import">기존 AI 대화 가져오기</button></div></div>
    <div class="dsec"><h3>저장</h3><p class="sm">${C.mode === 'live' ? `작업실 서버(SQLite)에 대화·메시지·첨부 해시·동작 기록을 영구 저장해요${C.settings && C.settings.last_backup_at ? ' · 마지막 백업 ' + dt(C.settings.last_backup_at) : ''}. 화면은 서버에서 읽어 와요.` : kv.ok ? `데모 기록은 이 브라우저(IndexedDB)에 영구 저장돼요. 새로고침해도 남아요.${C.saved ? ' 마지막 저장 ' + hm(C.saved) + '.' : ''}` : '이 화면에서는 저장소를 쓸 수 없어 기록이 창을 닫으면 사라져요.'}</p>
      <div class="acts"><button type="button" class="btn sm" id="hExp">이 프로젝트 기록 내보내기</button>${C.mode === 'demo' ? '<button type="button" class="btn sm" id="hDel">이 프로젝트 기록 지우기</button>' : ''}</div><div id="hOut"></div></div>`;
    openDrawer(html, 'history');
    $('hpSel').onchange = e => openHistory(e.target.value);
    $('rootForm').onsubmit = e => { e.preventDefault(); const v = cleanRoot($('rootIn').value); if (badRoot(v)) { pjErr('폴더는 /로 시작하는 전체 경로로 적어 주세요.'); return; } B.addRoot(pj, v).then(() => openHistory(pj.id)).catch(x => pjErr(x.message)); };
    $('projForm').onsubmit = e => { e.preventDefault(); const n = $('pjName').value.trim(), r = cleanRoot($('pjRoot').value); if (!n || badRoot(r)) { pjErr('이름과 /로 시작하는 폴더 경로를 적어 주세요.'); return; } B.addProject(n, [r]).then(p => { syncProjects(); openHistory(p.id); }).catch(x => pjErr(x.message)); };
    if (B === Http) $('hExp').onclick = () => Http.exportProject(pj.id).then(out => { $('hOut').innerHTML = `<textarea class="sp-out" readonly aria-label="내보낸 기록 JSON">${esc(JSON.stringify(out, null, 1))}</textarea>`; }).catch(showErr);
    else $('hExp').onclick = () => { const ids = convs.map(c => c.id); const out = { format: 'nyang-history/1', exported_at: iso(), project: pj, conversations: D.convs.filter(c => ids.includes(c.id)), messages: Object.fromEntries(ids.map(id => [id, msgs(id)])), meetings: mts, handoffs: hos, note: C.mode === 'demo' ? 'DEMO 기록 · 실제 모델이 만든 글이 아니에요' : '' }; $('hOut').innerHTML = `<textarea class="sp-out" readonly aria-label="내보낸 기록 JSON">${esc(JSON.stringify(out, null, 1))}</textarea><p class="sm">복사해서 .json으로 저장해 두면 돼요. 첨부 파일 내용은 넣지 않아요(이름·크기·해시만).</p>`; };
    const hd = $('hDel'); if (hd) hd.onclick = () => { if (hd.dataset.sure !== '1') { hd.dataset.sure = '1'; hd.textContent = '한 번 더 누르면 지워요'; hd.classList.add('danger'); return; } B.clearProject(pj.id).then(r => { toast(`대화 ${r.removed}개 기록을 지웠어요.`); openHistory(pj.id); }); };
  };
  const pjErr = t => { const e = $('pjErr'); e.hidden = false; e.textContent = t; };
  if (B === Http) Http.history(pj.id).then(render).catch(x => { render(null); showErr(x); }); else render(null);
}

// ── 기존 AI 대화 가져오기 (읽기만 · 모델 호출 없음) ───────────────────────────
function openImport(fid) {
  if (!D.projects.length && C.mode === 'live') { firstProject(); toast('대화를 가져오려면 프로젝트가 먼저 있어야 해요.'); return; }
  const f = byId[fid] || byId[V.impF] || FR[0]; V.impF = f.id;
  const p = PROV[f.prov], prov = f.prov, pj = D.projects.find(x => x.name === f.project) || D.projects[0];
  const known = prov === 'codex' ? (C.mode === 'demo' ? (byId.chii.sess || []).map(s => s.ref).concat(REAL.sess.map(s => s.ref || s.id)).filter(Boolean) : []) : [];
  let src;
  if (C.mode === 'live') src = liveImportSrc(f);
  else if (prov === 'codex') src = `<div class="dsec"><h3>Mac에 있는 Codex 세션</h3>${C.mode === 'demo' ? `<p class="sm">데모 목록이에요. 실제로는 Mac의 Runner가 무료 읽기(thread/list)로 가져와요.</p><ul class="hl">${[...new Set(known)].map(r => `<li><button type="button" data-impref="${esc(r)}"><span><b class="mono">${esc(r)}</b><span class="sm">이어 쓰기 대화로 연결 · 예전 내용은 Mac 연결 후 읽어 와요</span></span></button></li>`).join('')}</ul>` : '<p class="sm">세션 목록 읽기는 계약에 추가되면 여기에 떠요. 지금은 아래 파일 가져오기를 써 주세요.</p>'}</div>
    <div class="dsec"><h3>세션 파일로 가져오기</h3><p class="sm">Mac의 <span class="mono">~/.codex/sessions/…/rollout-*.jsonl</span> 파일을 고르면 이 화면에서만 읽어 대화로 보여 줘요.</p>${fileIn()}</div>`;
  else if (prov === 'claude') src = `<div class="dsec"><h3>Claude Code 세션 파일</h3><p class="sm">Mac의 <span class="mono">~/.claude/projects/&lt;폴더&gt;/&lt;세션&gt;.jsonl</span> 파일을 고르면 이 화면에서만 읽어요. 세션 id를 찾으면 그 세션을 이어 쓰는 대화로 만들어요.</p>${fileIn()}</div>`;
  else if (prov === 'agy') src = `<div class="dsec"><h3>Antigravity</h3><p class="sm">기존 대화를 밖으로 읽어 오는 공식 경로를 아직 확인하지 못했어요. 확인되기 전까지 가져오기를 막아 뒀어요. 받은 결과를 기록하려면 내용을 붙여 넣어 주세요.</p>${pasteIn(f)}</div>`;
  else src = `<div class="dsec"><h3>${esc(p.name)} 결과 붙여 넣기</h3><p class="sm">${esc(p.name)}에서 받은 결과를 복사해 붙여 넣으면 수동 기록으로 남겨요. 외부로 아무것도 보내지 않아요.</p>${pasteIn(f)}</div>`;
  openDrawer(`<h2 class="inbox-h">기존 AI 대화 가져오기</h2><p class="sm">읽기만 해요. 가져오는 동안 모델을 부르지 않아요.</p>
    <div class="dsec"><label>친구<select id="impF" class="dsel">${FR.map(x => `<option value="${x.id}"${x === f ? ' selected' : ''}>${esc(x.name)} · ${PROV[x.prov].name}</option>`).join('')}</select></label><label>프로젝트<select id="impP" class="dsel">${D.projects.map(x => `<option value="${x.id}"${x === pj ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label></div>
    ${src}<div id="impOut"></div>`, 'import');
  $('impF').onchange = e => openImport(e.target.value);
  if (C.mode === 'live') { bindLiveImport(f); return; }
  const fi = $('impFile'); if (fi) fi.onchange = () => { const file = fi.files[0]; if (!file) return; if (file.size > 30 * 1024 * 1024) { impMsg('<p class="err">30MB보다 큰 파일은 읽지 않아요.</p>'); return; } const r = new FileReader(); r.onload = () => impParsed(f, parseTranscript(String(r.result), prov), file.name); r.readAsText(file); };
  const pb = $('impPasteGo'); if (pb) pb.onclick = () => { const t = $('impPaste').value.trim(); if (!t) { impMsg('<p class="err">붙여 넣을 내용을 적어 주세요.</p>'); return; } impManual(f, $('impTitle').value.trim() || '수동 기록', t); };
}
const fileIn = () => `<label class="btn sm pink file-btn">파일 고르기<input type="file" id="impFile" accept=".jsonl,.json,application/json,text/plain" aria-label="대화 파일 고르기"></label>`;
const pasteIn = f => `<label>제목<input id="impTitle" class="dsel" placeholder="예: 주간 콘텐츠 계획" autocomplete="off"></label><label class="vh" for="impPaste">결과 내용</label><textarea id="impPaste" class="ta" rows="5" placeholder="${esc(PROV[f.prov].name)}에서 받은 결과를 붙여 넣으세요"></textarea><div class="acts"><button type="button" class="btn sm primary" id="impPasteGo">기록으로 남기기</button></div>`;
function impMsg(h) { const o = $('impOut'); if (o) o.innerHTML = h; }
// Claude Code(.jsonl: type user/assistant, message.content) · Codex rollout(.jsonl: session_meta, response_item, event_msg) · 일반 JSON 배열
function parseTranscript(txt, prov) {
  const out = { messages: [], session: null, cwd: null, kind: null, skipped: 0 };
  const lines = txt.trim().startsWith('[') ? (() => { try { return JSON.parse(txt); } catch (e) { return []; } })() : txt.split(/\r?\n/).filter(Boolean).map(l => { try { return JSON.parse(l); } catch (e) { out.skipped++; return null; } }).filter(Boolean);
  const textOf = c => typeof c === 'string' ? c : Array.isArray(c) ? c.map(p => p && (p.type === 'text' || p.type === 'input_text' || p.type === 'output_text') ? p.text : '').filter(Boolean).join('\n') : '';
  const skipText = t => !t || /^<(environment_context|user_instructions|system-reminder|command-|local-command)/.test(t.trim());
  for (const o of lines) {
    if (!o || typeof o !== 'object') continue;
    if (o.sessionId && !out.session) { out.session = o.sessionId; out.kind = 'claude'; }
    if (o.cwd && !out.cwd) out.cwd = o.cwd;
    if (o.type === 'session_meta' && o.payload) { out.session = o.payload.id || out.session; out.cwd = o.payload.cwd || out.cwd; out.kind = 'codex'; continue; }
    if ((o.type === 'user' || o.type === 'assistant') && o.message) {
      if (o.isMeta || o.isSidechain) continue;
      const c = o.message.content;
      if (Array.isArray(c)) c.filter(p => p && p.type === 'tool_use').forEach(p => out.messages.push({ role: 'tool', text: p.name || '도구', data: { phase: 'completed', imported: true } }));
      const t = textOf(c); if (!skipText(t)) out.messages.push({ role: o.type === 'user' ? 'user' : 'assistant', text: t, data: { imported: true, at: o.timestamp } });
      continue;
    }
    const p = o.type === 'response_item' ? o.payload : o.type === 'message' || o.type === 'function_call' ? o : null;
    if (p) {
      if (p.type === 'message' && (p.role === 'user' || p.role === 'assistant')) { const t = textOf(p.content); if (!skipText(t)) out.messages.push({ role: p.role, text: t, data: { imported: true, at: o.timestamp } }); out.kind = out.kind || 'codex'; }
      else if (p.type === 'function_call' || p.type === 'local_shell_call' || p.type === 'custom_tool_call') out.messages.push({ role: 'tool', text: p.name || '도구', data: { phase: 'completed', imported: true } });
      continue;
    }
    if (o.role && (o.text || o.content)) { const t = o.text || textOf(o.content); if (!skipText(t)) out.messages.push({ role: o.role === 'user' ? 'user' : 'assistant', text: String(t), data: { imported: true } }); }
  }
  out.messages = out.messages.slice(-400).map(m => ({ ...m, text: String(m.text).slice(0, 20000) }));
  return out;
}
function impParsed(f, r, name) {
  if (!r.messages.length) { impMsg(`<p class="err">이 파일에서 대화를 찾지 못했어요. ${esc(PROV[f.prov].name)} 세션 파일(.jsonl)인지 확인해 주세요.</p>`); return; }
  const pj = D.projects.find(x => x.id === $('impP').value), folderOk = r.cwd && inRoots(pj, r.cwd), wrongKind = r.kind && r.kind !== f.prov;
  impMsg(`<div class="sheet"><b>${esc(name)}</b><dl class="kv"><dt>메시지</dt><dd>${r.messages.filter(m => m.role !== 'tool').length}개 · 도구 ${r.messages.filter(m => m.role === 'tool').length}개${r.skipped ? ` · 못 읽은 줄 ${r.skipped}` : ''}</dd><dt>세션 id</dt><dd class="mono">${esc(r.session || '찾지 못함')}</dd><dt>원래 폴더</dt><dd class="mono">${esc(r.cwd || '—')}</dd></dl>
    ${wrongKind ? `<p class="err">이 파일은 ${r.kind === 'codex' ? 'Codex' : 'Claude Code'} 세션 같아요. 친구를 다시 골라 주세요.</p>` : ''}
    ${r.cwd && !folderOk ? '<p class="sm">원래 폴더가 이 프로젝트에 등록되어 있지 않아요. 기록으로는 남기고, 이어 쓰려면 프로젝트·기록에서 그 폴더를 먼저 추가해 주세요.</p>' : ''}
    <div class="acts"><button type="button" class="btn sm primary" id="impGo"${wrongKind ? ' disabled' : ''}>${r.session && folderOk ? '이어 쓰는 대화로 가져오기' : '읽기 전용 기록으로 가져오기'}</button><span class="sm">모델을 부르지 않아요.</span></div></div>`);
  $('impGo').onclick = () => {
    const resume = !!(r.session && folderOk);
    B.importConv({ fid: f.id, project_id: pj.id, work_folder: folderOk ? r.cwd : pj.roots[0], mode: resume ? 'resume' : 'new', resume_ref: resume ? r.session : null, title: '가져온 대화 · ' + name, imported: { source: name, readonly: !resume }, messages: r.messages })
      .then(c => { if (!resume) c.provider_session_ref = null; save(); impMsg(`<p class="okb">가져왔어요. <button type="button" class="lnk" data-openconv="${c.id}">대화 열기</button></p>`); addEvent(f, `기존 대화 가져옴 · 메시지 ${r.messages.length}개`, 'info'); }).catch(x => impMsg(`<p class="err">${esc(x.message)}</p>`));
  };
}
function impManual(f, title, text) {
  // 수동 기록은 채팅 연동 친구가 아니어도 남길 수 있어요 (서버 계약 밖 · 이 브라우저에만)
  const pj = D.projects.find(x => x.id === ($('impP') || {}).value) || D.projects[0]; if (!pj) { impMsg(NOPROJ); return; }
  const c = { id: uuid(), project_id: pj.id, employee_id: f.id, fid: f.id, provider: PK[f.prov], work_folder: pj.roots[0], mode: 'new', provider_session_ref: null, choice: { model: null, effort: null }, status: 'idle', meeting_id: null, created_at: iso(), updated_at: iso(), imported: { source: '붙여 넣기', readonly: true, manual: true }, title };
  D.convs.push(c); D.msgs[c.id] = []; addMsg(c.id, { role: 'assistant', text, data: { manual: true } }); D.imports.push({ id: uuid(), conversation_id: c.id, source: 'paste', count: 1, at: iso() }); save();
  f.out = [title + ' (수동 기록)', ...(f.out || [])].slice(0, 5);
  impMsg(`<p class="okb">'${esc(title)}'을(를) 기록했어요. 프로젝트·기록에서 볼 수 있어요.</p>`); addEvent(f, `결과 수동 기록 · ${title}`, 'man');
}

// ── Crosswalk 친구 (도라미·햄토리 = Muse, 여우 = 요밍 (dots)) · 내가 누를 때만 보내고, 내가 누를 때만 답을 읽어요 ──────────
PROV.muse.modeL = 'Crosswalk 연결'; PROV.dots.modeL = 'Crosswalk 연결';
if (ST.CAPN) { ST.CAPN.cw = 'Crosswalk · 내가 누를 때만'; ['muse', 'dots'].forEach(k => { ST.CAPV[k].DISPATCH = 'cw'; ST.CAPV[k].IMPORT = 'cw'; }); }
FR.filter(isCw).forEach(f => { f.script = [{ st: 'manual', b: 'Crosswalk 연결', sticky: true }]; });
function cwMot(f, st, b) { if (!f || !f.el) return; f.forced = true; clearTimeout(f.timer); setSt(f, st, b); headSync(f); if (st === 'happy') setTimeout(() => setSt(f, 'manual', 'Crosswalk 연결'), 4500 * SPEED); }
const maxT = arr => arr.filter(Boolean).sort().pop() || null;
// 친구 카드: 라이브는 서버 기록(GET /relay/crosswalk/friends, Crosswalk를 부르지 않음), 데모는 이 브라우저 기록으로 만들어요
const CW_STATE = { not_configured: ['받는 곳 안 정함', ''], no_key: ['서버에 Crosswalk 키 없음', 'warn'], ready: ['연결됨 · 아직 안 씀', 'rdy'], ok: ['연결됨', 'ok'], error: ['마지막 요청 실패', 'bad'] };
function cwCard(f) {
  if (C.mode === 'live') return (C.friends || {})[f.id] || { state: tgt(f) ? 'ready' : 'not_configured' };
  const t = tgt(f); let sent = null, task = null, reply = null;
  D.convs.filter(c => c.fid === f.id && !(c.imported && c.imported.manual)).forEach(c => (D.msgs[c.id] || []).forEach(m => {
    if (m.role === 'user' && m.data.via === 'crosswalk') sent = maxT([sent, m.created_at]);
    if (m.role === 'user' && m.data.via === 'crosswalk_task') task = maxT([task, m.created_at]);
    if (m.role === 'assistant' && m.data.relay) reply = maxT([reply, m.created_at]); }));
  const cw = (D.cw || {})[f.id] || {};
  return { state: !t ? 'not_configured' : (sent || task || reply) ? 'ok' : 'ready', agent_name: t && (t.agent_name || t.to), crosswalk: t && t.crosswalk, key_on_mac: null,
    last_sent_at: sent, last_task_at: task, last_reply_at: reply, last_checked_at: cw.checked_at || null, last_activity_at: maxT([sent, task, reply]), last_error: null, status_text: cw.status_text || null, status_checked_at: cw.status_at || null };
}
function cwActivity(f) { const k = cwCard(f); return { sent: k.last_sent_at, reply: k.last_reply_at, checked: k.last_checked_at, last: maxT([k.last_activity_at, k.last_checked_at]) }; }
function relayConv(f) { const id = V.cur[f.id], c = id && convOf(id); if (c && c.fid === f.id && !(c.imported && c.imported.manual)) return c; return D.convs.filter(x => x.fid === f.id && !(x.imported && x.imported.manual)).sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0] || null; }
const tAt = s => s ? dt(s) : '—';
function relayView(f) {
  const p = PROV[f.prov], r = RELAY[f.prov], k = cwCard(f), st = CW_STATE[k.state] || ['—', ''], editing = V.cwEdit || k.state === 'not_configured';
  const key = C.mode === 'demo' ? '데모 화면이라 확인하지 않아요' : k.key_on_mac === true ? '있어요' : k.key_on_mac === false ? '없어요 · 서버에 Crosswalk 키를 넣어야 보낼 수 있어요' : '—';
  return `<div class="cw-card"><div class="cw-h"><span class="dot cw-${st[1]}"></span><b>Crosswalk · ${esc(st[0])}</b><span class="sm">경림님이 ${dt(CW_SINCE)}에 연결</span></div>
    <dl class="kv"><dt>받는 이름</dt><dd>${esc(k.agent_name || '아직 안 정함')}${k.crosswalk ? ` · board ${esc(k.crosswalk)}` : ''} <button type="button" class="lnk" data-cwedit="${f.id}">${k.agent_name ? '바꾸기' : '정하기'}</button></dd><dt>서버의 키</dt><dd>${key}</dd>
    <dt>마지막 활동</dt><dd><b>${k.last_activity_at ? dt(k.last_activity_at) : '아직 없어요'}</b></dd><dt>메시지 보냄</dt><dd>${tAt(k.last_sent_at)}</dd><dt>업무 배정</dt><dd>${tAt(k.last_task_at)}</dd><dt>답 받음</dt><dd>${tAt(k.last_reply_at)}</dd><dt>답장 확인</dt><dd>${tAt(k.last_checked_at)}</dd></dl>
    ${k.last_error ? `<p class="err">${esc(k.last_error)}</p>` : ''}
    <div class="acts" style="margin-top:8px"><button type="button" class="btn sm" id="cwStatus"${k.state === 'not_configured' ? ' disabled' : ''}>상태 확인</button><span class="sm">누를 때만 Crosswalk를 한 번 읽어요. AI는 돌지 않아요.</span></div>
    ${k.status_text ? `<details class="cv-opt"><summary>Crosswalk가 준 상태 글 · ${tAt(k.status_checked_at)}</summary><pre class="pkg">${esc(k.status_text)}</pre></details>` : ''}
    <form id="cwForm" class="cw-form"${editing ? '' : ' hidden'}><label class="vh" for="cwName">Crosswalk에서의 이름</label><input id="cwName" class="dsel" autocomplete="off" value="${esc(k.agent_name || (CW_DEFAULT[f.id] || {}).agent_name || '')}" placeholder="${f.prov === 'dots' ? '요밍 (dots)' : 'Muse'}"><label class="vh" for="cwBoard">비공개 board (선택)</label><input id="cwBoard" class="dsel" autocomplete="off" value="${esc(k.crosswalk || '')}" placeholder="비공개 board 이름 (선택)"><button class="btn sm" type="submit">저장</button><p class="sm">비밀 키는 여기 넣지 않아요. 키는 작업실 서버에만 둬요.</p></form>
    <p class="sm">${esc(r.fit)} 상태·한도는 Crosswalk로 알 수 없어서 보여 주지 않아요.</p></div>
  <div class="msgs cwm" id="msgs" aria-live="polite" aria-label="${esc(f.name)}와 Crosswalk로 주고받은 글"></div>
  <form class="cmp" id="cmp" autocomplete="off"></form>
  <details class="cv-opt"><summary>브리프 복사로 직접 보내기</summary><label class="vh" for="mbGoal">업무 목표</label><textarea id="mbGoal" class="ta" rows="3" placeholder="${esc(p.name)}에게 맡길 일을 적어 주세요"></textarea><div class="acts"><button class="btn sm" type="button" id="mbCopy">업무 브리프 복사</button><button class="btn sm" type="button" data-go="import" data-fid="${f.id}">받은 결과 붙여 넣어 기록</button></div></details>`;
}
const relayEmpty = f => `<div class="empty"><p>아직 주고받은 글이 없어요.</p><p class="sm"><b>메시지</b>나 <b>업무 배정</b>을 적고 보내기를 누르면 그때 한 번 보내요. 답은 <b>답장 확인</b>을 누를 때만 읽어요. 자동으로 보내거나 확인하지 않아요.</p></div>`;
function bindRelay(f) {
  const c = relayConv(f); if (c) { V.cur[f.id] = c.id; if (B === Http && !D.msgs[c.id]) Http.loadMessages(c).catch(showErr); renderMsgs(c); } else $('msgs').innerHTML = relayEmpty(f);
  renderRelayComposer(c, f); stick();
  $('cwForm').onsubmit = e => { e.preventDefault(); const v = $('cwName').value.trim(), bd = $('cwBoard').value.trim(); if (!v && !bd) { $('cwName').focus(); return; } if (v.length > 80 || bd.length > 80) { toast('이름이 너무 길어요.'); return; }
    B.setTarget(f.id, { agent_name: v || null, crosswalk: bd || null }).then(r => { V.cwEdit = false; addEvent(f, `Crosswalk 받는 이름 저장 · ${v || bd}`, 'man'); toast(C.mode === 'live' && r && r.relay_connected === false ? '저장했어요. 서버에 Crosswalk 키가 아직 없어요.' : '저장했어요.'); return C.mode === 'live' ? Http.friends() : null; }).then(() => openChat(f)).catch(x => showErrF(x)); };
  $('cwStatus').onclick = e => { const a = act(e, 'relay_status'); if (!a) return; B.relayStatus(a, f).then(() => openChat(f)).catch(showErrF); };
}
function renderRelayComposer(c, f) {
  const el = $('cmp'); if (!el) return;
  const keep = $('cmpIn') ? $('cmpIn').value : (V.note['pre_' + f.id] || ''); V.note['pre_' + f.id] = '';
  const k = cwCard(f), ready = k.state !== 'not_configured', p = PROV[f.prov], mode = V.cwMode || 'msg', wake = !!V.cwWake;
  const needCalls = mode === 'msg' || wake;
  el.innerHTML = `<div class="seg cw-seg" role="tablist"><button type="button" role="tab" data-cwmode="msg" aria-selected="${mode === 'msg'}">메시지</button><button type="button" role="tab" data-cwmode="task" aria-selected="${mode === 'task'}">업무 배정</button></div>
    <label class="vh" for="cmpIn">${esc(f.name)}에게 ${mode === 'msg' ? '보낼 메시지' : '맡길 업무'}</label><textarea id="cmpIn" rows="2" placeholder="${mode === 'msg' ? `${esc(f.name)}에게 보낼 메시지 · 글만 보내요` : '첫 줄은 업무 제목, 다음 줄부터 설명'}">${esc(keep)}</textarea>
    ${mode === 'task' ? `<label class="ck"><input type="checkbox" id="cwWake"${wake ? ' checked' : ''}> 바로 깨우기 · ${esc(p.name)} 사용량을 써요</label><p class="sm">끄면 상대가 다음에 확인할 때 가져가요.</p>` : ''}
    <div class="cmp-b"><button type="button" class="btn sm" id="btnCheck"${c ? '' : ' disabled'}>답장 확인</button><span class="gl ${!needCalls || C.calls ? 'on' : 'off'}">${!ready ? '받는 이름을 먼저 정해 주세요' : !needCalls ? '올려 두기만 해요 · 깨우지 않아요' : C.calls ? `보내기 1번 = ${esc(p.name)} 1번` : '모델 호출 꺼짐 · 켜야 보낼 수 있어요'}</span><button type="submit" class="btn sm primary" id="btnSend"${ready ? '' : ' disabled'}>${mode === 'msg' ? 'Crosswalk로 보내기' : '업무 배정하기'}</button></div>
    <p class="warnb">외부 서비스로 나가요. 학생 개인정보·성적·AIMON 데이터·비밀 키는 보내지 마세요.</p><div class="cmp-note" id="cmpNote">${c ? V.note[c.id] || '' : ''}</div>`;
  if (c) V.note[c.id] = '';
  el.onsubmit = e => { e.preventDefault(); relaySendUI(e, f); };
  $('cmpIn').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229 && mode === 'msg') { e.preventDefault(); relaySendUI(e, f); } };
  $('btnCheck').onclick = e => relayCheckUI(e, f);
  el.querySelectorAll('[data-cwmode]').forEach(b => b.onclick = () => { V.cwMode = b.dataset.cwmode; renderRelayComposer(relayConv(f), f); });
  const w = $('cwWake'); if (w) w.onchange = () => { V.cwWake = w.checked; renderRelayComposer(relayConv(f), f); };
}
const noteF = h => { const n = $('cmpNote'); if (n) n.innerHTML = h; };
const showErrF = x => { const m = x && x.message ? x.message : String(x || '알 수 없는 오류'); if ($('cmpNote')) noteF(`<span class="err">${esc(m)}</span>`); else toast(m); };
// 프로젝트가 하나도 없으면 보내기 전에 막고 만들 곳으로 안내해요 (1회용 지시를 쓰기 전에 확인)
const projFor = f => D.projects.find(x => f && x.name === f.project) || D.projects[0] || null;
const NOPROJ = '<span class="err">먼저 프로젝트를 하나 만들어 주세요. 대화는 프로젝트 안에 저장돼요.</span> <button type="button" class="btn sm pink" data-go="history">프로젝트 만들기</button>';
const guard = fn => function (...a) { try { return fn.apply(this, a); } catch (x) { console.error(x); showErrF(x); } };
const relaySendUI = guard(function (e, f) {
  const ta = $('cmpIn'), text = ta.value.trim(), mode = V.cwMode || 'msg', wake = mode === 'task' && !!V.cwWake; let c = relayConv(f);
  if (!text) { noteF(mode === 'msg' ? '보낼 메시지를 적어 주세요.' : '맡길 업무를 적어 주세요.'); ta.focus(); return; }
  if (cwCard(f).state === 'not_configured') { noteF('받는 이름을 먼저 정해 주세요.'); return; }
  const pj = projFor(f); if (!pj) { noteF(NOPROJ); return; }
  if ((mode === 'msg' || wake) && !C.calls) { noteF(`<div class="offb">모델 호출이 꺼져 있어서 보내지 않았어요. <button type="button" class="btn sm pink" data-callson="1">모델 호출 켜기</button> ${mode === 'task' ? '아니면 바로 깨우기를 끄고 올려 두기만 할 수 있어요.' : '켠 뒤 한 번 더 눌러 주세요.'}</div>`); return; }
  const a = act(e, mode === 'msg' ? 'send' : 'relay_task', c && c.id); if (!a) { noteF('<span class="err">직접 누른 클릭만 보낼 수 있어요. 버튼을 다시 눌러 주세요.</span>'); return; } if (mode === 'task') a.model = wake;
  const lines = text.split('\n'), title = lines[0].slice(0, 300), note = lines.slice(1).join('\n').trim();
  (c ? Promise.resolve(c) : B.createConv({ fid: f.id, project_id: pj.id, work_folder: (pj.roots || [])[0] || null, mode: 'new', title: f.name + ' · Crosswalk' }))
    .then(cc => { a.conversation_id = cc.id; V.cur[f.id] = cc.id; return (mode === 'msg' ? B.send(a, cc, text, []) : B.relayTask(a, cc, title, note, wake)).then(() => cc); })
    .then(cc => { ta.value = ''; if (B === Http) { cwMot(f, 'manual', (mode === 'msg' ? '답 기다리는 중 · 보낸 ' : '업무 올림 · ') + hm(new Date())); Http.friends().catch(() => {}); } openChat(f, cc.id); })
    .catch(showErrF);
});
function relayCheckUI(e, f) {
  const c = relayConv(f); if (!c) { noteF('아직 보낸 글이 없어요.'); return; }
  const a = act(e, 'relay_check', c.id); if (!a) return;
  B.relayCheck(a, c).then(r => { save(); if (r.new_text && B === Http) cwMot(f, 'happy', '답 받음'); openChat(f, c.id); noteF(r.new_text ? '새 답을 받았어요.' : `새 답이 아직 없어요. ${esc(PROV[f.prov].name)} 쪽에서 확인해야 와요.`); }).catch(showErrF);
}

// ── 모몽가 (Pickle) · 에이전트 연결 상태 (피클이 와서 가져가는 방식 · 작업실이 깨우지 않아요) ──────────
const TASK_L = { waiting: '피클이 가져가기 전', received: '피클이 받음', working: '피클이 하는 중', needs_owner: '경림님 확인 필요', blocked: '막힘', done: '끝' };
function pickleView(f) {
  const live = C.mode === 'live', st = C.settings || {}, on = !!st.agent_link_enabled, toks = (C.tokens || []).filter(t => t.employee_id === (B === Http ? null : f.id) || true).filter(t => !t.revoked_at);
  const c = relayConv(f);
  return `<div class="dsec man"><h3>에이전트 연결 (피클 → 냥's 작업실)</h3>
    <p>피클은 바깥에서 바로 깨울 공식 방법이 없어요. 작업실에 일을 올려 두면, 경림님이 피클 앱에서 "냥's 작업실 확인해 줘"라고 할 때 피클이 가져가고 결과를 보내요.</p>
    <dl class="kv"><dt>연결</dt><dd>${live ? (on ? '켜짐' : '꺼짐 (기본)') : '실제 작업실 서버에서만 써요'}</dd><dt>연결 키</dt><dd>${live ? (toks.length ? toks.map(t => `${esc(t.label || t.ref)} · ${dt(t.expires_at)}까지${t.last_used_at ? ' · 마지막 사용 ' + dt(t.last_used_at) : ' · 아직 안 씀'}`).join('<br>') : '없어요') : '—'}</dd><dt>마지막 활동</dt><dd>${(() => { const a = cwActivity(f); return a.last ? dt(a.last) : '아직 없어요'; })()}</dd><dt>상태·한도 조회</dt><dd>없음</dd></dl>
    ${live ? `<div class="acts" style="margin-top:8px"><button type="button" class="btn sm" id="alSw">${on ? '에이전트 연결 끄기' : '에이전트 연결 켜기'}</button><button type="button" class="btn sm" id="alTok"${on ? '' : ' disabled'}>모몽가용 연결 키 만들기</button>${toks.map(t => `<button type="button" class="btn sm" data-revoke="${esc(t.ref)}">${esc(t.label || t.ref)} 키 취소</button>`).join('')}</div><div id="alOut"></div>` : '<p class="sm">이 시안은 데모라 연결을 켜거나 키를 만들 수 없어요. 냥핸드 서버에 올린 작업실 주소로 열면 쓸 수 있어요.</p>'}
    <p class="warnb">피클로 넘어간 글은 피클 회사 서버에 남아요. 학생 이름·성적은 맡기지 마세요.</p></div>
  ${live && c ? `<div class="msgs" id="msgs"></div><div id="alTasks"></div>` : ''}
  ${live ? `<form class="cmp" id="alCmp"><label class="vh" for="alIn">모몽가에게 맡길 일</label><textarea id="alIn" rows="2" placeholder="모몽가에게 맡길 일"></textarea><div class="cmp-b"><span class="gl ${C.calls ? 'on' : 'off'}">${C.calls ? '올려 두기만 해요 · 피클이 가져갈 때 피클 사용량을 써요' : '모델 호출 꺼짐'}</span><button class="btn sm primary" type="submit"${on ? '' : ' disabled'}>맡기기</button></div><div class="cmp-note" id="cmpNote"></div></form>` : ''}
  <div class="dsec"><h3>지금 쓸 수 있는 방법 · 브리프 복사</h3><label class="vh" for="mbGoal">업무 목표</label><textarea id="mbGoal" class="ta" rows="3" placeholder="Pickle에게 맡길 일을 적어 주세요"></textarea><div class="acts"><button class="btn sm primary" type="button" id="mbCopy">업무 브리프 복사</button><button class="btn sm" type="button" data-go="import" data-fid="${f.id}">받은 결과 붙여 넣어 기록</button></div></div>`;
}
function bindPickle(f) {
  if (C.mode !== 'live') return;
  const c = relayConv(f);
  if (c) { if (!D.msgs[c.id]) Http.loadMessages(c).then(() => renderMsgs(c)).catch(() => {}); else renderMsgs(c); Http.agentTasks(c).then(ts => { const el = $('alTasks'); if (el) el.innerHTML = ts.length ? `<div class="dsec"><h3>맡긴 일 ${ts.length}개</h3><ul class="evs">${ts.map(t => `<li><b>${esc(TASK_L[t.status] || t.status)}</b> · ${esc(t.title)}${t.status_note ? ' · ' + esc(t.status_note) : ''} · ${dt(t.updated_at)}</li>`).join('')}</ul></div>` : ''; }).catch(() => {}); }
  if (!C.tokens) Http.tokens().then(t => { C.tokens = t; if (S.chatFid === f.id) openChat(f); }).catch(() => { C.tokens = []; });
  const sw = $('alSw'); if (sw) sw.onclick = e => { const a = act(e, 'settings'); if (a) Http.patchSettings(a, { agent_link_enabled: !(C.settings || {}).agent_link_enabled }).then(() => openChat(f)).catch(showErrF); };
  const tk = $('alTok'); if (tk) tk.onclick = e => { const a = act(e, 'settings'); if (a) Http.createToken(a, f.id, '모몽가 · 피클', 30).then(r => { C.tokens = null; $('alOut').innerHTML = `<div class="sheet"><b>연결 키 (지금 한 번만 보여요)</b><code class="mono">${esc(r.token || r.key || '')}</code><p class="sm">${esc(r.note || '')} 이 창을 닫으면 다시 볼 수 없어요.</p></div>`; }).catch(showErrF); };
  document.querySelectorAll('[data-revoke]').forEach(b => b.onclick = e => { const a = act(e, 'settings'); if (a) Http.revokeToken(a, b.dataset.revoke).then(() => { C.tokens = null; openChat(f); }).catch(showErrF); });
  const fm = $('alCmp'); if (fm) fm.onsubmit = e => { e.preventDefault(); const text = $('alIn').value.trim(); if (!text) return noteF('맡길 일을 적어 주세요.'); const pj = projFor(f); if (!c && !pj) return noteF(NOPROJ); if (!C.calls) return noteF('모델 호출이 꺼져 있어요. 켠 뒤 맡겨 주세요.');
    const a = act(e, 'send', c && c.id); if (!a) return noteF('<span class="err">직접 누른 클릭만 보낼 수 있어요. 버튼을 다시 눌러 주세요.</span>');
    (c ? Promise.resolve(c) : Http.createConv({ fid: f.id, project_id: pj.id, work_folder: (pj.roots || [])[0] || null, mode: 'new', title: '모몽가 · 에이전트 연결' })).then(cc => Http.agentTask(a, cc, text).then(r => { V.cur[f.id] = cc.id; openChat(f, cc.id); noteF(esc(r.notice || '올려 두었어요.')); })).catch(showErrF); };
}

// ── 라이브: 서버 알림 (작업실 서버의 알림 목록만 읽어요 · AI 호출 아님) ──────────────────────
function pollNotes(first) {
  if (B !== Http) return;
  Http.notifications(C.noteSeq || 0).then(list => list.forEach(n => {
    C.noteSeq = Math.max(C.noteSeq || 0, n.seq); if (n.read) return;
    const f = byId[Http.fidOf(n.employee_id)]; if (!f) return; const c = convOf(n.conversation_id) || { id: n.conversation_id, fid: f.id };
    if (first) { N[f.id] = N[f.id] || { done: 0, ap: 0 }; if (n.kind !== 'approval') N[f.id].done++; badge(f); } else notify(f, n.kind === 'approval' ? 'ap' : n.kind === 'failed' ? 'bad' : 'done', c, n.title);
  })).then(() => { renderCounts(); renderPanel(); }).catch(() => {});
}
// 라이브 방·친구·한도·이벤트: 서버 상태 조회만(GET), 모델 호출 없음. 보이는 동안 20초마다 다시 읽어요.
function liveState(first) {
  if (B !== Http || !ST.LIVE) return Promise.resolve();
  Http.settings().then(() => { macSync(); renderPanel(); }).catch(() => {});
  if (!first) Http.reloadConvs().then(() => { syncProjects(); return Promise.all(D.convs.filter(c => BUSY_ST.includes(c.status)).map(c => Http.loadMessages(c))); }).then(renderCounts).catch(() => {});
  return Http.snapshot().then(snap => {
    ST.applySnapshot(snap);
    const from = first ? Math.max(0, (snap.event_cursor || 0) - 40) : (C.evCur || 0);
    if (!first && from >= (snap.event_cursor || 0)) return;
    return Http.events(from).then(r => { C.evCur = r.next_cursor != null ? r.next_cursor : snap.event_cursor; ST.applyEvents(r.events || [], snap); });
  }).catch(() => {});
}
function openDown(x) {
  if ($('loginWrap')) return;
  const w = document.createElement('div'); w.id = 'loginWrap'; w.className = 'login-wrap'; w.setAttribute('role', 'alertdialog'); w.setAttribute('aria-labelledby', 'loginH');
  w.innerHTML = `<div class="login-card"><h1 id="loginH">작업실 서버에 닿지 않았어요</h1><p class="sm login-sub">${esc(x && x.message ? x.message : '잠시 뒤 다시 해 주세요.')}</p><button class="btn primary login-go" type="button" id="downRetry">다시 시도</button><p class="sm login-foot">데모 값은 보여 주지 않아요.</p></div>`;
  document.body.appendChild(w); $('downRetry').onclick = () => location.reload();
}
// 로그인 화면: 비밀번호(기본) 또는 서버에서 만든 연결 코드. 모델 호출 없음.
const LOGIN_ERR = { login_failed: '비밀번호가 맞지 않아요.', too_many_tries: '시도가 너무 많아요. 10분쯤 뒤에 다시 해 주세요.', password_not_set: '서버에 비밀번호가 아직 없어요. 연결 코드로 들어오거나 서버에서 비밀번호를 먼저 정해 주세요.', pairing_failed: '연결 코드가 맞지 않거나 시간이 지났어요.', bad_host: '이 주소로는 들어올 수 없어요. 작업실 주소로 열어 주세요.', cross_origin: '이 주소로는 들어올 수 없어요. 작업실 주소로 열어 주세요.' };
function openLogin(expired) {
  if ($('loginWrap')) return;
  const code = C.pwLogin === false;
  const w = document.createElement('div'); w.id = 'loginWrap'; w.className = 'login-wrap'; w.setAttribute('role', 'dialog'); w.setAttribute('aria-modal', 'true'); w.setAttribute('aria-labelledby', 'loginH');
  w.innerHTML = `<div class="login-card">
    <div class="login-mark" aria-hidden="true"><svg viewBox="0 0 48 48"><circle cx="24" cy="28" r="13"/><circle cx="12" cy="15" r="5"/><circle cx="20" cy="9" r="5"/><circle cx="28" cy="9" r="5"/><circle cx="36" cy="15" r="5"/></svg></div>
    <h1 id="loginH">냥's 작업실</h1>
    <p class="sm login-sub">${expired ? '로그인이 끝났어요. 다시 들어와 주세요.' : '내 작업실 서버에 로그인해 주세요.'}</p>
    <div class="login-tabs" role="tablist"><button type="button" role="tab" data-lt="pw" aria-selected="${!code}">비밀번호</button><button type="button" role="tab" data-lt="code" aria-selected="${code}">연결 코드</button></div>
    <form id="loginForm" class="login-f"${code ? ' hidden' : ''}><label>비밀번호<input id="loginPw" class="dsel" type="password" autocomplete="current-password" required></label><button class="btn primary login-go" type="submit">로그인</button></form>
    <form id="pairForm" class="login-f"${code ? '' : ' hidden'}><p class="sm">서버 터미널에서 <span class="mono">python -m nyang_studio pair</span>를 실행하면 연결 코드와 링크가 나와요. 휴대폰에서는 그 링크를 열어도 돼요.</p><label>연결 코드<input id="pairCode" class="dsel" autocomplete="one-time-code" inputmode="numeric" autocapitalize="off" required></label><button class="btn primary login-go" type="submit">연결</button></form>
    <p class="err" id="loginErr" role="alert" hidden></p>
    <p class="sm login-foot">로그인해도 AI는 부르지 않아요. 내가 보낸 일만 모델을 써요.</p>
  </div>`;
  document.body.appendChild(w);
  const show = m => { const el = $('loginErr'); el.hidden = !m; el.textContent = m || ''; };
  const busy = (f, on) => { const b = f.querySelector('button[type=submit]'); b.disabled = on; b.textContent = on ? '확인 중…' : (f.id === 'loginForm' ? '로그인' : '연결'); };
  w.querySelectorAll('[data-lt]').forEach(b => b.onclick = () => { const pw = b.dataset.lt === 'pw'; $('loginForm').hidden = !pw; $('pairForm').hidden = pw; w.querySelectorAll('[data-lt]').forEach(x => x.setAttribute('aria-selected', String(x === b))); show(''); (pw ? $('loginPw') : $('pairCode')).focus(); });
  const done = () => location.reload();
  const fail = (f, x) => { busy(f, false); show(LOGIN_ERR[x.code] || x.message || '서버에 닿지 않았어요. 잠시 뒤 다시 해 주세요.'); if (x.code === 'password_not_set') w.querySelector('[data-lt="code"]').click(), show(LOGIN_ERR.password_not_set); };
  $('loginForm').onsubmit = e => { e.preventDefault(); const f = e.target, v = $('loginPw').value; if (!v) return; busy(f, true); show(''); Http.login(v).then(done).catch(x => { $('loginPw').value = ''; fail(f, x); }); };
  $('pairForm').onsubmit = e => { e.preventDefault(); const f = e.target, v = $('pairCode').value.trim(); if (!v) return; busy(f, true); show(''); Http.pair(v).then(done).catch(x => fail(f, x)); };
  setTimeout(() => (code ? $('pairCode') : $('loginPw')).focus(), 30);
}
const openPair = () => openLogin(false);

// ── 라이브: 기존 대화 가져오기 (Mac Runner가 읽어요 · 모델 호출 없음) ──────────────────────
function liveImportSrc(f) {
  const can = { codex: '목록 읽기·내용 가져오기', claude: '목록 읽기·내용 가져오기', agy: '목록 보기만 (내용 형식 확인 전)' }[f.prov];
  return `${can ? `<div class="dsec"><h3>Mac에 있는 ${esc(PROV[f.prov].name)} 대화</h3><p class="sm">${can} · 누를 때만 Mac이 읽어요.</p><div class="acts"><button type="button" class="btn sm pink" id="impList">Mac에서 목록 읽기</button></div><div id="impRows"></div></div>` : ''}
  <div class="dsec"><h3>내보내기 파일·붙여 넣기로 가져오기</h3><label>형식<select id="impFmt" class="dsel"><option value="text">글 붙여 넣기</option><option value="chatgpt_export">ChatGPT 내보내기 (conversations.json)</option><option value="claude_export">Claude 내보내기 (conversations.json)</option></select></label>
  <label class="btn sm file-btn">파일 고르기<input type="file" id="impMFile" accept=".json,.txt,application/json,text/plain" aria-label="내보내기 파일 고르기"></label><label class="vh" for="impPaste">붙여 넣기</label><textarea id="impPaste" class="ta" rows="4" placeholder="받은 결과나 대화를 붙여 넣으세요"></textarea><div class="acts"><button type="button" class="btn sm" id="impPrev">미리 보기</button></div><div id="impPv"></div></div>`;
}
function waitImport(id, done, n = 0) {
  if (S.drawer !== 'import' || n > 40) { if (n > 40) impMsg('<p class="err">Mac이 아직 답하지 않았어요. Runner가 켜져 있는지 확인해 주세요.</p>'); return; }
  Http.importGet(id).then(r => { if (r.status === 'done' || r.status === 'failed') done(r); else setTimeout(() => waitImport(id, done, n + 1), 1500); }).catch(x => impMsg(`<p class="err">${esc(x.message)}</p>`));
}
function bindLiveImport(f) {
  const pid = () => $('impP').value;
  const li = $('impList'); if (li) li.onclick = e => { const a = act(e, 'import'); if (!a) return; $('impRows').innerHTML = '<p class="sm">Mac에서 읽는 중…</p>';
    Http.importReq(a, { fid: f.id, project_id: pid(), op: 'list' }).then(r => waitImport(r.id, q => {
      if (q.status === 'failed') { $('impRows').innerHTML = `<p class="err">${esc(q.error || '실패')}</p>`; return; }
      $('impRows').innerHTML = q.raw_text ? `<pre class="pkg">${esc(q.raw_text)}</pre>` : q.rows.length ? `<ul class="hl">${q.rows.map(x => `<li><button type="button" data-impread="${esc(x.ref)}"><span><b>${esc(x.title || x.ref)}</b><span class="sm mono">${esc(x.ref)}${x.updated_at ? ' · ' + esc(String(x.updated_at).slice(0, 16)) : ''}</span></span></button></li>`).join('')}</ul>` : '<p class="sm">대화가 없어요.</p>';
      document.querySelectorAll('[data-impread]').forEach(b => b.onclick = ev => { const a2 = act(ev, 'import'); if (!a2) return; b.disabled = true;
        Http.importReq(a2, { fid: f.id, project_id: pid(), op: 'read', source_ref: b.dataset.impread }).then(r2 => waitImport(r2.id, q2 => {
          if (q2.status === 'failed' || !q2.conversation_id) { impMsg(`<p class="err">${esc(q2.error || '가져오지 못했어요')}</p>`); return; }
          Http.reloadConvs().then(() => impMsg(`<p class="okb">가져왔어요. 이어 쓰기로 연결했어요. <button type="button" class="lnk" data-openconv="${q2.conversation_id}">대화 열기</button></p>`));
        })).catch(x => impMsg(`<p class="err">${esc(x.message)}</p>`)); });
    })).catch(x => { $('impRows').innerHTML = `<p class="err">${esc(x.message)}</p>`; }); };
  const mf = $('impMFile'); if (mf) mf.onchange = () => { const file = mf.files[0]; if (!file) return; if (file.size > 20 * 1024 * 1024) { impMsg('<p class="err">20MB보다 큰 파일은 가져오지 않아요.</p>'); return; } const r = new FileReader(); r.onload = () => { $('impPaste').value = String(r.result); }; r.readAsText(file); };
  $('impPrev').onclick = () => { const content = $('impPaste').value, fmt = $('impFmt').value; if (!content.trim()) { $('impPv').innerHTML = '<p class="err">붙여 넣거나 파일을 골라 주세요.</p>'; return; }
    Http.manualPreview(fmt, content).then(list => { $('impPv').innerHTML = list.length ? `<ul class="hl">${list.map(x => `<li><button type="button" data-mimp="${x.index}"><span><b>${esc(x.title)}</b><span class="sm">메시지 ${x.messages}개</span></span></button></li>`).join('')}</ul><p class="sm">고르면 기록으로 가져와요. 모델을 부르지 않아요.</p>` : '<p class="sm">가져올 대화를 찾지 못했어요.</p>';
      document.querySelectorAll('[data-mimp]').forEach(b => b.onclick = ev => { const a = act(ev, 'import'); if (!a) return; b.disabled = true; Http.manualImport(a, { fid: f.id, project_id: pid(), format: fmt, content, index: +b.dataset.mimp }).then(c => impMsg(`<p class="okb">가져왔어요. <button type="button" class="lnk" data-openconv="${c.id}">기록 열기</button></p>`)).catch(x => impMsg(`<p class="err">${esc(x.message)}</p>`)); });
    }).catch(x => { $('impPv').innerHTML = `<p class="err">${esc(x.message)}</p>`; }); };
}
function delConv(e, b) {
  if (b.dataset.sure !== '1') { b.dataset.sure = '1'; b.textContent = '한 번 더 누르면 지워요'; return; }
  const c = convOf(b.dataset.delconv); if (!c) return;
  if (B === Http) { const a = act(e, 'delete', c.id); if (!a) return; Http.deleteConv(a, c).then(() => { toast('대화 기록을 지웠어요.'); openHistory(); }).catch(showErr); }
  else { stopRun(c); D.convs = D.convs.filter(x => x.id !== c.id); delete D.msgs[c.id]; save(); toast('대화 기록을 지웠어요.'); openHistory(); }
}

// ── 이벤트 연결 ─────────────────────────────────────────────────────────
document.addEventListener('click', e => {
  const ce = e.target.closest('[data-cwedit]'); if (ce) { V.cwEdit = true; const fm = $('cwForm'); if (fm) { fm.hidden = false; $('cwName').focus(); } return; }
  const dc = e.target.closest('[data-delconv]'); if (dc) { delConv(e, dc); return; }
  const t = e.target.closest('[data-ftab]'); if (t) { V.tab[t.dataset.fid] = t.dataset.ftab; openFriend(t.dataset.fid); return; }
  const g = e.target.closest('[data-go]'); if (g) { if (g.dataset.go === 'history') openHistory(); else openImport(g.dataset.fid); return; }
  const cv = e.target.closest('[data-openconv]'); if (cv) { const c = convOf(cv.dataset.openconv); if (c && byId[c.fid]) { V.tab[c.fid] = 'chat'; select(c.fid, false); openChat(byId[c.fid], c.id); } return; }
  const on = e.target.closest('[data-callson]'); if (on) { setCalls(e, true); return; }
  const ap = e.target.closest('[data-apv]'); if (ap) { const c = convOf(ap.dataset.cid); if (!c) return; const am = msgs(c.id).find(m => m.role === 'approval' && m.data.approval_key === ap.dataset.apv && !m.data.decision); if (!C.calls && !(C.mode === 'demo' && am && denies(am, ap.dataset.dec))) { if (S.drawer === 'chat') offNote(c); else toast('모델 호출이 꺼져 있어요. 켠 뒤 승인해 주세요.'); return; } const a = act(e, 'approve', c.id); if (a) B.approve(a, c, ap.dataset.apv, ap.dataset.dec).then(() => { if (S.drawer === 'inbox') openInbox(); }).catch(x => showErr(x, c)); return; }
  const ho = e.target.closest('[data-ho]'); if (ho) { const c = convOf(V.cur[S.chatFid]); if (c) hoSheet(c, ho.dataset.ho, ho.dataset.kind); return; }
  if (e.target.closest('[data-hoclose]')) { $('hoSheet').innerHTML = ''; V.ho = null; return; }
  if (e.target.closest('#hoDraft')) { hoDraft(convOf(V.ho.cid)); return; }
  if (e.target.closest('#hoSend')) { hoSend(e, convOf(V.ho.cid)); return; }
  const ua = e.target.closest('[data-unatt]'); if (ua) { const c = convOf(V.cur[S.chatFid]); V.atts[c.id] = (V.atts[c.id] || []).filter(x => x !== ua.dataset.unatt); renderComposer(c); return; }
  const mt = e.target.closest('[data-meet]'); if (mt) { openMeeting(mt.dataset.meet); return; }
  if (e.target.closest('[data-meetnew]')) { openMeeting(null); return; }
  const ga = e.target.closest('[data-gather]'); if (ga) { gather(D.meetings.find(x => x.id === ga.dataset.gather)); return; }
  const rl = e.target.closest('[data-relay]'); if (rl) { relaySheet(D.meetings.find(x => x.id === V.meet), rl.dataset.relay); return; }
  const rs = e.target.closest('[data-rlsend]'); if (rs) { relaySend(e, D.meetings.find(x => x.id === V.meet), rs.dataset.rlsend); return; }
  const ir = e.target.closest('[data-impref]'); if (ir) { const f = byId[V.impF], pj = D.projects.find(x => x.id === ($('impP') || {}).value) || projFor(f); if (!pj) { impMsg(NOPROJ); return; } B.importConv({ fid: f.id, project_id: pj.id, work_folder: pj.roots[0], mode: 'resume', resume_ref: ir.dataset.impref, title: '이어 쓰기 · ' + ir.dataset.impref, imported: { source: 'Codex 세션 목록', readonly: false }, messages: [{ role: 'system', text: '기존 Codex 세션을 이어 쓰는 대화로 연결했어요. 예전 내용은 Mac이 연결되면 무료 읽기(thread/read)로 가져와요.', data: { demo: C.mode === 'demo' } }] }).then(c => impMsg(`<p class="okb">연결했어요. <button type="button" class="lnk" data-openconv="${c.id}">대화 열기</button></p>`)).catch(x => impMsg(`<p class="err">${esc(x.message)}</p>`)); return; }
  if (e.target.closest('#mbCopy')) { const f = byId[S.chatFid]; if (f) copyBrief(f, $('mbGoal').value.trim()); }
});
document.addEventListener('submit', e => {
  if (e.target.id !== 'ncForm') return; e.preventDefault();
  const f = byId[S.chatFid], mode = (document.querySelector('[name=ncMode]:checked') || {}).value || 'new';
  const sub = $('ncSub').value.trim().replace(/^\/+/, ''), folder = normPath($('ncRoot').value + (sub ? '/' + sub : ''));
  const m = $('ncModel'), ef = $('ncEff');
  B.createConv({ fid: f.id, project_id: $('ncProj').value, work_folder: folder, mode, resume_ref: mode === 'resume' ? $('ncRef').value : null, model: m && !m.disabled ? m.value : null, effort: ef && !ef.disabled ? ef.value : null })
    .then(c => openChat(f, c.id)).catch(x => { const el = $('ncErr'); el.hidden = false; el.textContent = x.message; });
});
document.addEventListener('change', e => {
  if (e.target.id === 'ncProj') { const p = D.projects.find(x => x.id === e.target.value); $('ncRoot').innerHTML = p.roots.map(r => `<option>${esc(r)}</option>`).join(''); }
  if (e.target.id === 'ncModel') { const op = OPTS[PK[byId[S.chatFid].prov]], mm = op.models.find(x => x.id === e.target.value), ef = $('ncEff'); if (ef && !ef.disabled) ef.innerHTML = '<option value="">기본</option>' + (mm ? mm.efforts : [...new Set(op.models.flatMap(x => x.efforts))]).map(v => `<option value="${v}">${EFF_L[v] || v}</option>`).join(''); }
  if (e.target.id === 'cvModel' || e.target.id === 'cvEff') { const c = convOf(V.cur[S.chatFid]); const m = $('cvModel'), ef = $('cvEff'); B.setChoice(c, m && !m.disabled ? m.value : null, ef && !ef.disabled ? ef.value : null).then(() => { $('cvChoice').textContent = `${c.choice.model || '계정 기본'} · ${c.choice.effort ? EFF_L[c.choice.effort] || c.choice.effort : '기본'}`; }).catch(x => showErr(x, c)); }
});

// ── 기존 화면과 잇기: 우편함 · 승인 수 · 오른쪽 목록 배지 · 빠른 지시 ─────────────────
const inboxActs = (c, m) => { const k = m.data.option_kinds || {}, os = m.data.options || ['approve', 'deny'], yes = os.find(o => o === 'approve' || k[o] === 'allow_once'), no = os.find(o => o === 'deny' || k[o] === 'reject_once');
  return [[yes, '승인', ' primary'], [no, '거절', '']].filter(x => x[0]).map(([o, l, p]) => `<button class="btn sm${p}" type="button" data-apv="${esc(m.data.approval_key)}" data-dec="${esc(o)}" data-cid="${c.id}">${l}</button>`).join(''); };
const oInbox = ST.openInbox;
ST.openInbox = function () {
  oInbox();
  const list = chatPending();
  const html = `<div class="dsec"><h3>대화에서 온 승인 요청 ${list.length}개</h3>${list.length ? list.map(({ c, m }) => `<div class="letter"><h4>${esc(fOf(c).name)} · ${esc(m.text)}</h4><div class="meta">${m.data.command ? `명령 <code>${esc(m.data.command)}</code> · ` : ''}폴더 ${esc(c.work_folder)} · ${tm(m.created_at)}${m.data.demo ? ' · DEMO' : ''}</div><div class="acts">${inboxActs(c, m)}<button class="btn sm" type="button" data-openconv="${c.id}">대화 보기</button></div></div>`).join('') : '<p class="sm">없어요.</p>'}<p class="sm">승인하면 그 결과를 이어서 처리하려고 모델을 한 번 불러요. 모델 호출이 꺼져 있으면 먼저 켜야 해요.</p></div>${C.mode === 'live' ? '' : '<div class="dsec"><h3>데모 상태 머신 편지</h3></div>'}`;
  const b = $('drawerBody'), h = b.querySelector('.inbox-h'); if (h && h.nextElementSibling) h.nextElementSibling.insertAdjacentHTML('afterend', html);
};
const oCounts = ST.renderCounts;
ST.renderCounts = function () {
  oCounts(); const n = (ST.LIVE ? (ST.S.liveAppr || 0) : pending().length) + chatPending().length;
  $('apprN').textContent = n; $('mApprN').textContent = n || '';
  const mb = document.querySelector('[data-menu="inbox"] .badge'); if (mb) { mb.textContent = n; mb.hidden = !n; }
  $('apprBtn').classList.toggle('warn', n > 0);
};
const oPanel = ST.renderPanel;
ST.renderPanel = function () {
  oPanel();
  FR.filter(f => isCw(f) || f.prov === 'pickle').forEach(f => { const ds = document.querySelector(`.row[data-f="${f.id}"] .ds`), a = cwActivity(f); if (ds) ds.textContent = `${isCw(f) ? 'Crosswalk 연결' : '에이전트 연결 · 작업실 서버'} · ${a.last ? '마지막 활동 ' + dt(a.last) : '아직 활동 없음'}`; });
  ['muse', 'dots'].forEach(k => { const g = document.querySelector(`section[aria-label="${PROV[k].name} 그룹"] .note`); if (g) g.textContent = 'Crosswalk 연결 · 내가 보낼 때만 글이 가고, 답장 확인을 누를 때만 답을 읽어요. 상태·한도 조회는 없어요.'; });
  FR.forEach(f => { const r = document.querySelector(`.row[data-f="${f.id}"] .nm`); const n = N[f.id] || { done: 0 }, ap = chatPending().filter(x => x.c.fid === f.id).length; if (r && (ap || n.done)) r.insertAdjacentHTML('beforeend', `<span class="nb${ap ? ' ap' : ''}" title="${ap ? '승인 요청' : '작업 끝'}">${ap ? '승인 ' + ap : '끝 ' + n.done}</span>`); });
};
function prefill(f, text, projName) {
  const wrote = () => toast(`${f.name}와의 대화 창에 적어 뒀어요. 보내기를 눌러야 보내요.`);
  V.tab[f.id] = 'chat'; V.note['pre_' + f.id] = text;
  const pj = D.projects.find(p => p.name === projName);
  if (C.mode !== 'live' || !CHAT_P.includes(f.prov) || !pj) { V.wantProj = projName || null; select(f.id, false); openChat(f); wrote(); return; }
  // 그 프로젝트에서 쉬고 있는 대화를 이어 쓰고, 없으면 새로 만들어요 (만들기는 무료)
  const ex = D.convs.filter(c => c.fid === f.id && c.project_id === pj.id && !c.meeting_id && !BUSY_ST.includes(c.status)).sort((x, y) => y.updated_at.localeCompare(x.updated_at))[0];
  (ex ? Promise.resolve(ex) : B.createConv({ fid: f.id, project_id: pj.id, work_folder: pj.roots[0], mode: 'new' })).then(c => { select(f.id, false); openChat(f, c.id); wrote(); }).catch(showErr);
}
// ── 누구에게 맡길지 고르기: 남은 구독 한도만 비교해요 (AI 안 부름) ─────────────────
function pickFriend() {
  const ok = FR.filter(f => CHAT_P.includes(f.prov) && !cliMissing(f)), free = ok.filter(f => !D.convs.some(c => c.fid === f.id && BUSY_ST.includes(c.status)));
  const left = f => ST.roomLeft(f.prov), list = (free.length ? free : ok).slice().sort((a, b) => (left(b) == null ? 0.5 : left(b)) - (left(a) == null ? 0.5 : left(a)));
  const f = list[0]; if (!f) return null;
  return { f, why: left(f) == null ? '한도를 아직 몰라서 쉬고 있는 친구를 골랐어요' : `${PROV[f.prov].name} 구독이 ${left(f)}% 남아 가장 넉넉해요` };
}
// ── 내 AI 구독 한눈에 ──────────────────────────────────────────────────
const LOGIN_TIP = { codex: 'ChatGPT 계정으로 로그인', claude: 'claude.ai 구독 계정으로 로그인', agy: 'Google 계정으로 로그인' };
function openConn(keep) {
  const sc = $('drawer').scrollTop, r = (C.settings || {}).runner || {}, st = macState();
  const mac = { unknown: ['확인 중', ''], off: ['꺼져 있어요', START_TIP], watch: ['켜짐 · 보기만', CHAT_TIP], on: ['켜짐 · 채팅 가능', '내가 보낸 것만 실행해요.'] }[st];
  const card = k => {
    const p = PROV[k], fs = FR.filter(f => f.prov === k), miss = r.clis && r.clis[CLI_OF[k]] === false, known = r.clis && CLI_OF[k] in r.clis;
    const left = ST.roomLeft(k), state = st !== 'on' ? 'Mac 연결 필요' : miss ? 'Mac에 설치 안 됨' : left === 0 ? '한도 다 씀' : '사용 가능';
    return `<div class="dsec sub"><h3><span class="pdot" style="background:${p.color}"></span>${esc(p.name)}<span class="st st-${state === '사용 가능' ? 'work' : 'off'}"><i></i>${state}</span></h3>
      <dl class="kv"><dt>맡은 친구</dt><dd>${fs.map(f => esc(f.name)).join(', ')}</dd><dt>남은 한도</dt><dd>${left == null ? '아직 몰라요' + (k === 'claude' ? ' · 하치와레가 일할 때 Claude가 알려 주면 보여요' : '') : `<b>${left}%</b>`}</dd><dt>계정</dt><dd>구독 계정으로만 써요 · API 과금 키는 막아요</dd>${known && miss ? `<dt>준비</dt><dd><span class="mono">${CLI_OF[k]}</span> 설치 후 ${LOGIN_TIP[k]}</dd>` : ''}</dl>
      <div class="acts"><button type="button" class="btn sm" data-talk="${fs[0].id}">${esc(fs[0].name)}와 대화</button></div></div>`;
  };
  const out = k => { const fs = FR.filter(f => f.prov === k), f = fs[0], s2 = k === 'pickle' ? ((C.settings || {}).agent_link_enabled ? '에이전트 연결 켜짐' : '에이전트 연결 꺼짐') : 'Crosswalk · ' + (CW_STATE[cwCard(f).state] || ['—'])[0];
    return `<li><b>${esc(PROV[k].name)}</b> · ${fs.map(x => esc(x.name)).join(', ')} · ${esc(s2)} <button type="button" class="lnk" data-talk="${f.id}">열기</button></li>`; };
  openDrawer(`<h2 class="inbox-h">내 AI 구독</h2><p class="sm">구독 중인 AI를 여기서 한 번에 봐요. 이 화면을 열어도 모델은 부르지 않아요.</p>
    <div class="dsec"><h3>내 Mac<span class="st st-${st === 'on' ? 'work' : 'off'}"><i></i>${mac[0]}</span></h3>${mac[1] ? `<p class="sm">${mac[1]}</p>` : ''}${r.seen_at ? `<p class="sm">마지막 연결 ${dt(r.seen_at)}</p>` : ''}</div>
    ${CHAT_P.map(card).join('')}
    <div class="dsec"><h3>바깥 서비스</h3><ul class="evs">${['muse', 'dots', 'pickle'].map(out).join('')}</ul><p class="sm">상태와 한도를 알려 주는 공식 방법이 없어서 보여 주지 않아요.</p></div>
    <div class="dsec"><h3>화면</h3><label class="ck"><input type="checkbox" id="rmSw"${document.documentElement.classList.contains('rm') ? ' checked' : ''}> 모션 줄이기</label><div class="acts" style="margin-top:8px"><button type="button" class="btn sm" id="toCalls">모델 호출 설정</button></div></div>`, 'conn');
  if (keep === true) $('drawer').scrollTop = sc;
  $('rmSw').onchange = e => { document.documentElement.classList.toggle('rm', e.target.checked); store.set('rm', e.target.checked); };
  $('toCalls').onclick = () => openCalls();
  document.querySelectorAll('[data-talk]').forEach(b => b.onclick = () => { V.tab[b.dataset.talk] = 'chat'; select(b.dataset.talk); });
}
function openTasks() {
  const list = D.convs.slice().sort((a, b) => b.updated_at.localeCompare(a.updated_at)), busy = list.filter(c => BUSY_ST.includes(c.status)), bad = list.filter(c => c.status === 'failed').slice(0, 5), rest = list.filter(c => !busy.includes(c) && !bad.includes(c)).slice(0, 8);
  const row = c => { const f = fOf(c); return f ? `<li><button type="button" data-openconv="${c.id}">${portrait(f, 'mav')}<span><b>${esc(f.name)} · ${esc(short(convTitle(c)))}</b><span class="sm">${stLabel[c.status]} · ${esc(projOf(c).name)} · ${dt(c.updated_at)}</span></span></button></li>` : ''; };
  const sec = (t, l) => `<div class="dsec"><h3>${t} ${l.length}개</h3>${l.length ? `<ul class="hl">${l.map(row).join('')}</ul>` : '<p class="sm">없어요.</p>'}</div>`;
  openDrawer(`<h2 class="inbox-h">업무</h2><p class="sm">내가 맡긴 일이 어디까지 왔는지 보여요.</p>${sec('지금 하는 일', busy)}${bad.length ? sec('실패한 일', bad) : ''}${sec('최근 대화', rest)}`, 'tasks');
}
function manager() {
  const busy = D.convs.filter(c => BUSY_ST.includes(c.status)).length, ap = chatPending().length + (S.liveAppr || 0);
  return `프로젝트 ${D.projects.length} · 진행 중 ${busy} · 승인 대기 ${ap}`;
}

// ── 메뉴 · 시작 ──────────────────────────────────────────────────────────
window.NyangChat = {
  menu(id) { if (id === 'meeting') { openMeeting(V.meet); return true; } if (id === 'projects') { openHistory(); return true; } if (id === 'import') { openImport(); return true; } if (id === 'calls') { openCalls(); return true; } return false; },
  prefill, pickFriend, manager, conn: () => openConn(), tasks: openTasks, history: () => openHistory(),
  refresh: () => Promise.all([readMac(), liveState()]),
  // 자동 시험용 읽기 창구 (상태를 바꾸지 않아요)
  _t: { D: () => D, C, V, N, Http, parseTranscript, inRoots, OPTS, B: () => B },
};
$('mcBtn').onclick = () => openCalls();
$('stopBtn').onclick = estop;
const wantLive = LIVE_OK && store.get('chat.mode', 'live') === 'live';
if (wantLive) { C.mode = 'live'; B = Http; }
B.init().catch(x => { if (B === Http && NEED_LOGIN.includes(x.code)) { C.needPair = true; return; } if (B === Http) { C.down = x; return; } }).then(() => {
  if (C.needPair) { openLogin(false); return; }
  if (C.down) { openDown(C.down); return; }
  C.ready = true; syncProjects(); macSync();
  if (B === Http) { pollNotes(true); liveState(true); setInterval(() => { if (!document.hidden) { pollNotes(); liveState(); } }, 20000); }
  syncTop(); renderCounts(); renderPanel(); FR.forEach(badge);
  // 첫 화면에서는 아무 대화도 시작하지 않아요. 남아 있던 승인 대기만 편지로 보여 줘요.
  chatPending().forEach(({ c }) => { const f = fOf(c); if (f && f.el) { badge(f); } });
});
setInterval(syncTop, 30000);
})();
