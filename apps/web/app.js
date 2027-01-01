/* 냥's 작업실 시안 — 데모 상태 머신과 화면. 실제 세션·계정과 연결되어 있지 않습니다. */
{
const A = window.Art, P = A.P, ZS = A.ZS;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const NS = 'http://www.w3.org/2000/svg';
const T0 = Date.now();
const ago = m => new Date(T0 - m * 60000);
const hm = d => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
const md = d => `${d.getMonth() + 1}/${d.getDate()} ${hm(d)}`;
const store = { get(k, v) { try { const s = localStorage.getItem('nyang.' + k); return s == null ? v : JSON.parse(s); } catch (e) { return v; } }, set(k, v) { try { localStorage.setItem('nyang.' + k, JSON.stringify(v)); } catch (e) {} } };
// 작업실 서버가 이 화면을 내보낼 때(claude.ai 시안이 아닐 때)는 라이브: 데모 값은 하나도 그리지 않고 서버 값만 그려요.
const LIVE = /^https?:$/.test(location.protocol) && !/(^|\.)(claude\.ai|claude\.site|claudeusercontent\.com)$/.test(location.hostname) && !/[?&]demo=1\b/.test(location.search) && typeof fetch === 'function' && store.get('chat.mode', 'live') === 'live';
const reduced = () => document.documentElement.classList.contains('rm') || matchMedia('(prefers-reduced-motion: reduce)').matches;

// ── 데모 데이터 ─────────────────────────────────────
const PROV = {
  codex: { name: 'Codex', color: '#2FB57E', mode: 'auto', modeL: '데모 연결 · 로컬 Runner' },
  claude: { name: 'Claude Code', color: '#EE8458', mode: 'auto', modeL: '데모 연결 · hooks' },
  agy: { name: 'Google Antigravity', color: '#4C8DF0', mode: 'auto', modeL: '데모 연결 · CLI' },
  muse: { name: 'Muse', color: '#9B7BEA', mode: 'manual', modeL: '수동 연결' },
  pickle: { name: 'Pickle', color: '#E7A23B', mode: 'manual', modeL: '수동 연결' },
  dots: { name: 'ChatGPT Dots', color: '#2AAFA2', mode: 'manual', modeL: '수동 연결' },
};
const CAPS = ['OBSERVE', 'DISPATCH', 'APPROVE', 'CANCEL', 'RESUME', 'QUOTA', 'CONTEXT', 'IMPORT', 'DEEP_LINK'];
const CAPL = { OBSERVE: '상태 보기', DISPATCH: '지시', APPROVE: '승인', CANCEL: '취소', RESUME: '재개', QUOTA: '한도', CONTEXT: '기억 주머니', IMPORT: '결과 가져오기', DEEP_LINK: '원본 열기' };
const CAPV = {
  codex: { OBSERVE: 'demo', DISPATCH: 'demo', APPROVE: 'demo', CANCEL: 'unv', RESUME: 'unv', QUOTA: 'demo', CONTEXT: 'demo', IMPORT: 'no', DEEP_LINK: 'unv' },
  claude: { OBSERVE: 'demo', DISPATCH: 'unv', APPROVE: 'demo', CANCEL: 'unv', RESUME: 'unv', QUOTA: 'unv', CONTEXT: 'demo', IMPORT: 'no', DEEP_LINK: 'unv' },
  agy: { OBSERVE: 'unv', DISPATCH: 'unv', APPROVE: 'unv', CANCEL: 'unv', RESUME: 'unv', QUOTA: 'demo', CONTEXT: 'demo', IMPORT: 'no', DEEP_LINK: 'unv' },
  muse: { OBSERVE: 'no', DISPATCH: 'man', APPROVE: 'no', CANCEL: 'no', RESUME: 'no', QUOTA: 'no', CONTEXT: 'no', IMPORT: 'man', DEEP_LINK: 'man' },
  pickle: { OBSERVE: 'no', DISPATCH: 'man', APPROVE: 'no', CANCEL: 'no', RESUME: 'no', QUOTA: 'no', CONTEXT: 'no', IMPORT: 'man', DEEP_LINK: 'man' },
  dots: { OBSERVE: 'no', DISPATCH: 'man', APPROVE: 'no', CANCEL: 'no', RESUME: 'no', QUOTA: 'no', CONTEXT: 'no', IMPORT: 'man', DEEP_LINK: 'man' },
};
const CAPN = { demo: '데모', unv: '실기기 확인 전', no: '공식 경로 없음', man: '수동', real: '내 Mac에서 확인' };
// 백엔드 작업에서 내 Mac의 Codex로 확인한 모양 (12/29 관측, 세션 번호는 가명). 실시간 값이 아니에요.
const REAL = {
  at: '2026-12-29T06:13:54Z', model: 'gpt-6.2-sol (관측값)',
  sess: [['thr_real_01', '2026-12-29T05:40:53Z'], ['thr_real_02', '2026-12-27T10:12:36Z'], ['thr_real_03', '2026-12-27T10:06:58Z'], ['thr_real_04', '2026-12-27T09:51:15Z'], ['thr_real_05', '2026-12-27T09:29:35Z']].map(([ref]) => ({ ref, st: '대기', ctx: '—' })),
  quota: { src: 'account/rateLimits', q: 'verified', real: true, w5h: [{ l: '계정 전체', r: 62, at: '2026-12-29T10:03:55Z' }], week: [{ l: '계정 전체', r: 94, at: '2027-01-05T05:03:55Z' }] },
  caps: { OBSERVE: 'real', DISPATCH: 'unv', APPROVE: 'unv', CANCEL: 'unv', RESUME: 'unv', QUOTA: 'real', CONTEXT: 'unv', IMPORT: 'unv', DEEP_LINK: 'no' },
};
const PROJECTS = ['AIMON', 'AIMON CONCEPT', '내신의 결', '냥핸드/Second Brain', '공모전', '마케팅·부수입'];

const SPOT = {
  chiiDesk: { x: 3.0, y: 3.5, room: 'dev' }, hachiDesk: { x: 6.6, y: 3.5, room: 'dev' }, hachiSide: { x: 5.3, y: 4.2, room: 'dev' },
  usagiDev: { x: 1.8, y: 7.0, room: 'dev' }, meetA: { x: 1.9, y: 13.6, room: 'meet' }, meetB: { x: 4.2, y: 13.6, room: 'meet' },
  restA: { x: 8.1, y: 10.1, room: 'rest' }, restB: { x: 9.8, y: 10.1, room: 'rest' }, tower: { x: 0.9, y: 14.2, z: 1.56, room: 'meet' },
  doraDesk: { x: 12.6, y: 3.6, room: 'make' }, hamDesk: { x: 17.7, y: 3.8, room: 'make' }, momoDesk: { x: 14.3, y: 9.5, room: 'lab' }, foxSpot: { x: 21.0, y: 14.4, room: 'lab' },
};
const HUB = { dev: { x: 4.8, y: 7.0 }, meet: { x: 4.6, y: 9.7 }, rest: { x: 6.6, y: 11.2 }, make: { x: 10.6, y: 4.8 }, lab: { x: 13.4, y: 9.0 } };

const AP = (title, scope, risk) => ({ title, scope, risk });
const FR = [
  { id: 'chii', name: '치이카와', prov: 'codex', skin: 'bean', role: '개발 · 기능 구현 · 테스트', persona: '성실하고 조용해요. 테스트가 통과하면 작은 점프를 해요.', project: 'AIMON', home: 'chiiDesk', speed: 2.0,
    ctx: { v: '기억 42%', s: '84k / 200k 토큰', q: 'verified', note: '현재 세션 입력 맥락 ÷ 공급자가 알려 준 창 크기' },
    sess: [{ ref: 'codex-thread-a1', st: '진행 중', ctx: '42%' }],
    out: ['변경 파일 3개 (diff 보기는 연결 후)', '테스트 결과 14/14'],
    script: [
      { st: 'typing', b: '출석 화면 수정 중', d: 10, ev: '파일 3개 수정 시작' },
      { st: 'testing', b: '테스트 실행 중 · 12/14', d: 7, ev: '테스트 실행' },
      { st: 'happy', b: '테스트 14개 통과', d: 3.2, ev: '테스트 14개 통과' },
      { st: 'handoff', to: 'hachiSide', b: '검수 서류 전달', d: 4, ev: '하치와레에게 검수 인수인계' },
      { st: 'typing', to: 'chiiDesk', b: '다음: 알림 문구 정리', d: 10 },
      { st: 'waiting', b: '승인 필요 · 명령 실행', sticky: true, ap: AP('명령 실행 승인', '작업 폴더 안에서 테스트 명령 1회 실행', '낮음 · 읽기와 테스트만'), ev: '명령 실행 승인 요청', kind: 'wait' },
      { st: 'typing', b: '승인 받은 테스트 실행', d: 8 },
      { st: 'meeting', to: 'meetB', b: '회의실에서 설계 확인', d: 9, ev: '회의실에서 설계 확인' },
      { st: 'typing', to: 'chiiDesk', b: '회의 결과 반영 중', d: 10 },
    ] },
  { id: 'hachi', name: '하치와레', prov: 'claude', skin: 'sodacat', role: '설계 · 개발 · 코드 검수', persona: '차분하고 친절해요. 검수 서류를 들고 다녀요.', project: 'AIMON', home: 'hachiDesk', speed: 2.0,
    ctx: { v: '61k 토큰', s: '창 크기 확인 전이라 %는 숨김', q: 'derived', note: '공급자가 창 크기를 알려 주지 않으면 토큰 수만 보여 줘요' },
    sess: [{ ref: 'claude-session-b7', st: '승인 대기', ctx: '61k 토큰' }],
    out: ['검수 의견 3개', '설계 메모 1건'],
    script: [
      { st: 'waiting', b: '승인 필요 · 파일 쓰기', sticky: true, ap: AP('파일 쓰기 승인', 'src/auth 폴더 안 파일 2개 수정', '보통 · 코드 변경') },
      { st: 'reviewing', b: '치이카와 코드 검수 중', d: 11, ev: '코드 검수 시작' },
      { st: 'reading', b: '설계 문서 읽는 중', d: 8 },
      { st: 'meeting', to: 'meetA', b: '회의실에서 설계 확인', d: 9 },
      { st: 'reviewing', to: 'hachiDesk', b: '검수 의견 정리 중', d: 10, ev: '검수 의견 3개 남김' },
    ] },
  { id: 'usagi', name: '우사기', prov: 'agy', skin: 'bunny', role: '병렬 개발 · 조사 · 자동화', persona: '활발하고 걸음이 빨라요. 장치 앞에서 집중해요.', project: '내신의 결', home: 'usagiDev', speed: 3.4,
    ctx: { v: '3 세션', s: '세션마다 따로', q: 'verified', note: '세션별 기억 주머니는 각각, 한도는 계정·모델군 값 하나' },
    sess: [{ ref: 'agy-1 조사', st: '진행 중', ctx: '12%' }, { ref: 'agy-2 자동화', st: '진행 중', ctx: '38%' }, { ref: 'agy-3 정리', st: '대기', ctx: '—' }],
    out: ['조사 메모 2건', '자동화 스크립트 초안'],
    script: [
      { st: 'tool', b: '자료 수집 도구 실행 중', d: 8, ev: '조사 도구 실행' },
      { st: 'reading', b: '수집 결과 읽는 중', d: 6 },
      { st: 'testing', b: '자동화 스크립트 테스트', d: 6 },
      { st: 'failed', b: '테스트 2개 실패 · 원인 확인', d: 5, ev: '테스트 2개 실패', kind: 'bad' },
      { st: 'typing', b: '실패한 부분 고치는 중', d: 7 },
      { st: 'rest', to: 'restB', b: 'Claude·GPT 계열 한도 소진', d: 16, ev: '한도 소진 · 휴게실에서 리셋 기다림', kind: 'rest' },
      { st: 'tool', to: 'usagiDev', b: '(데모) 리셋 뒤 다시 시작', d: 8, ev: '한도 리셋 뒤 작업 다시 시작 (데모)' },
    ] },
  { id: 'momo', name: '모몽가', prov: 'pickle', skin: 'squirrel', role: '비서 · 개인 업무', persona: '애교가 많아요. 승인 편지를 전해 주는 걸 좋아해요.', project: '공모전', home: 'momoDesk', sync: 95, out: ['공모전 마감 정리 (수동 가져오기)'] },
  { id: 'dora', name: '도라미', prov: 'muse', skin: 'sheep', role: '기획 · 운영', persona: '꼼꼼하게 업무를 정리해요.', project: '마케팅·부수입', home: 'doraDesk', sync: 520, out: ['주간 콘텐츠 계획 (수동 가져오기)'] },
  { id: 'ham', name: '햄토리', prov: 'muse', skin: 'chick', role: '콘텐츠 · 마케팅', persona: '부지런하게 아이디어를 찾아요.', project: '마케팅·부수입', home: 'hamDesk', sync: 520, out: ['카드뉴스 아이디어 5개 (수동 가져오기)'] },
  { id: 'fox', name: '여우', prov: 'dots', skin: 'fox', role: '연구 · 장기 프로젝트', persona: '조용한 전문 연구원이에요.', project: '냥핸드/Second Brain', home: 'foxSpot', sync: 30, out: ['리서치 메모 1건 (수동 가져오기)'] },
];
const MASCOT = { id: 'meringue', name: '머랭', prov: null, skin: 'meringue', role: '사장님 대리 · 알림 안내', persona: '사장님 대신 알림을 전해 주는 마스코트예요. 실제 반려묘 사진을 주시면 그 모습으로 다시 그릴 수 있어요.', home: 'tower', speed: 1.6,
  script: [{ st: 'idle', b: null, d: 14 }, { st: 'rest', b: null, d: 12 }] };
const ALL = [...FR, MASCOT];
const byId = Object.fromEntries(ALL.map(f => [f.id, f]));
FR.filter(f => PROV[f.prov].mode === 'manual').forEach(f => { f.script = [{ st: 'manual', b: '수동 연결', sticky: true }]; f.ctx = { v: '—', s: '조회 미지원', q: 'na', note: '외부 서비스 · 자동 상태 조회 미지원' }; f.sess = []; });

const QUOTA = {
  codex: { src: 'account/rateLimits/read', q: 'verified', obs: 2, w5h: [{ l: '계정 전체', r: 64, reset: 130 }], week: [{ l: '계정 전체', r: 31, resetAt: [3, 9] }] },
  claude: { src: 'statusline 한도 필드', q: 'stale', obs: 32, w5h: [{ l: '계정 전체', r: 22, reset: 65 }], week: [{ l: '계정 전체', r: 70, resetAt: [5, 13] }] },
  agy: { src: 'agy usage --json', q: 'verified', obs: 4, w5h: null, week: [{ l: 'Gemini 계열', r: 85, resetAt: [4, 9] }, { l: 'Claude·GPT 계열', r: 0, resetAt: [1, 9] }] },
  muse: { na: true }, pickle: { na: true }, dots: { na: true },
};
const PK = { codex: 'codex', claude_code: 'claude', antigravity: 'agy', muse: 'muse', pickle: 'pickle', chatgpt_dots: 'dots' };
if (LIVE) {
  Object.keys(PROV).forEach(k => { PROV[k].modeL = PROV[k].mode === 'auto' ? '서버 확인 전' : 'Crosswalk·연결 상태는 친구 창에서'; });
  Object.keys(CAPV).forEach(k => Object.keys(CAPV[k]).forEach(c => { if (CAPV[k][c] === 'demo') CAPV[k][c] = 'unv'; }));
  CAPN.real = '돼요'; CAPN.unv = '아직 안 돼요';
  Object.assign(CAPV.codex, { OBSERVE: 'real', DISPATCH: 'real', APPROVE: 'real', CANCEL: 'real', RESUME: 'real', QUOTA: 'real', IMPORT: 'real' });
  Object.assign(CAPV.claude, { OBSERVE: 'real', DISPATCH: 'real', APPROVE: 'real', CANCEL: 'real', RESUME: 'real', QUOTA: 'real', IMPORT: 'real' });
  Object.assign(CAPV.agy, { DISPATCH: 'real', APPROVE: 'real', CANCEL: 'real', RESUME: 'real', QUOTA: 'real' });
  Object.keys(QUOTA).forEach(k => { QUOTA[k] = { live: true, status: 'pending' }; });
  ALL.forEach(f => {
    f.script = [{ st: PROV[f.prov] && PROV[f.prov].mode === 'manual' ? 'manual' : 'offline', b: '서버 확인 전', sticky: true }];
    if (!f.prov) f.script = [{ st: 'idle', b: null, sticky: true }];
    f.ctx = { v: '—', s: '—', q: 'na', note: '서버가 알려 주기 전이에요' }; f.sess = []; f.out = []; f.sync = null;
  });
}
const STM = {
  typing: ['작업 중', 'work'], reading: ['읽는 중', 'work'], testing: ['테스트 중', 'work'], tool: ['도구 실행 중', 'work'], reviewing: ['검수 중', 'work'],
  handoff: ['인수인계', 'work'], meeting: ['회의 중', 'work'], happy: ['완료', 'work'], waiting: ['승인 대기', 'wait'], failed: ['실패', 'bad'],
  rest: ['한도 휴식', 'rest'], offline: ['연결 끊김', 'off'], manual: ['수동 연결', 'man'], idle: ['대기', 'off'], notify: ['알림', 'wait'],
};
const BUBC = { work: ['#FFFFFF', '#E9DFE5', '#2FB57E'], wait: ['#FFF5EA', '#F6CFA4', '#E8892C'], rest: ['#FFFFFF', '#E9DFE5', '#4C8DF0'], bad: ['#FFF1F5', '#F5BACB', '#E0466F'], off: ['#FFFFFF', '#E9DFE5', '#A79EA9'], man: ['#FFFFFF', '#E9DFE5', '#9B7BEA'], info: ['#FFF0F5', '#F8C3D4', '#FF7FA6'] };
const MOOD = { happy: 'happy', rest: 'sleep', waiting: 'worry', failed: 'sad' };

// ── 상태 ─────────────────────────────────────────
const S = { sel: null, room: null, proj: store.get('proj', '전체'), win: store.get('win', '5h'), sleep: false, paused: false, events: [], approvals: [], cool: 0, cam: null, compact: false, replay: false };
ALL.forEach(f => { const sp = SPOT[f.home]; f.pos = { x: sp.x, y: sp.y, z: sp.z || 0 }; f.room = sp.room; f.i = 0; f.st = 'idle'; f.b = null; f.timer = 0; f.walking = false; f.target = { ...f.pos }; });

// ── 장면 ─────────────────────────────────────────
const svg = $('scene');
const sc = A.scene();
const LBL = { dev: [5.6, 6.4], make: [21.0, 5.3], lab: [16.5, 15.0], meet: [2.6, 8.8], rest: [8.0, 14.8] };
const labels = A.ROOMS.map(r => {
  const [x, y] = P(...LBL[r.id]);
  const w = textW(r.name) * 1.0 + 30;
  return `<g class="room-label" transform="translate(${x} ${y})"><rect x="${-w / 2}" y="-10.5" width="${w}" height="24" rx="12" fill="rgba(90,50,75,.06)"/><rect x="${-w / 2}" y="-12" width="${w}" height="24" rx="12" fill="#FFFFFF" stroke="#EADFE5"/><circle cx="${-w / 2 + 13}" cy="0" r="3.6" fill="${r.dot}"/><text x="${7}" y="4.4" text-anchor="middle">${r.name}</text></g>`;
}).join('');
svg.innerHTML = `<defs></defs><g id="world">${sc.back}${sc.floors}<g id="furn">${A.partitions()}${A.furniture()}</g>${labels}<g id="chars"></g></g>`;
const charsG = $('chars');

function sp(f) { const [x, y] = P(f.target.x, f.target.y, f.target.z); return [x, y]; }
function textW(t) { let w = 0; for (const c of t) w += c.charCodeAt(0) > 0x1100 ? 12.6 : 7.2; return w; }

const SC = 1.25;   // 방 안 캐릭터 배율
const hOf = f => (f.sheet ? SP_BOX * f.sheet.ay * 0.82 : f.custom ? 64 : A.SKINS[f.skin].h);
const customImg = (f, box = 66) => `<image href="${esc(f.custom)}" x="${-box / 2}" y="${-box}" width="${box}" height="${box}" preserveAspectRatio="xMidYMax meet"/>`;
function skinMarkup(f, st) { return f.sheet ? spriteSvg(f.sheet, spState(f.sheet, st, f.walking).seq[0] || 0, SP_BOX) : f.custom ? customImg(f) : A.SKINS[f.skin].draw(MOOD[st] || (st === 'offline' ? 'sleep' : 'normal')); }
const portrait = (f, cls, st = f.st) => `<svg class="${cls}" viewBox="-38 -74 76 80" aria-hidden="true">${f.sheet ? spriteSvg(f.sheet, f.sheet.states.idle.seq[0] || 0, 76, 'sprp') : f.custom ? customImg(f, 70) : A.SKINS[f.skin].draw(st === 'rest' ? 'sleep' : MOOD[st] || 'normal')}</svg>`;
function bubbleMarkup(f) {
  if (!f.b && f.st !== 'waiting') return '';
  const kind = f.id === 'meringue' ? 'info' : STM[f.st][1];
  const [fill, stroke, dot] = BUBC[kind];
  if (S.compact) {
    if (kind === 'man') { f.bw = 0; return ''; }
    f.bw = 24; f.bh = 30;
    const icon = kind === 'wait' ? `<text x="0" y="5" text-anchor="middle" font-size="14" font-weight="700" fill="${dot}">!</text>` : `<circle r="4.5" fill="${dot}"/>`;
    return `<g class="bub-pin"><circle cx="0" cy="-14" r="11" fill="rgba(90,50,75,.08)"/><circle cx="0" cy="-16" r="11" fill="${fill}" stroke="${stroke}" stroke-width="1.4"/><g transform="translate(0 -16)">${icon}</g></g>`;
  }
  const t = f.b || '승인 필요';
  const w = Math.round(textW(t) + (kind === 'wait' ? 34 : 28)), h = 26;
  f.bw = w; f.bh = h + 6;
  const cy = -6 - h / 2;
  const icon = kind === 'wait' ? `<circle cx="${-w / 2 + 14}" cy="${cy}" r="7.5" fill="${dot}"/><text x="${-w / 2 + 14}" y="${cy + 4.2}" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">!</text>` : `<circle cx="${-w / 2 + 12}" cy="${cy}" r="4" fill="${dot}"/>`;
  return `<g class="bub-pin"><rect x="${-w / 2}" y="${-4 - h}" width="${w}" height="${h}" rx="13" fill="rgba(90,50,75,.08)"/><rect class="bg" x="${-w / 2}" y="${-6 - h}" width="${w}" height="${h}" rx="13" fill="${fill}" stroke="${stroke}" stroke-width="1.2"/><path d="M-5.5 -6.6 L0 -0.5 L5.5 -6.6" fill="${fill}" stroke="${stroke}" stroke-width="1.2" stroke-linejoin="round"/><path d="M-4.6 -6.8 H4.6" stroke="${fill}" stroke-width="2.4"/>${icon}<text class="bt" x="${-w / 2 + (kind === 'wait' ? 26 : 21)}" y="${cy + 4.3}" fill="#3A333B">${esc(t)}</text></g>`;
}
function tagMarkup(f) {
  const w = textW(f.name) * 0.92 + (f.prov ? 24 : 14);
  const dot = f.prov ? `<circle cx="${-w / 2 + 10}" cy="0" r="3.6" fill="${PROV[f.prov].color}"/>` : '';
  return `<rect x="${-w / 2}" y="-7.5" width="${w}" height="18" rx="9" fill="rgba(90,50,75,.07)"/><rect class="t" x="${-w / 2}" y="-9" width="${w}" height="18" rx="9" fill="#FFFFFF" stroke="#EADFE5"/>${dot}<text x="${f.prov ? 5 : 0}" y="4" text-anchor="middle">${esc(f.name)}</text>`;
}
function buildChars() {
  charsG.innerHTML = ALL.map(f => `<g class="ch" id="ch-${f.id}" data-id="${f.id}" tabindex="0" role="button"><ellipse class="ring" cx="0" cy="-1" rx="30" ry="12"/><ellipse cx="0" cy="-1" rx="20" ry="6.5" fill="rgba(120,70,100,.14)"/><g class="fig"><g transform="scale(${SC})"><g class="flipw"><g class="bodyw"></g></g><g class="prop"></g></g></g><g class="tag" transform="translate(0 14)">${tagMarkup(f)}</g><g class="bub"></g></g>`).join('');
  ALL.forEach(f => { f.el = $('ch-' + f.id); paint(f); place(f, 0); });
}
function paint(f) {
  const el = f.el; if (!el) return;
  el.setAttribute('class', `ch st-${f.st}${f.sheet ? ' sprite' + Object.keys(f.sheet.motion || {}).filter(k => f.sheet.motion[k]).map(k => ' spm-' + k).join('') : ''}${f.walking ? ' walking' : ''}${S.sel === f.id ? ' sel' : ''}${dimmed(f) ? ' dim' : ''}`);
  const key = (f.sheet ? f.sheet.url + ':' + (f.walking ? 'walk' : f.st) : f.custom ? f.custom.length + ':' + f.custom.slice(-24) : f.skin) + '|' + (f.sheet ? '' : MOOD[f.st] || f.st);
  if (f._k !== key) { el.querySelector('.bodyw').innerHTML = skinMarkup(f, f.st); f._k = key; f._t0 = performance.now(); f._k2 = null; }
  const fl = f.sheet && !f.sheet.faceRight ? -(f.face || 1) : (f.face || 1);
  el.querySelector('.flipw').setAttribute('transform', fl < 0 ? 'scale(-1 1)' : '');
  el.querySelector('.prop').innerHTML = A.prop(f.st, hOf(f));
  el.querySelector('.bub').innerHTML = bubbleMarkup(f);
  const st = STM[f.st] ? STM[f.st][0] : '';
  el.setAttribute('aria-label', `${f.name}${f.prov ? ', ' + PROV[f.prov].name : ', 마스코트'}, ${st}${f.b ? ', ' + f.b : ''}. 눌러서 상세 보기`);
  layoutBubbles();
}
function place(f, dur) {
  const [x, y] = P(f.target.x, f.target.y, f.target.z);
  f.el.style.setProperty('--walk', (reduced() ? 0 : dur) + 's');
  f.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
}
function depthSort() { [...ALL].sort((a, b) => sp(a)[1] - sp(b)[1]).forEach(f => charsG.appendChild(f.el)); }
// 말풍선 겹침 줄이기: 앞쪽(아래) 친구부터 놓고, 겹치면 위로 올림
function layoutBubbles() {
  const placed = [], k = S.k || 1;
  ALL.forEach(f => {
    if (!f.el) return;
    f.el.querySelector('.tag').setAttribute('transform', `translate(0 14) scale(${k.toFixed(3)})`);
    if (!S.compact) { const [x, y] = sp(f), tw = (textW(f.name) * 0.92 + 24) * k; placed.push({ x: x - tw / 2, y: y + 14 - 9 * k, w: tw, h: 18 * k }); }
  });
  [...ALL].filter(f => f.el && (f.b || f.st === 'waiting') && f.bw !== 0).sort((a, b) => sp(b)[1] - sp(a)[1]).forEach(f => {
    const [x, y] = sp(f), top = hOf(f) * SC + 4;
    const w = (f.bw || 100) * k, h = (f.bh || 32) * k;
    let r = { x: x - w / 2, y: y - top - h, w, h }, dy = 0;
    for (let i = 0; i < 6; i++) {
      const hit = placed.find(p => r.x < p.x + p.w + 4 && r.x + r.w + 4 > p.x && r.y < p.y + p.h && r.y + r.h > p.y);
      if (!hit) break;
      const up = r.y + r.h - hit.y + 3; dy -= up; r = { ...r, y: r.y - up };
    }
    placed.push(r);
    f.el.querySelector('.bub').setAttribute('transform', `translate(0 ${(dy - top).toFixed(1)}) scale(${k.toFixed(3)})`);
  });
}
const dimmed = f => (S.proj !== '전체' && f.project && f.project !== S.proj) || (S.room && SPOT[f.home].room !== S.room && f.room !== S.room);

// ── 상태 머신 ───────────────────────────────────────
function setSt(f, st, b) { f.st = st; f.b = b; paint(f); renderPanel(); if (S.sel === f.id && !$('drawer').hidden && S.drawer === 'friend') openFriend(f.id, true); }
function next(f) {
  clearTimeout(f.timer);
  if (S.paused || f.forced || (S.sleep && isLocal(f))) { f.timer = setTimeout(() => next(f), 1500); return; }
  const s = f.script[f.i % f.script.length]; f.i++;
  const go = () => {
    setSt(f, s.st, s.b);
    if (s.ev) addEvent(f, s.ev, s.kind || STM[s.st][1]);
    if (s.ap) newApproval(f, s.ap);
    if (s.st === 'happy' && f.id === 'chii') heart(f);
    if (!s.sticky) f.timer = setTimeout(() => next(f), s.d * 1000);
  };
  if (s.to && (SPOT[s.to].x !== f.target.x || SPOT[s.to].y !== f.target.y)) walkTo(f, s.to, s, go); else go();
}
function walkTo(f, key, s, cb) {
  const t = SPOT[key], path = [];
  if (t.room !== f.room) { path.push(HUB[f.room], HUB[t.room]); }
  path.push({ x: t.x, y: t.y, z: t.z || 0 });
  f.walking = true; f.st = s.st === 'rest' ? 'idle' : s.st; f.b = s.st === 'rest' ? '휴게실로 이동' : s.b; paint(f);
  let i = 0;
  const stepOne = () => {
    if (i >= path.length) { f.walking = false; f.room = t.room; depthSort(); cb(); return; }
    const p = path[i++], dx = p.x - f.target.x, dy = p.y - f.target.y, dist = Math.hypot(dx, dy), dur = reduced() ? 0 : dist / f.speed;
    const sdx = (p.x - p.y) - (f.target.x - f.target.y); if (Math.abs(sdx) > 0.05) { f.face = sdx < 0 ? -1 : 1; paint(f); }
    f.target = { x: p.x, y: p.y, z: p.z || 0 }; place(f, dur); layoutBubbles();
    setTimeout(() => { depthSort(); stepOne(); }, dur * 1000 + 30);
  };
  stepOne();
}
const isLocal = f => f.prov && PROV[f.prov].mode === 'auto';
function heart(f) {
  const [x, y] = sp(f), g = document.createElementNS(NS, 'g');
  g.setAttribute('transform', `translate(${x} ${y - hOf(f) * SC - 6})`);
  g.innerHTML = `<path class="heart" d="M0 6 C-10 -2 -8 -10 -3 -10 C-1 -10 0 -8 0 -7 C0 -8 1 -10 3 -10 C8 -10 10 -2 0 6 Z" fill="#F3A5B5" stroke="#5B4E45" stroke-width="1.3"/>`;
  $('world').appendChild(g); setTimeout(() => g.remove(), 1200);
}

// ── 승인 편지 ───────────────────────────────────────
let apSeq = 0;
function newApproval(f, ap, at) {
  const a = { id: 'ap' + (++apSeq), fid: f.id, ...ap, at: at || new Date(), exp: new Date((at || new Date()).getTime() + 30 * 60000), status: 'pending' };
  S.approvals.unshift(a); renderCounts();
  const m = MASCOT; if (m.el && !S.sleep) { clearTimeout(m.timer); setSt(m, 'notify', '사장님, 승인 편지 왔어요'); m.timer = setTimeout(() => { setSt(m, 'idle', null); next(m); }, 6000); }
  if (S.drawer === 'inbox' && !$('drawer').hidden) openInbox();
}
function decide(id, ok) {
  const a = S.approvals.find(x => x.id === id); if (!a || a.status !== 'pending') return;
  a.status = ok ? 'approved' : 'rejected'; a.dec = new Date();
  const f = byId[a.fid];
  addEvent(f, ok ? `${a.title} 승인됨 (데모)` : `${a.title} 거절됨`, ok ? 'work' : 'off');
  if (ok) next(f); else { setSt(f, 'idle', '거절됨 · 다음 지시 대기'); f.timer = setTimeout(() => next(f), 5000); }
  renderCounts(); toast(ok ? `${f.name}의 요청을 승인했어요. 데모라 실제로 실행되지는 않아요.` : `${f.name}의 요청을 거절했어요.`);
  if (S.drawer === 'inbox') openInbox(); else if (S.drawer === 'friend') openFriend(f.id, true);
}
const pending = () => S.approvals.filter(a => a.status === 'pending');

// ── 이벤트 ─────────────────────────────────────────
function addEvent(f, text, kind = 'work', at) {
  S.events.unshift({ t: at || new Date(), fid: f ? f.id : null, who: f ? f.name : '냥핸드', text, kind });
  if (S.events.length > 60) S.events.pop();
  renderTimeline();
}
function renderTimeline() {
  $('tlList').innerHTML = S.events.slice(0, 30).map(e => `<li><span class="dot" style="background:${BUBC[e.kind] ? BUBC[e.kind][2] : '#8A857C'}"></span><time>${hm(e.t)}</time><span><b>${esc(e.who)}</b> · ${esc(e.text)}</span></li>`).join('');
}

// ── 오른쪽 패널 ─────────────────────────────────────
const av = f => portrait(f, 'av');
function renderPanel() {
  const c = { work: 0, wait: 0, rest: 0, bad: 0, off: 0, man: 0 };
  FR.forEach(f => { const k = f.walking ? 'work' : STM[f.st][1]; c[k] = (c[k] || 0) + 1; });
  const L = [['work', '일하는 중'], ['wait', '승인 대기'], ['rest', '쉬는 중'], ['bad', '문제'], ['off', '연결 끊김·대기'], ['man', '수동']];
  $('sum').innerHTML = L.filter(([k]) => c[k]).map(([k, l]) => `<span class="st st-${k}"><i></i>${l} ${c[k]}</span>`).join('');
  $('manager').innerHTML = `<span class="paw"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="#FF8FB1"><ellipse cx="12" cy="15.5" rx="5" ry="4.2"/><circle cx="6.2" cy="10" r="2.1"/><circle cx="9.6" cy="6.6" r="2.1"/><circle cx="14.4" cy="6.6" r="2.1"/><circle cx="17.8" cy="10" r="2.1"/></svg></span><div><b>냥핸드</b> <span class="sm">${LIVE ? '오늘 작업실' : '총괄 매니저 · 논리 엔티티'}</span><p>${LIVE ? (window.NyangChat ? esc(NyangChat.manager()) : '서버에서 받는 중') : '오늘 계획 3 · 배정 대기 1 · AI 엔진 미지정 (데모)'}</p></div>`;
  const groups = Object.keys(PROV).map(pk => {
    const p = PROV[pk], fs = FR.filter(f => f.prov === pk);
    const rows = fs.map(f => {
      const stl = f.walking ? '이동 중' : STM[f.st][0];
      const ds = p.mode === 'manual' ? `${esc(f.role)} · ${f.sync == null ? (LIVE ? esc(f.b || '—') : '—') : '마지막 동기화 ' + md(ago(f.sync))}` : `${stl} · ${esc(f.b || f.role)}`;
      const ctx = `<span class="ctx">${esc(f.ctx.v)}<small>${esc(f.ctx.s)}</small></span>`;
      const cnt = f.sess && f.sess.length > 1 ? `<span class="cnt">세션 ${f.sess.length}</span>` : '';
      const sess = f.sess && f.sess.length > 1 ? `<div class="sess">${f.sess.map(s => `<div><span>${esc(s.ref)} · ${esc(s.st)}</span><span>기억 ${esc(s.ctx)}</span></div>`).join('')}</div>` : '';
      return `<button type="button" class="row${S.sel === f.id ? ' sel' : ''}${dimmed(f) ? ' dim' : ''}" data-f="${f.id}">${av(f)}<span><span class="nm">${esc(f.name)}${cnt}</span><span class="ds">${ds}</span></span>${ctx}</button>${sess}`;
    }).join('');
    const note = p.mode === 'manual' && !LIVE ? `<div class="note">외부 서비스 · 자동 상태 조회 미지원. 브리프 복사와 결과 수동 가져오기만 돼요.</div>` : '';
    return `<section class="grp card" aria-label="${p.name} 그룹"><div class="grp-h"><span class="pdot" style="background:${p.color}"></span>${p.name}<span class="cnt0">${fs.length}</span><span class="mode">${p.modeL}</span></div>${rows}${note}</section>`;
  }).join('');
  $('groups').innerHTML = groups;
  renderQuota();
}
function resetTxt(b) {
  if (b.reset != null) { const m = b.reset - Math.floor((Date.now() - T0) / 60000); return `${Math.floor(m / 60)}시간 ${m % 60}분 뒤 리셋`; }
  if (b.at) { const d = new Date(b.at), m = Math.round((d - Date.now()) / 60000); return m < 24 * 60 && m > 0 ? `${Math.floor(m / 60)}시간 ${m % 60}분 뒤 리셋` : `${d.getMonth() + 1}/${d.getDate()} ${hm(d)} 리셋`; }
  if (b.resetAt) { const d = new Date(T0); d.setDate(d.getDate() + b.resetAt[0]); d.setHours(b.resetAt[1], 0, 0, 0); return `${d.getMonth() + 1}/${d.getDate()} ${hm(d)} 리셋`; }
  return '';
}
function liveQuota(pk, p, q, head, w) {
  const none = t => `<div class="qp">${head}</div><div class="qb"><span class="lbl">${esc(t)}</span><span class="pct">—</span><span class="bar"></span></div></div>`;
  if (q.status === 'pending') return none('서버에서 받기 전이에요');
  if (q.status === 'manual') return none('외부 서비스라 한도를 조회할 수 없어요');
  const wins = (q.windows || []).filter(x => (w === '5h' ? (x.window_minutes || 0) <= 360 : (x.window_minutes || 0) > 360));
  const obsAt = (q.windows || []).map(x => x.observed_at).filter(Boolean).sort().pop();
  const om = obsAt ? Math.max(0, Math.round((Date.now() - Date.parse(obsAt)) / 60000)) : null;
  const obs = om == null ? '확인 시각 —' : om === 0 ? '방금 확인' : om < 60 ? `${om}분 전 확인` : om < 1440 ? `${Math.floor(om / 60)}시간 전 확인` : `${md(new Date(obsAt))} 확인`;
  const meta = `<div class="qm"><span>${obs}</span><span>출처: 작업실 서버${q.reason ? ' · ' + esc(q.reason) : ''}</span></div>`;
  if (q.status === 'unavailable' && !wins.length) return `<div class="qp">${head}</div><div class="qb"><span class="lbl">지금은 조회할 수 없어요</span><span class="pct">—</span><span class="bar"></span></div>${meta}</div>`;
  if (!wins.length) return `<div class="qp">${head}</div><div class="qb"><span class="lbl">이 기간 한도는 서비스가 알려 주지 않았어요</span><span class="pct">—</span><span class="bar"></span></div>${meta}</div>`;
  const bars = wins.map(x => {
    const r = x.remaining_pct != null ? Math.round(x.remaining_pct) : x.used_pct != null ? Math.round(100 - x.used_pct) : null;
    const col = r == null ? '#CFC6CC' : r <= 15 ? '#D98A9A' : r <= 35 ? '#E3B25A' : p.color, cls = r == null ? '' : r <= 15 ? 'low' : r <= 35 ? 'mid' : '';
    const lb = x.label || x.model_group || '계정 전체';
    return `<div class="qb"><span class="lbl"><b>${esc(lb)}</b>${x.resets_at ? ' · ' + esc(resetTxt({ at: x.resets_at })) : ''}</span><span class="pct ${cls}">${r == null ? '—' : r === 0 ? '소진 0%' : '남은 ' + r + '%'}</span><span class="bar"><b style="width:${r || 0}%;background:${col}"></b></span></div>`;
  }).join('');
  return `<div class="qp">${head}</div>${bars}${meta}</div>`;
}
// 남은 한도 한 숫자: 모델군마다 가장 빡빡한 기간을 보고, 그중 가장 넉넉한 모델군 값을 써요
function roomLeft(k) {
  const q = QUOTA[k]; if (!q || !q.live || !q.windows) return null; const g = {};
  q.windows.forEach(x => { const v = x.remaining_pct != null ? x.remaining_pct : x.used_pct != null ? 100 - x.used_pct : null; if (v == null) return; const n = x.model_group || ''; g[n] = Math.min(v, g[n] == null ? 100 : g[n]); });
  const v = Object.values(g); return v.length ? Math.round(Math.max(...v)) : null;
}
const liveLow = q => { if (!q || !q.live || !q.windows) return null; const v = q.windows.map(x => x.remaining_pct != null ? x.remaining_pct : x.used_pct != null ? 100 - x.used_pct : null).filter(x => x != null); return v.length ? Math.round(Math.min(...v)) : null; };
function renderQuota() {
  const w = S.win;
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.w === w));
  $('quota').innerHTML = Object.keys(PROV).map(pk => {
    const p = PROV[pk], q = QUOTA[pk];
    const head = `<div class="qp-h"><span class="pdot" style="background:${p.color}"></span>${p.name}`;
    if (q.live) return liveQuota(pk, p, q, head, w);
    if (q.na) return `<div class="qp">${head}<span class="src"><span class="q q-na">조회 미지원</span></span></div><div class="qb"><span class="lbl">한도 · 외부 서비스라 조회할 수 없어요</span><span class="pct">—</span><span class="bar"></span></div></div>`;
    const list = w === '5h' ? q.w5h : q.week;
    const om = q.real ? Math.max(0, Math.round((Date.now() - Date.parse(REAL.at)) / 60000)) : q.obs;
    const obs = om === 0 ? '방금 확인' : om < 60 ? `${om}분 전 확인` : om < 1440 ? `${Math.floor(om / 60)}시간 전 확인` : `${md(new Date(REAL.at))} 확인`;
    const ql = { verified: '확인', stale: '오래됨', derived: '계산값' }[q.q];
    const meta = `<div class="qm"><span class="q q-${q.q}">${ql}</span><span>${obs}</span><span>출처: ${esc(q.src)} (${q.real ? '내 Mac에서 관측한 모양 · 실시간 아님' : '데모'})</span></div>`;
    if (!list) return `<div class="qp">${head}</div><div class="qb"><span class="lbl">이 기간 한도는 서비스가 제공하지 않아요</span><span class="pct">—</span><span class="bar"></span></div>${meta}</div>`;
    const bars = list.map(b => {
      const col = b.r <= 15 ? '#D98A9A' : b.r <= 35 ? '#E3B25A' : p.color, cls = b.r <= 15 ? 'low' : b.r <= 35 ? 'mid' : '';
      return `<div class="qb"><span class="lbl"><b>${esc(b.l)}</b> · ${esc(resetTxt(b))}</span><span class="pct ${cls}">${b.r === 0 ? '소진 0%' : '남은 ' + b.r + '%'}</span><span class="bar"><b style="width:${b.r}%;background:${col}"></b></span></div>`;
    }).join('');
    return `<div class="qp">${head}</div>${bars}${meta}</div>`;
  }).join('');
  if (LIVE) {
    const b = S.budget;
    $('cost').innerHTML = b ? `<b>이번 달 추가 API 비용</b> · ${(b.settled_billed_krw || 0).toLocaleString()}원${b.settled_estimate_krw ? ` (추정 ${b.settled_estimate_krw.toLocaleString()}원)` : ''}${b.monthly_target_krw ? ` / 예산 ${b.monthly_target_krw.toLocaleString()}원` : ''}${b.hard_cap_krw ? ` · 상한 ${b.hard_cap_krw.toLocaleString()}원` : ''}<span class="sm">작업실 서버 기록 · 구독 사용량은 청구액으로 세지 않아요</span>` : '<b>이번 달 추가 API 비용</b> · —<span class="sm">서버에서 받기 전이에요</span>';
    const ks = ['codex', 'claude', 'agy'];
    $('miniBars').innerHTML = ks.map(k => { const v = liveLow(QUOTA[k]); return `<i title="${PROV[k].name}"><b style="height:${v == null ? 6 : Math.max(6, v)}%;background:${v == null ? '#E6DDE3' : PROV[k].color}"></b></i>`; }).join('');
    $('energyBtn').title = ks.map(k => { const v = liveLow(QUOTA[k]); return `${PROV[k].name} 남은 ${v == null ? '—' : v + '%'}`; }).join(' · ') + ' (작업실 서버)';
    return;
  }
  $('cost').innerHTML = `<b>이번 달 추가 API 비용</b> · 0원 / 예산 30,000원<div class="bar"><b style="width:0%;background:#6E9B63"></b></div><span class="sm">절대 상한 50,000원 · API 자동 전환 꺼짐 · 구독 사용량은 청구액으로 바꿔 보여 주지 않아요 (데모)</span>`;
  const mini = [['codex', q => q.w5h[0].r], ['claude', q => q.w5h[0].r], ['agy', q => Math.min(...q.week.map(b => b.r))]];
  $('miniBars').innerHTML = mini.map(([k, fn]) => `<i title="${PROV[k].name}"><b style="height:${Math.max(6, fn(QUOTA[k]))}%;background:${PROV[k].color}"></b></i>`).join('');
  $('energyBtn').title = 'Codex 5시간 남은 64% · Claude Code 5시간 남은 22% · Antigravity 모델군 중 가장 낮은 주간 남은 양 (데모)';
}
function renderCounts() {
  const n = LIVE ? (S.liveAppr || 0) : pending().length;
  $('apprN').textContent = n; $('mApprN').textContent = n || '';
  const mb = document.querySelector('[data-menu="inbox"] .badge'); if (mb) { mb.textContent = n; mb.hidden = !n; }
  $('apprBtn').classList.toggle('warn', n > 0);
}

// ── 서랍 ─────────────────────────────────────────
function openDrawer(html, kind) { $('drawerBody').innerHTML = html; $('drawer').hidden = false; $('scrim').hidden = innerWidth > 760; S.drawer = kind; if (innerWidth <= 760) $('scrim').hidden = false; }
function closeDrawer() { $('drawer').classList.remove('wide'); $('drawer').hidden = true; $('scrim').hidden = true; S.drawer = null; }
function openFriend(id, keep) {
  const f = byId[id]; const p = f.prov ? PROV[f.prov] : null; const sc = $('drawer').scrollTop;
  const stl = f.walking ? '이동 중' : STM[f.st][0], k = STM[f.st][1];
  const ap = pending().filter(a => a.fid === f.id);
  const evs = S.events.filter(e => e.fid === f.id).slice(0, 6);
  const big = portrait(f, 'big');
  const manual = p && p.mode === 'manual';
  const caps = p ? `<div class="caps">${CAPS.map(c => `<span class="cap ${CAPV[f.prov][c]}" title="${CAPN[CAPV[f.prov][c]]}">${CAPL[c]} · ${CAPN[CAPV[f.prov][c]]}</span>`).join('')}</div>` : '<p class="sm">공급자와 연결되지 않는 마스코트예요.</p>';
  const states = ['typing', 'reading', 'testing', 'tool', 'reviewing', 'handoff', 'meeting', 'waiting', 'happy', 'failed', 'rest', 'offline', 'idle'];
  const html = `
  <div class="dh">${big}<div><h2>${esc(f.name)}</h2><p>${esc(f.role)}${p ? ' · ' + p.name : ''}</p><p>${esc(f.persona)}</p></div></div>
  ${skinBox(f)}
  <div class="dsec"><h3>지금</h3><p style="margin:0"><span class="st st-${k}"><i></i>${stl}</span> ${esc(f.b || (manual ? '외부 서비스 · 자동 상태 조회 미지원' : '—'))}</p><p class="sm">${manual ? (LIVE ? '보내거나 답장을 확인할 때만 바뀌어요' : `마지막 수동 동기화 ${md(ago(f.sync))}`) : LIVE ? `작업실 서버가 아는 상태 · ${hm(S.liveAt || new Date())}` : `관측 ${hm(new Date())} · 데모 상태 머신`}</p></div>
  ${ap.map(a => letter(a)).join('')}
  ${p ? `<div class="dsec"><h3>연결</h3><dl class="kv"><dt>엔진</dt><dd>${p.name}</dd>${LIVE ? '' : `<dt>모델</dt><dd>${esc(f.model || '— (실제 연결 후 표시)')}</dd>`}<dt>연결 상태</dt><dd>${manual ? (LIVE ? esc(p.modeL) : '수동 연결 · 자동 상태 조회 미지원') : LIVE ? esc(p.modeL) : (S.sleep ? '연결 끊김 · Mac 잠자기' : '데모 연결')}</dd><dt>계정</dt><dd>${LIVE ? '내 구독 계정' : p.name + ' 계정 1 (가명)'}</dd><dt>프로젝트</dt><dd>${esc(f.project || '—')}</dd></dl></div>
  <div class="dsec"><h3>할 수 있는 일</h3>${caps}</div>
  <div class="dsec"><h3>기억 주머니 (컨텍스트)</h3><dl class="kv"><dt>값</dt><dd><b>${esc(f.ctx.v)}</b> · ${esc(f.ctx.s)}</dd><dt>정의</dt><dd>${esc(f.ctx.note)}</dd><dt>품질</dt><dd><span class="q q-${f.ctx.q}">${{ verified: '확인', derived: '계산값', na: '조회 미지원' }[f.ctx.q]}</span> ${f.ctx.q === 'na' ? '' : (LIVE ? '' : '· 2분 전 · 데모')}</dd></dl></div>
  ${f.sess.length ? `<div class="dsec"><h3>세션 ${f.sess.length}개</h3><ul class="evs">${f.sess.map(s => `<li><b>${esc(s.ref)}</b> · ${esc(s.st)} · 기억 ${esc(s.ctx)}</li>`).join('')}</ul><p class="sm">한 친구의 여러 세션은 캐릭터 하나와 세션 수로 보여 줘요. 한도는 계정 값 하나예요.</p></div>` : ''}` : `<div class="dsec">${caps}</div>`}
  <div class="dsec"><h3>최근 이벤트</h3>${evs.length ? `<ul class="evs">${evs.map(e => `<li><time>${hm(e.t)}</time>${esc(e.text)}</li>`).join('')}</ul>` : '<p class="sm">아직 없어요.</p>'}</div>
  ${f.out && f.out.length ? `<div class="dsec"><h3>결과물</h3><ul class="evs">${f.out.map(o => `<li>${esc(o)}</li>`).join('')}</ul></div>` : ''}
  ${LIVE && p && !manual ? '' : `<div class="dsec"><h3>행동</h3><div class="acts">${manual
    ? `<button class="btn sm primary" type="button" data-copy="${f.id}">업무 브리프 복사</button>${LIVE ? '' : `<button class="btn sm" type="button" disabled title="실제 연결 단계에서 열려요">결과 가져오기</button><button class="btn sm" type="button" disabled title="데모라 서비스로 이동하지 않아요">${p.name} 열기</button>`}`
    : p ? `<button class="btn sm" type="button" disabled title="공급자가 지원하는지 실기기 확인 전이에요">일시정지</button><button class="btn sm" type="button" disabled title="데모라 원본 세션이 없어요">원본 세션 열기</button><button class="btn sm" type="button" data-fb="${f.id}">피드백 남기기</button>`
    : `<button class="btn sm" type="button" data-pet="${f.id}">쓰다듬기</button>`}</div>
    ${manual ? '<p class="sm">이 친구는 외부 서비스에서 일해요. 브리프를 복사해 붙여 넣고, 결과는 나중에 가져와요.</p>' : ''}</div>`}
  ${LIVE ? '' : `<div class="dsec"><h3>데모: 모션 미리 보기</h3><div class="acts"><label class="vh" for="dState">상태 고르기</label><select id="dState" class="dsel">${states.map(s => `<option value="${s}"${s === f.st ? ' selected' : ''}>${STM[s][0]}</option>`).join('')}</select>${f.forced ? '<button class="btn sm" type="button" id="dAuto">자동 진행으로</button>' : ''}</div><p class="sm">캐릭터 모션만 바꿔 보는 데모 조작이에요.</p></div>`}`;
  openDrawer(html, 'friend'); if (keep) $('drawer').scrollTop = sc;
  if ($('dState')) $('dState').onchange = e => { f.forced = true; clearTimeout(f.timer); setSt(f, e.target.value, e.target.value === 'waiting' ? '승인 필요 · 미리 보기' : `${STM[e.target.value][0]} (미리 보기)`); };
  const au = $('dAuto'); if (au) au.onclick = () => { f.forced = false; f.i = Math.max(0, f.i - 1); next(f); };
}
function letter(a) {
  const f = byId[a.fid], done = a.status !== 'pending';
  return `<div class="letter${done ? ' done' : ''}"><h4>${esc(f.name)} · ${esc(a.title)}</h4><div class="meta">허용 범위: ${esc(a.scope)}<br>위험: ${esc(a.risk)} · 요청 ${hm(a.at)} · 만료 ${hm(a.exp)}</div>${done ? `<div class="meta"><b>${a.status === 'approved' ? '승인함' : '거절함'}</b> ${hm(a.dec)} · 같은 편지는 다시 처리할 수 없어요</div>` : `<div class="acts"><button class="btn sm primary" type="button" data-ok="${a.id}">승인</button><button class="btn sm" type="button" data-no="${a.id}">거절</button></div>`}</div>`;
}
function openInbox() {
  if (LIVE) { openDrawer('<h2 class="inbox-h">우편함</h2><p class="sm">친구들이 일하다가 허락을 기다리는 일이 여기로 와요.</p>', 'inbox'); return; }
  const list = S.approvals;
  openDrawer(`<h2 class="inbox-h">우편함</h2><p class="sm">승인 편지 ${pending().length}통 · 데모라 승인해도 실제로 실행되지 않아요.</p><div class="dsec" style="display:flex;flex-direction:column;gap:8px">${list.length ? list.map(letter).join('') : '<p class="sm">편지가 없어요.</p>'}</div>`, 'inbox');
}
function openConn() {
  if (LIVE && window.NyangChat) { NyangChat.conn(); return; }
  const rows = Object.keys(PROV).map(k => { const p = PROV[k]; return `<div class="dsec"><h3><span class="pdot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${p.color}"></span> ${p.name} · ${p.modeL}</h3><div class="caps">${CAPS.map(c => `<span class="cap ${CAPV[k][c]}">${CAPL[c]} · ${CAPN[CAPV[k][c]]}</span>`).join('')}</div></div>`; }).join('');
  openDrawer(`<h2 class="inbox-h">연결 상태</h2><p class="sm">자동 연결 3곳은 이 시안에서 데모 데이터로만 움직여요. Muse와 ChatGPT Dots(요밍)는 Crosswalk로 연결돼 있어서 내가 보낼 때만 글이 가고, 답장 확인을 누를 때만 답을 읽어요. 상태·한도 조회는 없어요. Pickle은 아직 수동 연결이에요. 실제 연결은 냥핸드 서버의 작업실과 Mac Runner에서 확인해요.</p>${rows}`, 'conn');
}
function openTasks() {
  if (LIVE && window.NyangChat) { NyangChat.tasks(); return; }
  const items = FR.filter(isLocal).map(f => `<li><b>${esc(f.name)}</b> · ${esc(STM[f.st][0])} · ${esc(f.b || '')}</li>`).join('');
  openDrawer(`<h2 class="inbox-h">업무</h2><p class="sm">지금 자동 연결 친구들이 하는 일이에요 (데모).</p><ul class="evs dsec">${items}</ul><div class="dsec"><h3>최근 이벤트</h3><ul class="evs">${S.events.slice(0, 12).map(e => `<li><time>${hm(e.t)}</time><b>${esc(e.who)}</b> · ${esc(e.text)}</li>`).join('')}</ul></div>`, 'tasks');
}
function openMore() {
  openDrawer(`<h2 class="inbox-h">더보기</h2><div class="dsec acts" style="flex-direction:column;align-items:stretch">${MENU.filter(m => !['studio', 'inbox', 'tasks', 'friends'].includes(m.id)).map(m => `<button class="btn sm" type="button" data-menu-go="${m.id}">${m.l}</button>`).join('')}</div>${LIVE ? '' : '<p class="sm">이 시안은 작업실 화면을 중심으로 만들었어요.</p>'}`, 'more');
}


// ── 스킨 가져오기 ───────────────────────────────────
// 사용자가 가진 그림 파일을 친구 스킨으로 써요. 파일은 이 브라우저(localStorage)에만 저장돼요.
ALL.forEach(f => { f.custom = store.get('skin.' + f.id, null); });
function skinBox(f, compact) {
  const label = f.sheet ? `${f.sheet.cfg.fromPreset ? '프리셋 · ' + esc(f.sheet.cfg.label || '') + ' · ' : ''}스프라이트 · ${f.sheet.cols}×${f.sheet.rows} · 칸 ${f.sheet.fw}×${f.sheet.fh} · 상태 ${Object.keys(f.sheet.states).length}개${f.sheet.cfg.preset === 'codex' ? ' · Codex 규격' : ''}` : f.custom ? '내가 넣은 그림' : `${A.SKINS[f.skin].name} · 기본 스킨`;
  return `<div class="dsec"><h3>${compact ? esc(f.name) : '스킨'}</h3><div class="skin-box" data-drop="${f.id}">${portrait(f, 'pv', 'idle')}<div class="sk-t"><b style="font-size:13px">${label}</b><div class="acts"><label class="btn sm pink file-btn">스킨 가져오기<input type="file" accept="image/png,image/webp,image/gif,image/svg+xml,image/jpeg" data-skin="${f.id}" aria-label="${esc(f.name)} 스킨 그림 고르기"></label><label class="btn sm file-btn">스프라이트 시트<input type="file" accept="image/png,image/webp" data-sheet="${f.id}" aria-label="${esc(f.name)} 스프라이트 시트 고르기"></label><label class="btn sm file-btn">설정 가져오기<input type="file" accept="application/json,.json" data-skinjson="${f.id}" aria-label="${esc(f.name)} 스킨 설정 파일 고르기"></label>${f.sheet ? `<button class="btn sm" type="button" data-sheetedit="${f.id}">시트 설정 고치기</button><button class="btn sm" type="button" data-sheetexp="${f.id}">설정 내보내기</button>` : `<button class="btn sm" type="button" data-sample="${f.id}">예시 4×4로 해 보기</button>`}${f.custom || f.sheet ? `<button class="btn sm" type="button" data-skinreset="${f.id}">기본 스킨으로</button>` : ''}</div>${compact ? '' : '<p class="sm">그림 한 장(PNG·WebP·GIF·SVG)은 끌어다 놓아도 돼요. 동작별로 움직이게 하려면 스프라이트 시트(PNG·WebP, manifest 있으면 함께)를 넣으세요. Codex 펫 아틀라스(1536×1872)도 돼요. 파일은 이 브라우저에만 저장돼요.</p>'}</div></div></div>`;
}
function openSkins() {
  openDrawer(`<h2 class="inbox-h">스킨 꾸미기</h2><p class="sm">친구마다 갖고 있는 그림 파일을 넣으면 작업실에 바로 보여요. 상태 말풍선과 움직임은 그대로 따라가요. 그림은 이 브라우저에만 저장돼요.</p><div class="acts" style="margin-top:10px"><button class="btn sm" type="button" id="skExportAll">모든 스프라이트 설정 내보내기</button><label class="btn sm file-btn">설정 묶음 가져오기<input type="file" accept="application/json,.json" data-skinjson="meringue" aria-label="스킨 설정 묶음 파일 고르기"></label></div><div id="skOut" hidden class="dsec"><textarea id="skOutTxt" class="sp-out" readonly aria-label="내보낸 스킨 설정 JSON"></textarea><div class="acts"><button class="btn sm" type="button" id="skOutCopy">복사</button></div><p class="sm">복사해서 .json 파일로 저장해 두면 다른 브라우저에서 다시 가져올 수 있어요.</p></div><div class="skin-list">${ALL.map(f => skinBox(f, true)).join('')}</div><p class="sm" style="margin-top:12px">캐릭터 움직임, 상태 변화, 한도 표시, 꾸미기는 모두 이 화면 안 코드로 처리해요. AI 모델을 부르지 않아서 사용량이 들지 않아요.</p>`, 'skins');
}
function setSkin(f, url) {
  clearSheet(f);
  f.custom = url; f._k = null;
  let saved = true;
  try { if (url) localStorage.setItem('nyang.skin.' + f.id, JSON.stringify(url)); else localStorage.removeItem('nyang.skin.' + f.id); } catch (e) { saved = false; }
  paint(f); renderPanel();
  if (S.drawer === 'skins') openSkins(); else if (S.drawer === 'friend') openFriend(f.id, true);
  if (!url) toast(`${f.name}의 스킨을 기본으로 되돌렸어요.`);
  else toast(saved ? `${f.name}에게 새 스킨을 입혔어요.` : `${f.name}에게 스킨을 입혔어요. 저장 공간이 부족해서 새로 고치면 사라져요.`);
}
function readSkin(f, file) {
  if (!file) return;
  if (!/^image\/(png|webp|gif|svg\+xml|jpeg)$/.test(file.type)) { toast('PNG, WebP, GIF, SVG, JPG 그림만 넣을 수 있어요.'); return; }
  if (file.size > 8 * 1024 * 1024) { toast('8MB보다 작은 그림을 골라 주세요.'); return; }
  const fr = new FileReader();
  fr.onload = () => {
    const raw = fr.result;
    // 움직이는 GIF와 SVG는 원본 그대로, 그 밖에는 384px 안으로 줄여서 저장
    if ((file.type === 'image/gif' || file.type === 'image/svg+xml') && file.size < 1.5 * 1024 * 1024) { setSkin(f, raw); return; }
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 384 / Math.max(img.width, img.height)), c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      setSkin(f, c.toDataURL('image/png'));
    };
    img.onerror = () => toast('그림을 읽지 못했어요. 다른 파일로 해 볼까요?');
    img.src = raw;
  };
  fr.readAsDataURL(file);
}
document.addEventListener('change', e => { const i = e.target.closest('input[data-skin]'); if (i) { readSkin(byId[i.dataset.skin], i.files && i.files[0]); i.value = ''; } });
document.addEventListener('dragover', e => { const b = e.target.closest('[data-drop]'); if (b) { e.preventDefault(); b.classList.add('drop'); } });
document.addEventListener('dragleave', e => { const b = e.target.closest('[data-drop]'); if (b) b.classList.remove('drop'); });
document.addEventListener('drop', e => { const b = e.target.closest('[data-drop]'); if (b) { e.preventDefault(); b.classList.remove('drop'); readSkin(byId[b.dataset.drop], e.dataTransfer.files[0]); } });
document.addEventListener('click', e => { const r = e.target.closest('[data-skinreset]'); if (r) setSkin(byId[r.dataset.skinreset], null); });

// ── 스프라이트 시트 v2 (모두 이 화면 안 코드로 처리, AI 모델·네트워크 호출 없음) ──────────
// 원본 시트 그림과 설정은 이 브라우저의 IndexedDB에만 저장해요.
const SP_STATES = [['idle', '기본·호흡', true], ['walk', '걷기'], ['typing', '작업 중'], ['reading', '읽기'], ['testing', '테스트'], ['tool', '도구 실행'], ['reviewing', '검수'], ['meeting', '회의'], ['handoff', '인수인계'], ['waiting', '승인 대기'], ['happy', '완료·점프'], ['failed', '실패'], ['rest', '한도 휴식'], ['offline', '연결 끊김'], ['notify', '알림·손 흔들기']];
const SP_SYN = { idle: ['idle', 'stand', 'default', 'breathe'], walk: ['walk', 'walking', 'move', 'run'], typing: ['typing', 'type', 'working', 'work', 'coding', 'code'], reading: ['reading', 'read'], testing: ['testing', 'test'], tool: ['tool', 'tool-running', 'tool_running', 'thinking', 'think'], reviewing: ['reviewing', 'review'], meeting: ['meeting', 'meet', 'talk'], handoff: ['handoff', 'hand_off', 'carry'], waiting: ['waiting', 'waiting-user', 'waiting_user', 'approval', 'ask', 'alert'], happy: ['happy', 'success', 'done', 'celebrate', 'jump'], failed: ['failed', 'fail', 'error', 'sad'], rest: ['rest', 'sleep', 'sleeping', 'nap'], offline: ['offline', 'disconnected'], notify: ['notify', 'wave', 'hello'] };
const CODEX_ATLAS = { W: 1536, H: 1872, cols: 8, rows: 9, fw: 192, fh: 208 };
const SP_BOX = 84;   // 방 안 프레임 높이 (배율 전)
const MOTIONS = [['breathe', '호흡 (살짝 숨쉬기)'], ['walk', '걷기 흔들림'], ['type', '타이핑 콩콩'], ['jump', '완료하면 점프']];
const idb = (() => {
  let p = null;
  const open = () => p || (p = new Promise((res, rej) => { try { const r = indexedDB.open('nyang-studio', 2); r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains('skins2')) r.result.createObjectStore('skins2'); }; r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); } catch (e) { rej(e); } }));
  const tx = (mode, fn) => open().then(db => new Promise((res, rej) => { const t = db.transaction('skins2', mode); fn(t.objectStore('skins2')); t.oncomplete = () => res(); t.onerror = () => rej(t.error); }));
  return { put: (k, v) => tx('readwrite', s => s.put(v, k)), del: k => tx('readwrite', s => s.delete(k)), all: () => open().then(db => new Promise((res, rej) => { const out = {}, c = db.transaction('skins2').objectStore('skins2').openCursor(); c.onsuccess = () => { const r = c.result; if (r) { out[r.key] = r.value; r.continue(); } else res(out); }; c.onerror = () => rej(c.error); })) };
})();
const spState = (sh, st, walking) => sh.states[walking ? 'walk' : st === 'manual' ? 'idle' : st] || sh.states.idle;
function spriteSvg(sh, k, box, cls = 'spr') {
  const dh = box, dw = box * sh.fw / sh.fh, c = k % sh.cols, r = Math.floor(k / sh.cols);
  return `<svg class="${cls}" x="${(-sh.ax * dw).toFixed(1)}" y="${(-sh.ay * dh).toFixed(1)}" width="${dw.toFixed(1)}" height="${dh.toFixed(1)}" viewBox="${c * sh.fw} ${r * sh.fh} ${sh.fw} ${sh.fh}" preserveAspectRatio="none" overflow="hidden"><image href="${esc(sh.url)}" width="${sh.cols * sh.fw}" height="${sh.rows * sh.fh}"/></svg>`;
}
// 상태의 프레임 순서를 시간에 맞춰 골라요. 반복이 꺼진 상태는 마지막 프레임에서 멈춰요.
function seqFrame(s, t, fallbackFps) {
  const seq = s.seq && s.seq.length ? s.seq : [0], fps = s.fps || fallbackFps || 8, i = Math.floor(t / 1000 * fps);
  return s.loop === false ? seq[Math.min(i, seq.length - 1)] : seq[i % seq.length];
}
function blinkOn(sh, t, seed) { if (sh.blink == null) return false; const p = 4200 + (seed % 7) * 230; return (t + seed * 377) % p < 150; }
setInterval(() => {
  if (reduced()) return;
  const now = performance.now();
  ALL.forEach((f, i) => {
    const sh = f.sheet; if (!sh || !f.el) return;
    const s = spState(sh, f.st, f.walking), t = now - (f._t0 || 0);
    let k = seqFrame(s, t, sh.fps);
    if ((f.st === 'idle' || f.st === 'manual' || s === sh.states.idle) && !f.walking && blinkOn(sh, now, i + 1)) k = sh.blink;
    if (f._k2 === k) return; f._k2 = k;
    const el = f.el.querySelector('svg.spr'); if (el) el.setAttribute('viewBox', `${(k % sh.cols) * sh.fw} ${Math.floor(k / sh.cols) * sh.fh} ${sh.fw} ${sh.fh}`);
  });
}, 1000 / 30);

// ── 그림 처리: 배경 지우기, 칸 나누기, 프레임별 조절 → 고른 크기의 결과 아틀라스 ──
function keyOut(src, bg) {
  const c = document.createElement('canvas'); c.width = src.naturalWidth || src.width; c.height = src.naturalHeight || src.height;
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(src, 0, 0);
  if (!bg || !bg.on) return c;
  const im = g.getImageData(0, 0, c.width, c.height), d = im.data;
  const kr = parseInt(bg.color.slice(1, 3), 16), kg = parseInt(bg.color.slice(3, 5), 16), kb = parseInt(bg.color.slice(5, 7), 16);
  const t = Math.max(1, bg.tol) * 4.42, soft = t * 1.5;
  for (let i = 0; i < d.length; i += 4) {
    const dist = Math.hypot(d[i] - kr, d[i + 1] - kg, d[i + 2] - kb);
    if (dist <= t) d[i + 3] = 0;
    else if (dist < soft) {   // 가장자리: 배경색이 섞인 만큼 빼서 테두리 번짐을 줄여요
      const al = Math.max(0.05, (dist - t) / (soft - t));
      d[i] = Math.max(0, Math.min(255, (d[i] - (1 - al) * kr) / al)); d[i + 1] = Math.max(0, Math.min(255, (d[i + 1] - (1 - al) * kg) / al)); d[i + 2] = Math.max(0, Math.min(255, (d[i + 2] - (1 - al) * kb) / al));
      d[i + 3] = Math.round(d[i + 3] * al);
    }
  }
  // 테두리 번짐 줄이기: 투명한 칸과 맞닿은 픽셀은 안쪽 이웃 색으로 바꾸고, 배경이 섞인 정도만큼 투명하게
  const W = c.width, H = c.height, sd = new Uint8ClampedArray(d), A = i => sd[i * 4 + 3];
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
    const i = y * W + x; if (!A(i)) continue;
    const nb = [i - 1, i + 1, i - W, i + W, i - W - 1, i - W + 1, i + W - 1, i + W + 1];
    if (!nb.some(j => !A(j))) continue;
    let best = -1, bd = 0;
    for (const j of [i - 2, i + 2, i - 2 * W, i + 2 * W, ...nb]) { if (j < 0 || j >= W * H || !A(j)) continue; const o = j * 4, dd = Math.hypot(sd[o] - kr, sd[o + 1] - kg, sd[o + 2] - kb); if (dd > bd) { bd = dd; best = j; } }
    if (best < 0) continue;
    const o = i * 4, b = best * 4, dp = Math.hypot(sd[o] - kr, sd[o + 1] - kg, sd[o + 2] - kb), al = Math.max(0, Math.min(1, dp / Math.max(1, bd)));
    if (al >= 0.98) continue;
    d[o] = sd[b]; d[o + 1] = sd[b + 1]; d[o + 2] = sd[b + 2]; d[o + 3] = Math.round(sd[o + 3] * al);
  }
  g.putImageData(im, 0, 0); return c;
}
function gridOf(W, H, gr) {
  const cw = Math.floor((W - 2 * gr.ox - (gr.cols - 1) * gr.gx) / gr.cols), ch = Math.floor((H - 2 * gr.oy - (gr.rows - 1) * gr.gy) / gr.rows);
  return { cw, ch, fw: Math.max(1, cw - 2 * gr.inset), fh: Math.max(1, ch - 2 * gr.inset) };
}
function frameRect(k, gr, gm) { const c = k % gr.cols, r = Math.floor(k / gr.cols); return [gr.ox + c * (gm.cw + gr.gx) + gr.inset, gr.oy + r * (gm.ch + gr.gy) + gr.inset, gm.fw, gm.fh]; }
// 프레임 하나를 g에 그려요. 크기 조절은 발 위치를 기준으로 해요.
function drawFrame(g, proc, k, cfg, gm, dx, dy, dw, dh) {
  const [sx, sy, sw, sh] = frameRect(k, cfg.grid, gm), a = (cfg.adj && cfg.adj[k]) || {}, s = (a.s || 100) / 100, sc = dw / sw;
  const ax = dx + cfg.ax * dw, ay = dy + cfg.ay * dh;
  const w = dw * s, h = dh * s, x = ax - cfg.ax * w + (a.dx || 0) * sc, y = ay - cfg.ay * h + (a.dy || 0) * sc;
  g.drawImage(proc, sx, sy, sw, sh, x, y, w, h);
}
function buildAtlas(img, cfg) {
  const proc = keyOut(img, cfg.bg), W = proc.width, H = proc.height, gm = gridOf(W, H, cfg.grid), N = cfg.grid.cols * cfg.grid.rows;
  const out = document.createElement('canvas'); out.width = gm.fw * cfg.grid.cols; out.height = gm.fh * cfg.grid.rows;
  const g = out.getContext('2d'); g.imageSmoothingEnabled = !cfg.pixel;
  for (let k = 0; k < N; k++) { const c = k % cfg.grid.cols, r = Math.floor(k / cfg.grid.cols); g.save(); g.beginPath(); g.rect(c * gm.fw, r * gm.fh, gm.fw, gm.fh); g.clip(); drawFrame(g, proc, k, cfg, gm, c * gm.fw, r * gm.fh, gm.fw, gm.fh); g.restore(); }
  return { out, proc, gm, N };
}
// 빈 칸 찾기
function emptyFrames(proc, cfg, gm) {
  const g = proc.getContext('2d', { willReadFrequently: true }), N = cfg.grid.cols * cfg.grid.rows, res = [];
  for (let k = 0; k < N; k++) {
    const [x, y, w, h] = frameRect(k, cfg.grid, gm); if (w < 1 || h < 1 || x + w > proc.width + 1 || y + h > proc.height + 1) { res.push(true); continue; }
    const d = g.getImageData(x, y, Math.min(w, proc.width - x), Math.min(h, proc.height - y)).data; let on = 0;
    for (let i = 3; i < d.length; i += 16) if (d[i] > 16) on++;
    res.push(on < (w * h / 4) * 0.004);
  }
  return res;
}
// 자동 분할: 칸 경계가 모두 빈 줄 위에 오는 가장 큰 열·행 수를 찾아요
function autoSplit(proc) {
  const W = proc.width, H = proc.height, d = proc.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, W, H).data;
  const colOn = new Uint8Array(W), rowOn = new Uint8Array(H);
  const semi = (() => { let n = 0, t = 0; for (let i = 3; i < d.length; i += 64) { t++; if (d[i] > 16 && d[i] < 244) n++; } return n / Math.max(1, t) > 0.2; })(), thr = semi ? 244 : 16;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (d[(y * W + x) * 4 + 3] > thr) { colOn[x] = 1; rowOn[y] = 1; }
  const pick = (on, L) => {
    for (let n = 16; n >= 1; n--) {
      let ok = true;
      for (let i = 1; i < n && ok; i++) { const b = Math.round(i * L / n); let free = false; for (let j = -2; j <= 2; j++) if (!on[b + j]) free = true; ok = free; }
      if (!ok) continue;
      let filled = 0; for (let i = 0; i < n; i++) { const a = Math.round(i * L / n), b = Math.round((i + 1) * L / n); for (let x = a; x < b; x++) if (on[x]) { filled++; break; } }
      if (filled === n) return n;
    }
    return 0;
  };
  return { cols: pick(colOn, W), rows: pick(rowOn, H), any: colOn.some(v => v) };
}
// "1-4, 6, 2" 같은 글을 프레임 번호 목록으로 (화면 번호는 1부터)
function parseSeq(txt, N) {
  const out = []; String(txt || '').split(/[,\s]+/).filter(Boolean).forEach(p => {
    const m = p.match(/^(\d+)(?:-(\d+))?$/); if (!m) return;
    const a = +m[1], b = m[2] ? +m[2] : a, st = a <= b ? 1 : -1;
    for (let v = a; st > 0 ? v <= b : v >= b; v += st) if (v >= 1 && v <= N && out.length < 64) out.push(v - 1);
  });
  return out;
}
const seqText = seq => (seq || []).map(v => v + 1).join(', ');

// ── 편집기 ─────────────────────────────────────────
const ED = { f: null };
const defaultsFor = (W, H) => {
  const codex = W === CODEX_ATLAS.W && H === CODEX_ATLAS.H;
  return { preset: codex ? 'codex' : 'custom', grid: { cols: codex ? 8 : 4, rows: codex ? 9 : 4, ox: 0, oy: 0, gx: 0, gy: 0, inset: 0 }, bg: { on: false, color: '#FFFFFF', tol: 12 }, adj: {}, ax: 0.5, ay: 0.92, fps: 8, faceRight: true, pixel: false, motion: { breathe: true, walk: true, type: true, jump: true }, blink: null, states: { idle: { seq: [0], fps: 4, loop: true } } };
};
function cornerColor(img) {
  const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
  const px = [[1, 1], [c.width - 2, 1], [1, c.height - 2], [c.width - 2, c.height - 2]].map(([x, y]) => g.getImageData(x, y, 1, 1).data);
  const opaque = px.every(p => p[3] > 200), p = px[0];
  return { opaque, hex: '#' + [p[0], p[1], p[2]].map(v => v.toString(16).padStart(2, '0')).join('') };
}
function startEditor(f, blob, name, cfg, note) {
  const url = URL.createObjectURL(blob), img = new Image();
  img.onload = () => {
    const W = img.naturalWidth, H = img.naturalHeight;
    let c = cfg ? JSON.parse(JSON.stringify(cfg)) : defaultsFor(W, H);
    if (!cfg) { const cc = cornerColor(img); if (cc.opaque) c.bg = { on: true, color: cc.hex, tol: 12 }; }
    Object.assign(ED, { f, blob, name, url, img, W, H, cfg: c, sel: 0, active: 'idle', prev: 'idle', prevLeft: false, note: note || '' });
    if (!cfg) { const proc = keyOut(img, c.bg), sp = autoSplit(proc); if (sp.cols && sp.rows && c.preset !== 'codex') { c.grid.cols = sp.cols; c.grid.rows = sp.rows; ED.note = `자동 분할로 ${sp.cols}열 × ${sp.rows}줄로 나눴어요. 다르면 직접 고쳐 주세요.`; } }
    spProcess(); spEditor();
  };
  img.onerror = () => { URL.revokeObjectURL(url); toast('시트 그림을 읽지 못했어요.'); };
  img.src = url;
}
function spProcess() {
  const e = ED, c = e.cfg; e.err = '';
  if (c.preset === 'codex') {
    if (!(e.W === CODEX_ATLAS.W && e.H === CODEX_ATLAS.H)) e.err = `Codex 펫 아틀라스는 ${CODEX_ATLAS.W}×${CODEX_ATLAS.H}이어야 해요. 이 그림은 ${e.W}×${e.H}예요.`;
    Object.assign(c.grid, { cols: CODEX_ATLAS.cols, rows: CODEX_ATLAS.rows, ox: 0, oy: 0, gx: 0, gy: 0 });
  }
  c.grid.cols = Math.max(1, Math.min(32, Math.round(c.grid.cols) || 1)); c.grid.rows = Math.max(1, Math.min(32, Math.round(c.grid.rows) || 1));
  e.proc = keyOut(e.img, c.bg); e.gm = gridOf(e.W, e.H, c.grid); e.N = c.grid.cols * c.grid.rows;
  if (!e.err && (e.gm.fw < 8 || e.gm.fh < 8)) e.err = '칸이 너무 작아요. 열·행 수나 여백을 줄여 주세요.';
  e.empty = e.err ? [] : emptyFrames(e.proc, c, e.gm);
  if (!c.states.idle || !c.states.idle.seq.filter(k => k < e.N).length) { const k = e.empty.findIndex(x => !x); c.states.idle = { seq: [Math.max(0, k)], fps: 4, loop: true }; }
  if (c.blink != null && c.blink >= e.N) c.blink = null;
  if (e.sel >= e.N) e.sel = 0;
}
function num(id, v, step = 1, min = '', max = '') { return `<input id="${id}" class="dsel" type="number" value="${v}" step="${step}" min="${min}" max="${max}">`; }
function spEditor() {
  const e = ED, f = e.f, c = e.cfg, ok = !e.err;
  const a = c.adj[e.sel] || {};
  const html = `<h2 class="inbox-h">${esc(f.name)} 스프라이트 시트</h2>
  <p class="sm">${esc(e.name)} · ${e.W}×${e.H} · 칸 ${e.gm.fw}×${e.gm.fh}px · 프레임 ${e.N}개. 모든 처리는 이 화면 안에서만 해요.</p>
  ${e.W === CODEX_ATLAS.W && e.H === CODEX_ATLAS.H ? `<div class="sp-ok">Codex 펫 아틀라스 크기와 맞아요 (${CODEX_ATLAS.cols}열 × ${CODEX_ATLAS.rows}줄, 칸 ${CODEX_ATLAS.fw}×${CODEX_ATLAS.fh}). 줄마다 어떤 동작인지는 파일마다 달라서 짐작하지 않아요. manifest를 넣거나 아래에서 이어 주세요.</div>` : ''}
  ${e.err ? `<div class="sp-err">${esc(e.err)}</div>` : ''}${e.note ? `<p class="sm sp-note">${esc(e.note)}</p>` : ''}
  <div class="sp-cols">
  <div>
    <div class="dsec"><h3>1. 칸 나누기</h3><div class="sp-grid">
      <label>형식<select id="spPreset" class="dsel"><option value="custom"${c.preset === 'custom' ? ' selected' : ''}>직접 정하기</option><option value="codex"${c.preset === 'codex' ? ' selected' : ''}>Codex 펫 아틀라스</option></select></label>
      <div class="sp-btnwrap"><button class="btn sm" type="button" id="spAuto"${c.preset === 'codex' ? ' disabled' : ''}>자동 분할</button></div>
      <label>열(가로 칸 수)${num('spCols', c.grid.cols, 1, 1, 32)}</label><label>행(세로 칸 수)${num('spRows', c.grid.rows, 1, 1, 32)}</label>
      <label>바깥 여백 가로(px)${num('spOx', c.grid.ox, 1, 0)}</label><label>바깥 여백 세로(px)${num('spOy', c.grid.oy, 1, 0)}</label>
      <label>칸 사이 간격 가로(px)${num('spGx', c.grid.gx, 1, 0)}</label><label>칸 사이 간격 세로(px)${num('spGy', c.grid.gy, 1, 0)}</label>
      <label>칸 안쪽 잘라내기(px)${num('spInset', c.grid.inset, 1, 0)}</label><label class="sp-chk"><input type="checkbox" id="spPixel"${c.pixel ? ' checked' : ''}> 픽셀 아트처럼 선명하게</label>
    </div></div>
    <div class="dsec"><h3>2. 배경</h3><div class="sp-grid">
      <label class="sp-chk"><input type="checkbox" id="spBg"${c.bg.on ? ' checked' : ''}> 배경색 지우고 투명하게</label>
      <div class="sp-btnwrap"><button class="btn sm" type="button" id="spCorner">모서리 색 쓰기</button></div>
      <label>지울 색<input id="spBgc" type="color" class="dsel" value="${c.bg.color}"></label>
      <label>허용 범위 ${c.bg.tol}<input id="spTol" type="range" min="1" max="60" value="${c.bg.tol}"></label>
    </div><p class="sm">이미 투명한 PNG는 끄고 쓰면 돼요.</p></div>
    <div class="dsec"><h3>3. 프레임 (눌러서 고르기)</h3>
      <div class="sp-frames" style="grid-template-columns:repeat(${Math.min(c.grid.cols, 8)},minmax(0,1fr))">${Array.from({ length: e.N }, (_, k) => `<button type="button" class="sp-fr${k === e.sel ? ' on' : ''}${e.empty[k] ? ' empty' : ''}" data-fr="${k}" aria-label="${k + 1}번 프레임${e.empty[k] ? ', 빈 칸' : ''}"><canvas width="64" height="${Math.round(64 * e.gm.fh / e.gm.fw)}"></canvas><span>${k + 1}</span></button>`).join('')}</div>
      <p class="sm">상태를 고른 뒤 프레임을 누르면 그 상태의 순서 끝에 붙어요. 지금 붙는 곳: <b>${SP_STATES.find(s => s[0] === e.active)[1]}</b></p>
      <div class="sp-grid" style="margin-top:8px"><label>${e.sel + 1}번 위치 가로(px)${num('spDx', a.dx || 0)}</label><label>${e.sel + 1}번 위치 세로(px)${num('spDy', a.dy || 0)}</label>
      <label>${e.sel + 1}번 크기(%)${num('spS', a.s || 100, 1, 10, 400)}</label><div class="sp-btnwrap"><button class="btn sm" type="button" id="spAdjAll">모든 프레임에 같게</button><button class="btn sm" type="button" id="spAdjReset">초기화</button></div></div>
    </div>
  </div>
  <div>
    <div class="dsec"><h3>실시간 미리 보기</h3><div class="sp-prev"><canvas id="spBig" width="200" height="216" aria-label="선택한 상태 미리 보기"></canvas><div class="sp-pctl">
      <label class="sm">상태<select id="spPrevSel" class="dsel">${SP_STATES.map(([k, l]) => `<option value="${k}"${e.prev === k ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <label class="sp-chk sm"><input type="checkbox" id="spPrevLeft"${e.prevLeft ? ' checked' : ''}> 왼쪽으로 움직일 때</label>
      <p class="sm">분홍 십자가 발 위치예요. 모션 설정도 함께 보여 줘요.</p></div></div></div>
    <div class="dsec"><h3>4. 상태마다 프레임 잇기</h3><div class="sp-map">${SP_STATES.map(([k, l, req]) => { const s = c.states[k]; return `<div class="sp-st${e.active === k ? ' on' : ''}"><button type="button" class="sp-stb" data-act="${k}">${l}${req ? ' <b class="req">필수</b>' : ''}</button><input class="dsel" data-seq="${k}" value="${s ? seqText(s.seq) : ''}" placeholder="${req ? '예: 1, 2' : '비우면 기본'}" aria-label="${l} 프레임 순서"><input class="dsel sp-fps" type="number" min="1" max="30" data-sfps="${k}" value="${s && s.fps || ''}" placeholder="${c.fps}" aria-label="${l} 초당 프레임"><label class="sp-loop"><input type="checkbox" data-loop="${k}"${!s || s.loop !== false ? ' checked' : ''}> 반복</label></div>`; }).join('')}</div>
      <p class="sm">순서는 1, 2, 3처럼 쓰거나 1-4처럼 범위로 써요. 같은 번호를 여러 번 넣어도 돼요. 칸 옆 숫자는 초당 프레임이에요.</p></div>
    <div class="dsec"><h3>5. 모션과 방향</h3><div class="sp-grid">
      ${MOTIONS.map(([k, l]) => `<label class="sp-chk"><input type="checkbox" data-mot="${k}"${c.motion[k] ? ' checked' : ''}> ${l}</label>`).join('')}
      <label>눈 깜빡임 프레임<select id="spBlink" class="dsel"><option value="">쓰지 않기</option>${Array.from({ length: e.N }, (_, k) => `<option value="${k}"${c.blink === k ? ' selected' : ''}>${k + 1}번</option>`).join('')}</select></label>
      <label>그림이 보는 방향<select id="spFace" class="dsel"><option value="r"${c.faceRight ? ' selected' : ''}>오른쪽</option><option value="l"${!c.faceRight ? ' selected' : ''}>왼쪽</option></select></label>
      <label>기본 초당 프레임${num('spFps', c.fps, 1, 1, 30)}</label><span></span>
      <label>발 위치 가로(0~1)${num('spAx', c.ax, 0.01, 0, 1)}</label><label>발 위치 세로(0~1)${num('spAy', c.ay, 0.01, 0, 1)}</label>
    </div><p class="sm">움직이는 방향이 바뀌면 좌우를 자동으로 뒤집어요.</p></div>
  </div></div>
  <div class="dsec acts sp-foot"><button class="btn primary" type="button" id="spSave"${ok ? '' : ' disabled'}>이 스킨 등록</button><button class="btn" type="button" id="spExport"${ok ? '' : ' disabled'}>설정 내보내기</button><label class="btn file-btn">manifest·설정 넣기<input type="file" accept="application/json,.json" id="spMan" aria-label="manifest 또는 설정 파일 고르기"></label><button class="btn" type="button" id="spCancel">취소</button></div>
  <div id="spOut" hidden class="dsec"><h3>내보낸 설정</h3><textarea id="spOutTxt" class="sp-out" readonly aria-label="내보낸 설정 JSON"></textarea><p class="sm">아래 버튼으로 복사해 .json 파일로 저장해 두세요. 다시 넣을 때는 "설정 가져오기"를 쓰면 돼요.</p><div class="acts"><button class="btn sm" type="button" id="spOutCopy">복사</button><label class="sp-chk sm"><input type="checkbox" id="spOutImg" checked> 시트 그림도 함께 넣기</label></div></div>`;
  const sc = $('drawer').hidden ? 0 : $('drawer').scrollTop;
  openDrawer(html, 'sprite'); $('drawer').classList.add('wide'); $('drawer').scrollTop = sc;
  spBind(); spLoop();
}
function spBind() {
  const e = ED, c = e.cfg, re = () => { spProcess(); spEditor(); };
  const on = (id, fn, ev = 'change') => { const el = $(id); if (el) el['on' + ev] = () => fn(el); };
  [['spCols', 'cols'], ['spRows', 'rows'], ['spOx', 'ox'], ['spOy', 'oy'], ['spGx', 'gx'], ['spGy', 'gy'], ['spInset', 'inset']].forEach(([id, k]) => on(id, el => { const v = Math.max(0, Math.round(+el.value)); if (isFinite(v)) { c.grid[k] = v; c.preset = c.preset === 'codex' && ['cols', 'rows'].includes(k) ? 'custom' : c.preset; re(); } }));
  on('spPreset', el => { c.preset = el.value; re(); });
  on('spAuto', () => { const sp = autoSplit(e.proc); if (sp.cols && sp.rows) { Object.assign(c.grid, { cols: sp.cols, rows: sp.rows, ox: 0, oy: 0, gx: 0, gy: 0 }); e.note = `자동 분할: ${sp.cols}열 × ${sp.rows}줄.`; } else e.note = sp.any ? '칸 경계를 찾지 못했어요. 배경을 지운 뒤 다시 해 보거나 열·행을 직접 정해 주세요.' : '그림이 모두 투명하거나 배경으로 지워졌어요. 배경 설정을 확인해 주세요.'; re(); }, 'click');
  on('spPixel', el => { c.pixel = el.checked; });
  on('spBg', el => { c.bg.on = el.checked; re(); });
  on('spBgc', el => { c.bg.color = el.value; c.bg.on = true; re(); });
  on('spTol', el => { c.bg.tol = +el.value; re(); });
  on('spCorner', () => { const cc = cornerColor(e.img); c.bg = { on: true, color: cc.hex, tol: c.bg.tol }; re(); }, 'click');
  document.querySelectorAll('[data-fr]').forEach(b => b.onclick = () => {
    const k = +b.dataset.fr; e.sel = k;
    if (e.active) { const s = c.states[e.active] || (c.states[e.active] = { seq: [], fps: 0, loop: true }); if (s.seq.length < 64) s.seq.push(k); }
    spEditor();
  });
  const adj = () => c.adj[e.sel] || (c.adj[e.sel] = {});
  on('spDx', el => { adj().dx = +el.value || 0; spEditor(); }); on('spDy', el => { adj().dy = +el.value || 0; spEditor(); }); on('spS', el => { adj().s = Math.max(10, Math.min(400, +el.value || 100)); spEditor(); });
  on('spAdjAll', () => { const a = { ...adj() }; for (let k = 0; k < e.N; k++) c.adj[k] = { ...a }; toast('모든 프레임에 같은 위치·크기를 넣었어요.'); spEditor(); }, 'click');
  on('spAdjReset', () => { delete c.adj[e.sel]; spEditor(); }, 'click');
  on('spPrevSel', el => { e.prev = el.value; }); on('spPrevLeft', el => { e.prevLeft = el.checked; });
  document.querySelectorAll('[data-act]').forEach(b => b.onclick = () => { e.active = b.dataset.act; e.prev = e.active; spEditor(); });
  document.querySelectorAll('[data-seq]').forEach(i => i.onchange = () => { const k = i.dataset.seq, seq = parseSeq(i.value, e.N); if (!seq.length && k !== 'idle') delete c.states[k]; else c.states[k] = { ...(c.states[k] || { loop: true }), seq: seq.length ? seq : c.states.idle.seq }; e.prev = k; spEditor(); });
  document.querySelectorAll('[data-sfps]').forEach(i => i.onchange = () => { const s = c.states[i.dataset.sfps]; if (s) s.fps = Math.max(0, Math.min(30, Math.round(+i.value) || 0)); });
  document.querySelectorAll('[data-loop]').forEach(i => i.onchange = () => { const s = c.states[i.dataset.loop]; if (s) s.loop = i.checked; });
  document.querySelectorAll('[data-mot]').forEach(i => i.onchange = () => { c.motion[i.dataset.mot] = i.checked; });
  on('spBlink', el => { c.blink = el.value === '' ? null : +el.value; });
  on('spFace', el => { c.faceRight = el.value === 'r'; });
  on('spFps', el => { c.fps = Math.max(1, Math.min(30, +el.value || 8)); });
  on('spAx', el => { c.ax = Math.max(0, Math.min(1, +el.value)); }, 'input'); on('spAy', el => { c.ay = Math.max(0, Math.min(1, +el.value)); }, 'input');
  on('spMan', el => { const fl = el.files && el.files[0]; if (!fl) return; if (fl.size > 32 * 1024 * 1024) { toast('파일이 너무 커요.'); return; } const rd = new FileReader(); rd.onload = () => importJson(String(rd.result), e.f, true); rd.readAsText(fl); });
  on('spCancel', () => { URL.revokeObjectURL(e.url); const f = e.f; ED.f = null; $('drawer').classList.remove('wide'); openFriend(f.id); }, 'click');
  on('spSave', spSave, 'click');
  on('spExport', () => { $('spOut').hidden = false; spFillExport(); $('spOut').scrollIntoView && $('spOut').scrollIntoView({ block: 'nearest' }); }, 'click');
  on('spOutImg', () => spFillExport());
  on('spOutCopy', () => { const t = $('spOutTxt').value; try { navigator.clipboard.writeText(t).then(() => toast('설정을 복사했어요.'), () => { $('spOutTxt').select(); toast('복사가 막혀 있어요. 글을 직접 선택해 복사해 주세요.'); }); } catch (er) { $('spOutTxt').select(); toast('복사가 막혀 있어요. 글을 직접 선택해 복사해 주세요.'); } }, 'click');
}
function exportObj(f, cfg, imgData, W, H) {
  return { format: 'nyang-skin/2', friend: f.id, name: f.name, exported_at: new Date().toISOString(), source: { width: W, height: H }, settings: cfg, image: imgData || undefined, note: '냥\'s 작업실 스킨 설정. 이 화면 안에서만 읽어요.' };
}
function dataToBlob(u) { const [h, b64] = u.split(','), bin = atob(b64), a = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i); return new Blob([a], { type: h.slice(5, h.indexOf(';')) }); }
function blobToData(b) { return new Promise(res => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.readAsDataURL(b); }); }
function spFillExport() {
  const e = ED, withImg = $('spOutImg') && $('spOutImg').checked, done = d => { $('spOutTxt').value = JSON.stringify(exportObj(e.f, e.cfg, d, e.W, e.H), null, 1); };
  if (withImg) blobToData(e.blob).then(done); else done(null);
}
// 설정 가져오기: nyang-skin/2 (그림 포함/미포함) 또는 manifest (nyang-sprite/1과 흔한 키 이름)
function importJson(txt, f, inEditor) {
  let m; try { m = JSON.parse(txt); } catch (er) { toast('JSON 파일을 읽지 못했어요.'); return; }
  if (m && m.format === 'nyang-skin-bundle/1' && Array.isArray(m.skins)) { let n = 0; m.skins.forEach(s => { const t = byId[s.friend]; if (t && s.image) { importJson(JSON.stringify(s), t, false); n++; } }); toast(n ? `스킨 ${n}개를 불러오고 있어요.` : '그림이 들어 있는 스킨이 없어요.'); return; }
  if (m && m.format === 'nyang-skin/2' && m.settings) {
    const cfg = sanitizeCfg(m.settings);
    if (m.image && /^data:image\/(png|webp);base64,/.test(m.image)) {
      Promise.resolve(dataToBlob(m.image)).then(b => { if (inEditor || !ED.f) startEditor(f, b, (m.name || f.name) + ' 설정', cfg, '설정 파일을 불러왔어요. 확인하고 등록해 주세요.'); else saveSkin(f, b, cfg); });
    } else if (inEditor && ED.img) { ED.cfg = cfg; ED.note = '설정을 이 시트에 맞췄어요.'; spProcess(); spEditor(); }
    else { ED.pending = { f, cfg }; toast('이 설정 파일에는 그림이 없어요. 같은 시트 그림을 "스프라이트 시트"로 골라 주세요.'); }
    return;
  }
  if (!inEditor || !ED.img) { toast('manifest는 시트 그림을 고른 뒤 편집 화면에서 넣어 주세요.'); return; }
  applyManifest(m);
}
function sanitizeCfg(s) {
  const d = defaultsFor(0, 0), n = (v, a, b, def) => (typeof v === 'number' && isFinite(v) ? Math.max(a, Math.min(b, v)) : def);
  const g = s.grid || {}, out = JSON.parse(JSON.stringify(d));
  out.preset = s.preset === 'codex' ? 'codex' : 'custom';
  out.grid = { cols: n(g.cols, 1, 32, 4), rows: n(g.rows, 1, 32, 4), ox: n(g.ox, 0, 4096, 0), oy: n(g.oy, 0, 4096, 0), gx: n(g.gx, 0, 512, 0), gy: n(g.gy, 0, 512, 0), inset: n(g.inset, 0, 512, 0) };
  const bg = s.bg || {}; out.bg = { on: !!bg.on, color: /^#[0-9a-fA-F]{6}$/.test(bg.color) ? bg.color : '#FFFFFF', tol: n(bg.tol, 1, 60, 12) };
  out.adj = {}; Object.entries(s.adj || {}).forEach(([k, a]) => { if (/^\d+$/.test(k) && a) out.adj[k] = { dx: n(a.dx, -2048, 2048, 0), dy: n(a.dy, -2048, 2048, 0), s: n(a.s, 10, 400, 100) }; });
  out.ax = n(s.ax, 0, 1, 0.5); out.ay = n(s.ay, 0, 1, 0.92); out.fps = n(s.fps, 1, 30, 8); out.faceRight = s.faceRight !== false; out.pixel = !!s.pixel;
  MOTIONS.forEach(([k]) => out.motion[k] = !!(s.motion && s.motion[k]));
  out.blink = Number.isInteger(s.blink) && s.blink >= 0 ? s.blink : null;
  out.fromPreset = s.fromPreset === true; out.label = typeof s.label === 'string' ? s.label.slice(0, 40) : '';
  out.states = {}; SP_STATES.forEach(([k]) => { const v = s.states && s.states[k]; if (v && Array.isArray(v.seq)) out.states[k] = { seq: v.seq.filter(x => Number.isInteger(x) && x >= 0 && x < 1024).slice(0, 64), fps: n(v.fps, 0, 30, 0), loop: v.loop !== false }; });
  if (!out.states.idle || !out.states.idle.seq.length) out.states.idle = { seq: [0], fps: 4, loop: true };
  return out;
}
function applyManifest(m) {
  const e = ED, c = e.cfg, pos = v => (typeof v === 'number' && isFinite(v) && v > 0 ? v : null);
  const fr = m.frame || m.cell || {}, fw = pos(fr.w) || pos(fr.width) || pos(m.frame_width) || pos(m.frameWidth) || pos(m.cell_width), fh = pos(fr.h) || pos(fr.height) || pos(m.frame_height) || pos(m.frameHeight) || pos(m.cell_height);
  const gr = m.grid || {}, cols = pos(gr.cols) || pos(m.columns) || pos(m.cols) || (fw ? Math.round(e.W / fw) : null), rows = pos(gr.rows) || pos(m.rows) || (fh ? Math.round(e.H / fh) : null);
  if (cols && rows) { Object.assign(c.grid, { cols, rows, ox: 0, oy: 0, gx: 0, gy: 0 }); c.preset = (e.W === CODEX_ATLAS.W && e.H === CODEX_ATLAS.H && cols === 8 && rows === 9) ? 'codex' : 'custom'; }
  if (pos(m.fps)) c.fps = Math.min(30, m.fps);
  const an = Array.isArray(m.anchor) ? m.anchor : m.anchor && [m.anchor.x, m.anchor.y];
  if (an && an.length === 2 && an.every(v => typeof v === 'number' && v >= 0 && v <= 1)) { c.ax = an[0]; c.ay = an[1]; }
  spProcess();
  const anims = m.states || m.animations || m.motions || {}, list = Array.isArray(anims) ? anims.map(a => [a.name || a.state, a]) : Object.entries(anims);
  let hit = 0;
  list.forEach(([name, a]) => {
    const st = Object.keys(SP_SYN).find(k => SP_SYN[k].includes(String(name || '').toLowerCase())); if (!st || !a) return;
    let seq = [];
    if (Array.isArray(a.frames) || Array.isArray(a.seq)) seq = (a.frames || a.seq).filter(x => Number.isInteger(x) && x >= 0 && x < e.N);
    else { const row = typeof a === 'object' ? a.row : a; if (!Number.isInteger(row) || row < 0 || row >= c.grid.rows) return; const cnt = Number.isInteger(a.frames) ? a.frames : c.grid.cols; for (let k = 0; k < Math.min(cnt, c.grid.cols); k++) { const idx = row * c.grid.cols + k; if (!e.empty[idx]) seq.push(idx); } }
    if (!seq.length) return;
    c.states[st] = { seq, fps: pos(a.fps) ? Math.min(30, a.fps) : 0, loop: a.loop !== false }; hit++;
  });
  e.note = hit ? `manifest에서 상태 ${hit}개를 읽었어요.` : 'manifest에서 알아본 상태 이름이 없어서 직접 이어 주세요.';
  spEditor();
}
let spRaf = 0;
function spLoop() {
  cancelAnimationFrame(spRaf);
  const e = ED;
  const draw = t => {
    if (S.drawer !== 'sprite' || !e.f || e.err) return;
    const c = e.cfg, still = reduced();
    document.querySelectorAll('.sp-fr canvas').forEach(cv => {
      const k = +cv.parentElement.dataset.fr; if (cv._drawn === JSON.stringify(c.adj[k] || 0) + c.bg.color + c.bg.on + c.bg.tol) return;
      const g = cv.getContext('2d'); g.clearRect(0, 0, cv.width, cv.height); g.imageSmoothingEnabled = !c.pixel;
      drawFrame(g, e.proc, k, c, e.gm, 0, 0, cv.width, cv.height); cv._drawn = JSON.stringify(c.adj[k] || 0) + c.bg.color + c.bg.on + c.bg.tol;
    });
    const big = $('spBig');
    if (big) {
      const g = big.getContext('2d'), s = c.states[e.prev] || c.states.idle, floor = big.height - 20;
      g.clearRect(0, 0, big.width, big.height); g.fillStyle = '#FFF0F5'; g.fillRect(0, floor, big.width, 20);
      let k = still ? s.seq[0] : seqFrame(s, t, c.fps);
      if (!still && c.blink != null && s === c.states.idle && (t % 4200) < 150) k = c.blink;
      const sc = Math.min((big.width - 20) / e.gm.fw, (big.height - 30) / e.gm.fh), dw = e.gm.fw * sc, dh = e.gm.fh * sc;
      const fx = big.width / 2; let by = 0, sx = 1, sy = 1, rot = 0;
      if (!still) {
        if (c.motion.breathe && (e.prev === 'idle' || !c.states[e.prev])) { const b = Math.sin(t / 3200 * Math.PI * 2); sx = 1 + b * 0.012; sy = 1 - b * 0.012; }
        if (c.motion.walk && e.prev === 'walk') { by = -Math.abs(Math.sin(t / 340 * Math.PI)) * 4; rot = Math.sin(t / 340 * Math.PI) * 0.05; }
        if (c.motion.type && e.prev === 'typing') by = -Math.abs(Math.sin(t / 420 * Math.PI)) * 2;
        if (c.motion.jump && e.prev === 'happy') { const p = (t % 900) / 900; by = p < 0.4 ? -Math.sin(p / 0.4 * Math.PI) * 18 : 0; }
      }
      const flip = (e.prevLeft ? -1 : 1) * (c.faceRight ? 1 : -1);
      g.save(); g.translate(fx, floor + by); g.rotate(rot); g.scale(sx * flip, sy); g.imageSmoothingEnabled = !c.pixel;
      drawFrame(g, e.proc, k, c, e.gm, -c.ax * dw, -c.ay * dh, dw, dh); g.restore();
      g.strokeStyle = '#FF7FA6'; g.lineWidth = 1.5; g.beginPath(); g.moveTo(fx - 8, floor); g.lineTo(fx + 8, floor); g.moveTo(fx, floor - 8); g.lineTo(fx, floor + 8); g.stroke();
      g.fillStyle = '#9A919C'; g.font = '11px Pretendard, sans-serif'; g.fillText(`${k + 1}번 프레임`, 8, 14);
    }
    spRaf = requestAnimationFrame(draw);
  };
  spRaf = requestAnimationFrame(draw);
}
// 등록: 원본 그림 + 설정을 저장하고, 방에서 쓸 결과 아틀라스를 이 브라우저에서 만들어요
function makeSheet(img, cfg, cb) {
  const N = cfg.grid.cols * cfg.grid.rows; Object.values(cfg.states).forEach(st => { st.seq = st.seq.filter(v => v < N); if (!st.seq.length) st.seq = [0]; }); if (cfg.blink != null && cfg.blink >= N) cfg.blink = null;
  const { out, gm } = buildAtlas(img, cfg);
  out.toBlob(b => cb({ url: URL.createObjectURL(b), fw: gm.fw, fh: gm.fh, cols: cfg.grid.cols, rows: cfg.grid.rows, ax: cfg.ax, ay: cfg.ay, fps: cfg.fps, states: cfg.states, blink: cfg.blink, motion: cfg.motion, faceRight: cfg.faceRight, cfg }), 'image/png');
}
function saveSkin(f, blob, cfg, quiet) {
  const url = URL.createObjectURL(blob), img = new Image();
  img.onload = () => makeSheet(img, cfg, sh => {
    URL.revokeObjectURL(url);
    if (f.sheet) URL.revokeObjectURL(f.sheet.url);
    f.custom = null; try { localStorage.removeItem('nyang.skin.' + f.id); } catch (er) {}
    f.sheet = { ...sh, blob }; f._k = null; f._k2 = null; paint(f); renderPanel();
    if (!quiet) idb.put(f.id, { blob, cfg, name: f.name, saved_at: Date.now() }).then(() => toast(`${f.name}에게 새 스프라이트를 입혔어요.`), () => toast(`${f.name}에게 스프라이트를 입혔어요. 이 브라우저에 저장하지 못해서 새로 고치면 사라져요.`));
    if (S.drawer === 'friend') openFriend(f.id, true); else if (S.drawer === 'skins') openSkins();
  });
  img.src = url;
}
function spSave() {
  const e = ED, f = e.f; $('drawer').classList.remove('wide'); ED.f = null;
  const cfg = JSON.parse(JSON.stringify(e.cfg));
  Object.keys(cfg.states).forEach(k => { cfg.states[k].seq = cfg.states[k].seq.filter(v => v < e.N); if (!cfg.states[k].seq.length && k !== 'idle') delete cfg.states[k]; });
  if (!cfg.states.idle.seq.length) cfg.states.idle.seq = [0];
  saveSkin(f, e.blob, cfg);
  URL.revokeObjectURL(e.url); openFriend(f.id);
}
function clearSheet(f) { if (!f.sheet) return; if (f.sheet.cfg && f.sheet.cfg.fromPreset) store.set('preset.off.' + f.id, true); URL.revokeObjectURL(f.sheet.url); f.sheet = null; idb.del(f.id).catch(() => {}); }
function openSheetPicker(f, file) {
  if (!file) return;
  if (!/^image\/(png|webp)$/.test(file.type)) { toast('스프라이트 시트는 PNG나 WebP로 넣어 주세요.'); return; }
  if (file.size > 16 * 1024 * 1024) { toast('16MB보다 작은 시트를 골라 주세요.'); return; }
  const pend = ED.pending && ED.pending.f === f ? ED.pending.cfg : null; ED.pending = null;
  startEditor(f, file, file.name, pend, pend ? '가져온 설정을 이 시트에 맞췄어요.' : '');
}
function exportAll() {
  const list = ALL.filter(f => f.sheet);
  if (!list.length) { toast('내보낼 스프라이트 스킨이 아직 없어요.'); return; }
  Promise.all(list.map(f => blobToData(f.sheet.blob).then(d => exportObj(f, f.sheet.cfg, d, 0, 0)))).then(skins => {
    $('skOutTxt').value = JSON.stringify({ format: 'nyang-skin-bundle/1', exported_at: new Date().toISOString(), skins }, null, 1); $('skOut').hidden = false;
  });
}
document.addEventListener('change', e => {
  const i = e.target.closest('input[data-sheet]'); if (i) { openSheetPicker(byId[i.dataset.sheet], i.files && i.files[0]); i.value = ''; return; }
  const j = e.target.closest('input[data-skinjson]'); if (j) { const fl = j.files && j.files[0], f = byId[j.dataset.skinjson]; j.value = ''; if (!fl) return; if (fl.size > 32 * 1024 * 1024) { toast('파일이 너무 커요.'); return; } const rd = new FileReader(); rd.onload = () => importJson(String(rd.result), f, false); rd.readAsText(fl); }
});
document.addEventListener('click', e => {
  const ed = e.target.closest('[data-sheetedit]'); if (ed) { const f = byId[ed.dataset.sheetedit]; if (f.sheet) startEditor(f, f.sheet.blob, f.name + ' 시트', f.sheet.cfg, ''); }
  const ex = e.target.closest('[data-sheetexp]'); if (ex) { const f = byId[ex.dataset.sheetexp]; blobToData(f.sheet.blob).then(d => { $('skOutTxt').value = JSON.stringify(exportObj(f, f.sheet.cfg, d, 0, 0), null, 1); $('skOut').hidden = false; $('skOut').scrollIntoView && $('skOut').scrollIntoView({ block: 'nearest' }); }); }
  if (e.target.closest('#skExportAll')) exportAll();
  if (e.target.closest('#skOutCopy')) { const t = $('skOutTxt'); try { navigator.clipboard.writeText(t.value).then(() => toast('설정을 복사했어요.'), () => { t.select(); toast('복사가 막혀 있어요. 글을 직접 선택해 복사해 주세요.'); }); } catch (er) { t.select(); } }
  if (e.target.closest('[data-sample]')) { const f = byId[e.target.closest('[data-sample]').dataset.sample]; fetch('sample-4x4.png').then(r => r.blob()).then(b => startEditor(f, b, '예시 시트 (솜털 콩 4×4)', SAMPLE_CFG(), '예시 시트를 불러왔어요. 분홍(마젠타) 배경을 지우고 16개 포즈를 상태에 이어 두었어요.')).catch(() => toast('예시 시트를 불러오지 못했어요.')); }
});
const SAMPLE_CFG = () => ({ ...defaultsFor(640, 704), bg: { on: true, color: '#FF00FF', tol: 14 }, fps: 8, blink: 2, states: { idle: { seq: [0, 0, 1, 1], fps: 3, loop: true }, walk: { seq: [4, 5, 6, 7], fps: 8, loop: true }, typing: { seq: [8, 9], fps: 6, loop: true }, reading: { seq: [10], loop: true }, testing: { seq: [11], loop: true }, tool: { seq: [8, 9], fps: 4, loop: true }, reviewing: { seq: [10], loop: true }, meeting: { seq: [0, 1], fps: 2, loop: true }, handoff: { seq: [4, 5, 6, 7], fps: 8, loop: true }, waiting: { seq: [13], loop: true }, happy: { seq: [12, 0], fps: 3, loop: true }, failed: { seq: [15], loop: true }, rest: { seq: [14], loop: true }, offline: { seq: [14], loop: true }, notify: { seq: [3, 0], fps: 3, loop: true } } });
function loadSheets() {
  idb.all().catch(() => ({})).then(all => {
    Object.entries(all || {}).forEach(([id, v]) => {
      const f = byId[id]; if (!f || !v || !(v.blob instanceof Blob) || !v.cfg) return;
      saveSkin(f, v.blob, sanitizeCfg(v.cfg), true);
    });
    loadPresets(new Set(Object.keys(all || {})));
  });
}
// 프리셋 스킨: 작업실 서버·로컬 배포본의 presets/ 폴더에만 있어요. claude.ai 시안 페이지에서는 찾지 않아요.
// 내가 직접 넣은 스킨이 먼저이고, '기본 스킨으로'를 누른 친구는 프리셋을 다시 쓰지 않아요.
function loadPresets(have) {
  if (typeof fetch !== 'function' || /(^|\.)(claude\.ai|claude\.site|claudeusercontent\.com)$/.test(location.hostname)) return;
  Promise.resolve().then(() => fetch('presets/skins.json', { cache: 'no-cache' })).then(r => (r.ok ? r.json() : null)).then(m => {
    if (!m || m.format !== 'nyang-presets/1' || !Array.isArray(m.skins)) return;
    m.skins.forEach(sk => {
      const f = byId[sk.friend]; if (!f || have.has(f.id) || store.get('preset.off.' + f.id, false) || !/^[a-z0-9_-]+\.png$/.test(sk.file)) return;
      Promise.resolve().then(() => fetch('presets/' + sk.file)).then(r => (r.ok ? r.blob() : null)).then(b => { if (b && !f.sheet) saveSkin(f, b, sanitizeCfg({ ...sk.cfg, fromPreset: true, label: sk.label || '프리셋' }), true); }).catch(() => {});
    });
  }).catch(() => {});
}

// ── 카메라 ─────────────────────────────────────────
const FULL = { x0: -535, x1: 725, y0: -165, y1: 640 };
function roomsBounds(ids) {
  let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  A.ROOMS.filter(r => ids.includes(r.id)).forEach(r => [[r.x, r.y], [r.x + r.w, r.y], [r.x + r.w, r.y + r.d], [r.x, r.y + r.d]].forEach(([x, y]) => { const [a, b] = P(x, y); x0 = Math.min(x0, a); x1 = Math.max(x1, a); y0 = Math.min(y0, b); y1 = Math.max(y1, b); }));
  return { x0: x0 - 40, x1: x1 + 40, y0: y0 - 150, y1: y1 + 40 };
}
function fit(b) {
  const W = svg.clientWidth || 800, H = svg.clientHeight || 500;
  const s = Math.min(W / (b.x1 - b.x0), H / (b.y1 - b.y0));
  S.cam = { s, cx: (b.x0 + b.x1) / 2, cy: (b.y0 + b.y1) / 2, fitS: Math.min(W / (FULL.x1 - FULL.x0), H / (FULL.y1 - FULL.y0)) };
  applyCam();
}
function applyCam() {
  const W = svg.clientWidth || 800, H = svg.clientHeight || 500, c = S.cam;
  c.s = Math.max(c.fitS * 0.85, Math.min(c.fitS * 3.2, c.s));
  svg.setAttribute('viewBox', `${(c.cx - W / 2 / c.s).toFixed(1)} ${(c.cy - H / 2 / c.s).toFixed(1)} ${(W / c.s).toFixed(1)} ${(H / c.s).toFixed(1)}`);
  const cp = c.s < 0.52, k = Math.max(1, Math.min(cp ? 1.8 : 2.4, 0.95 / c.s));
  if (cp !== S.compact) { S.compact = cp; svg.classList.toggle('compact', cp); S.k = k; ALL.forEach(paint); }
  else if (Math.abs(k - (S.k || 0)) > 0.02) { S.k = k; layoutBubbles(); }
}
function zoom(k) { S.cam.s *= k; applyCam(); }
function focusFriend(f) { const [x, y] = sp(f); S.cam.cx = x; S.cam.cy = y - 40; if (S.cam.s < S.cam.fitS * 1.3) S.cam.s = S.cam.fitS * 1.5; applyCam(); }
let drag = null, moved = 0;
svg.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY, cx: S.cam.cx, cy: S.cam.cy }; moved = 0; });
addEventListener('pointermove', e => { if (!drag) return; const dx = e.clientX - drag.x, dy = e.clientY - drag.y; moved = Math.max(moved, Math.abs(dx) + Math.abs(dy)); if (moved > 5) { svg.classList.add('drag'); S.cam.cx = drag.cx - dx / S.cam.s; S.cam.cy = drag.cy - dy / S.cam.s; applyCam(); } });
addEventListener('pointerup', () => { drag = null; svg.classList.remove('drag'); });
svg.addEventListener('wheel', e => { e.preventDefault(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1); }, { passive: false });
const ro = new ResizeObserver(() => { if (!S.cam) fit(FULL); else { const ocx = S.cam.cx, ocy = S.cam.cy, rel = S.cam.s / S.cam.fitS; fit(FULL); S.cam.cx = ocx; S.cam.cy = ocy; S.cam.s = S.cam.fitS * rel; applyCam(); } });
ro.observe(svg);

// ── 선택 ─────────────────────────────────────────
function select(id, open = true) {
  S.sel = id; ALL.forEach(paint); renderPanel();
  if (id && open) { openFriend(id); heart(byId[id]); }
}
svg.addEventListener('click', e => {
  if (moved > 5) return;
  const ch = e.target.closest('.ch'); if (ch) { select(ch.dataset.id); return; }
  const rm = e.target.closest('.room'); if (rm) toggleRoom(rm.dataset.room);
});
svg.addEventListener('keydown', e => {
  if (e.key !== 'Enter' && e.key !== ' ') return;
  const ch = e.target.closest('.ch'); if (ch) { e.preventDefault(); select(ch.dataset.id); return; }
  const rm = e.target.closest('.room'); if (rm) { e.preventDefault(); toggleRoom(rm.dataset.room); }
});
function toggleRoom(id) {
  S.room = S.room === id ? null : id;
  document.querySelectorAll('.room').forEach(r => r.classList.toggle('sel', r.dataset.room === S.room));
  const r = A.ROOMS.find(x => x.id === S.room);
  if (r) { const fs = ALL.filter(f => f.room === r.id); $('roomTip').innerHTML = `<b>${r.name}</b> · 친구 ${fs.length}명${fs.length ? ' · ' + fs.map(f => esc(f.name)).join(', ') : ''}<br><span class="sm">다시 누르면 전체 보기</span>`; $('roomTip').hidden = false; }
  else $('roomTip').hidden = true;
  ALL.forEach(paint); renderPanel();
}

// ── 메뉴·층·필터 ─────────────────────────────────────
const IC = {
  studio: 'M4 11 L12 4 L20 11 V20 H4 Z M10 20 V14 H14 V20', inbox: 'M3 6 H21 V18 H3 Z M4 7 L12 13 L20 7', tasks: 'M5 5 H19 V19 H5 Z M8 12 L11 15 L16 9',
  projects: 'M3 7 H10 L12 9 H21 V19 H3 Z', meeting: 'M4 5 H20 V15 H13 L8 19 V15 H4 Z M8 10 H16', import: 'M12 4 V15 M7 10 L12 15 L17 10 M5 19 H19', friends: 'M9 10 m-3.5 0 a3.5 3.5 0 1 0 7 0 a3.5 3.5 0 1 0 -7 0 M3.5 19 C4.5 16 6.5 14.5 9 14.5 S13.5 16 14.5 19 M16.5 8 a2.6 2.6 0 1 1 0 5.2 M17 15 C19 15.5 20 17 20.5 19',
  make: 'M4 20 L14 10 M14 10 L17 7 L20 10 L17 13 Z M5 6 L7 4 M9 6 L7 8', memory: 'M4 6 H20 V10 H4 Z M5 10 V19 H19 V10 M10 14 H14', energy: 'M13 3 L6 13 H11 L10 21 L18 10 H13 Z',
  decor: 'M12 3 C7 3 3 7 3 12 C3 16 6 19 9 19 C10 19 11 18 11 17 C11 15 12 14 14 14 H17 C19 14 21 12 21 10 C21 6 17 3 12 3 Z', settings: 'M12 8.8 a3.2 3.2 0 1 0 0.01 0 M12 2.8 V5.8 M12 18.2 V21.2 M2.8 12 H5.8 M18.2 12 H21.2',
};
const MENU = [{ id: 'studio', l: '작업실' }, { id: 'inbox', l: '우편함' }, { id: 'tasks', l: '업무' }, { id: 'meeting', l: '회의실' }, { id: 'projects', l: '프로젝트·기록' }, { id: 'import', l: '대화 가져오기' }, { id: 'friends', l: '친구들' }, { id: 'make', l: '제작실' }, { id: 'memory', l: '기억 서랍' }, { id: 'energy', l: '에너지' }, { id: 'decor', l: '스킨 꾸미기' }, { id: 'settings', l: '설정' }].filter(m => !(LIVE && ['make', 'memory'].includes(m.id)));   // 아직 없는 화면은 실제 작업실에서 숨겨요
$('menu').innerHTML = MENU.map(m => `<li><button type="button" data-menu="${m.id}" class="${m.id === 'studio' ? 'on' : ''}" title="${m.l}"${m.id === 'studio' ? ' aria-current="page"' : ''}><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${IC[m.id]}"/></svg><span>${m.l}</span>${m.id === 'inbox' ? '<b class="badge">0</b>' : ''}</button></li>`).join('');
function goMenu(id) {
  if (id === 'studio') { closeDrawer(); fit(FULL); scrollTo({ top: 0, behavior: 'smooth' }); }
  else if (id === 'inbox') openInbox();
  else if (id === 'tasks') openTasks();
  else if (id === 'friends') { closeDrawer(); $('groups').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  else if (id === 'energy') { closeDrawer(); $('energySec').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  else if (id === 'make') { closeDrawer(); fitFloor('3F'); toast('제작실로 화면을 옮겼어요. 콘텐츠 관리 화면은 다음 단계예요.'); }
  else if (id === 'settings') openConn();
  else if (id === 'decor') openSkins();
  else if (window.NyangChat && NyangChat.menu(id)) {}
  else toast(`${MENU.find(m => m.id === id).l} 화면은 다음 단계에서 만들어요. 이 시안은 작업실 중심이에요.`);
}
document.addEventListener('click', e => {
  const m = e.target.closest('[data-menu],[data-menu-go]'); if (m) goMenu(m.dataset.menu || m.dataset.menuGo);
  const r = e.target.closest('.row'); if (r) { const f = byId[r.dataset.f]; select(f.id); focusFriend(f); }
  const ok = e.target.closest('[data-ok]'); if (ok) decide(ok.dataset.ok, true);
  const no = e.target.closest('[data-no]'); if (no) decide(no.dataset.no, false);
  const cp = e.target.closest('[data-copy]'); if (cp) copyBrief(byId[cp.dataset.copy], $('cmdIn').value);
  const fb = e.target.closest('[data-fb]'); if (fb) { addEvent(byId[fb.dataset.fb], '사장님 피드백 1건 기록 (데모)', 'info'); toast('피드백을 기록했어요 (데모).'); openFriend(fb.dataset.fb, true); }
  const pet = e.target.closest('[data-pet]'); if (pet) heart(byId[pet.dataset.pet]);
});
const FLOORS = [['전체', '모든 방', ['dev', 'make', 'lab', 'meet', 'rest']], ['3F', '콘텐츠·디자인', ['make']], ['2F', '개발실·회의실', ['dev', 'meet']], ['1F', '라운지·비서·연구', ['lab', 'rest']]];
$('floorBtns').innerHTML = FLOORS.map(([k, l]) => `<button type="button" data-floor="${k}" class="${k === '전체' ? 'on' : ''}" title="${k} ${l}"><b>${k === '전체' ? 'All' : k}</b><span>${l}</span></button>`).join('');
function fitFloor(k) { const f = FLOORS.find(x => x[0] === k); document.querySelectorAll('[data-floor]').forEach(b => b.classList.toggle('on', b.dataset.floor === k)); fit(k === '전체' ? FULL : roomsBounds(f[2])); }
$('floorBtns').addEventListener('click', e => { const b = e.target.closest('[data-floor]'); if (b) fitFloor(b.dataset.floor); });
function setProjects(names) {
  if (S.proj !== '전체' && !names.includes(S.proj)) S.proj = '전체';
  const keep = $('cmdProj').value;
  $('projSel').innerHTML = ['전체', ...names].map(p => `<option${p === S.proj ? ' selected' : ''}>${esc(p)}</option>`).join('');
  $('cmdProj').innerHTML = names.length ? names.map(p => `<option${p === keep ? ' selected' : ''}>${esc(p)}</option>`).join('') : '<option value="">프로젝트 없음</option>';
  ALL.forEach(f => { if (f.el) paint(f); });
}
$('projSel').onchange = e => { S.proj = e.target.value; store.set('proj', S.proj); ALL.forEach(paint); renderPanel(); };
$('cmdTo').innerHTML = `<option value="auto">${LIVE ? '@한도 넉넉한 친구' : '@냥핸드가 배정'}</option>` + FR.map(f => `<option value="${f.id}">@${f.name}</option>`).join('');
setProjects(LIVE ? [] : PROJECTS);
document.querySelector('.tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { S.win = b.dataset.w; store.set('win', S.win); renderQuota(); } });
$('refresh').onclick = () => {
  if (LIVE) { if (window.NyangChat) NyangChat.refresh().then(() => toast('서버가 받은 최신 한도를 다시 읽었어요.')).catch(() => toast('서버에 닿지 않았어요.')); return; }
  if (Date.now() < S.cool) { toast(`조금 전에 확인했어요. ${Math.ceil((S.cool - Date.now()) / 1000)}초 뒤에 다시 확인할 수 있어요.`); return; }
  S.cool = Date.now() + 30000; Object.values(QUOTA).forEach(q => { if (!q.na) { q.obs = 0; q.q = 'verified'; } });
  renderQuota(); addEvent(null, '한도 다시 확인 (데모 값)', 'info'); toast('한도를 다시 확인했어요. 데모 값이에요.');
};
$('apprBtn').onclick = openInbox; $('connBtn').onclick = openConn; $('settingsBtn').onclick = openConn;
$('energyBtn').onclick = () => $('energySec').scrollIntoView({ behavior: 'smooth', block: 'start' });
$('drawerClose').onclick = closeDrawer; $('scrim').onclick = closeDrawer;
addEventListener('keydown', e => { if (e.key === 'Escape') { if (!$('drawer').hidden) closeDrawer(); else if (S.room) toggleRoom(S.room); } });
$('zoomFull').onclick = () => { const on = $('canvasWrap').classList.toggle('full'); $('zoomFull').setAttribute('aria-label', on ? '전체 화면 닫기' : '전체 화면'); };
$('zoomIn').onclick = () => zoom(1.25); $('zoomOut').onclick = () => zoom(0.8); $('zoomFit').onclick = () => fitFloor('전체');
$('collapseBtn').onclick = () => { $('app').classList.toggle('collapsed'); };
$('tlToggle').onclick = () => { const o = $('tl').classList.toggle('open'); $('tlToggle').setAttribute('aria-expanded', o); };
$('tlRec').onclick = () => { if (LIVE && window.NyangChat) { NyangChat.history(); return; } S.replay = true; $('replayBanner').hidden = false; $('tl').classList.add('open'); $('tlToggle').setAttribute('aria-expanded', true); };
$('replayOff').onclick = () => { S.replay = false; $('replayBanner').hidden = true; $('tl').classList.remove('open'); };
let realBak = null;
$('dReal').onchange = e => {
  const f = byId.chii; clearTimeout(f.timer); f.forced = false;
  if (e.target.checked) {
    realBak = { script: f.script, sess: f.sess, ctx: f.ctx, q: QUOTA.codex, c: CAPV.codex };
    f.script = [{ st: 'idle', b: '세션 5개 · 모두 대기', sticky: true }]; f.sess = REAL.sess; f.model = REAL.model;
    f.ctx = { v: '—', s: '아직 관측 안 됨', q: 'na', note: '세션이 열려 있을 때 토큰 사용량을 받아요. 분모를 모르면 %로 보여 주지 않아요.' };
    QUOTA.codex = REAL.quota; CAPV.codex = REAL.caps;
    addEvent(f, '내 Mac 스냅샷 모양으로 바꿈 (12/29 관측 · 실시간 아님)', 'info');
  } else if (realBak) {
    Object.assign(f, { script: realBak.script, sess: realBak.sess, ctx: realBak.ctx, model: null }); QUOTA.codex = realBak.q; CAPV.codex = realBak.c;
    addEvent(f, '데모 상태 머신으로 돌아감', 'info');
  }
  f.i = 0; next(f); renderPanel();
};
$('dPause').onchange = e => { S.paused = e.target.checked; toast(S.paused ? '자동 진행을 멈췄어요.' : '자동 진행을 다시 켰어요.'); };
$('dMotion').onchange = e => document.documentElement.classList.toggle('rm', e.target.checked);
$('dSleep').onchange = e => {
  S.sleep = e.target.checked; const last = hm(new Date());
  FR.filter(isLocal).forEach(f => {
    if (S.sleep) { clearTimeout(f.timer); f.prev = { st: f.st, b: f.b }; setSt(f, 'offline', `연결 끊김 · 마지막 확인 ${last}`); }
    else { setSt(f, f.prev.st, f.prev.b); if (f.prev.st !== 'waiting') f.timer = setTimeout(() => next(f), 2500); }
  });
  addEvent(null, S.sleep ? 'Mac 잠자기 · 로컬 친구 3명 연결 끊김' : '연결 다시 됨 · 스냅샷 기준으로 다시 맞춤', S.sleep ? 'off' : 'work');
  $('connTxt').innerHTML = S.sleep ? '연결 <b>0</b>/6' : '연결 <b>3</b>/6'; document.querySelector('#connBtn .dot').classList.toggle('ok', !S.sleep);
};

// ── 지시 ─────────────────────────────────────────
function brief(f, text) {
  return `[업무 브리프 · 냥's 작업실]\n받는 친구: ${f.name} (${PROV[f.prov].name})\n프로젝트: ${$('cmdProj').value}\n업무 목표: ${text || '(여기에 목표를 적어 주세요)'}\n산출물 형식: \n맥락: \n제한·승인: 외부 발송·결제·게시는 사장님 승인 후\n`;
}
async function copyBrief(f, text) {
  try { await navigator.clipboard.writeText(brief(f, text)); toast(`${PROV[f.prov].name}에 붙여 넣을 업무 브리프를 복사했어요.`); }
  catch (e) { toast('이 화면에서는 복사가 막혀 있어요. 브리프 내용은 상세 화면에서 볼 수 있어요.'); }
  addEvent(f, '업무 브리프 복사 · 수동 전달 대기', 'man');
}
$('cmdForm').addEventListener('submit', e => {
  e.preventDefault();
  const act = e.submitter ? e.submitter.dataset.act : 'do', text = $('cmdIn').value.trim(), to = $('cmdTo').value;
  if (!text) { toast('하고 싶은 일을 먼저 적어 주세요.'); $('cmdIn').focus(); return; }
  if (LIVE && window.NyangChat) {   // 여기서는 대화 창에 적어 두기만 해요. 보내기는 대화 창에서 직접 눌러요
    const pick = to === 'auto' ? NyangChat.pickFriend() : { f: byId[to] };
    if (!pick) { toast('지금 일할 수 있는 친구가 없어요. 위쪽 AI 연결을 눌러 확인해 주세요.'); return; }
    const ask = act === 'plan' ? `${text}\n\n먼저 계획만 알려 줘. 내가 확인하기 전에는 파일을 바꾸지 마.` : text;
    NyangChat.prefill(pick.f, ask, $('cmdProj').value || null); if (pick.why) setTimeout(() => toast(`${pick.f.name}에게 적어 뒀어요. ${pick.why}.`), 400);
    $('cmdIn').value = ''; document.querySelector('.cmd').classList.remove('open'); return;
  }
  const short = text.length > 24 ? text.slice(0, 24) + '…' : text;
  if (act === 'plan') { addEvent(null, `'${short}' 계획 초안 3단계 (데모 · 실행 안 함)`, 'info'); toast('냥핸드가 계획 초안을 만들었어요. 데모라 실제로 실행되지 않아요.'); }
  else if (to === 'auto') { addEvent(null, `'${short}' 배정 후보: 치이카와 (데모 · 실행 안 함)`, 'info'); toast('냥핸드가 배정 후보를 골랐어요. 실제 실행은 연결 단계에서 열려요.'); }
  else { const f = byId[to]; if (PROV[f.prov].mode === 'manual') copyBrief(f, text); else if (window.NyangChat) NyangChat.prefill(f, text); else { addEvent(f, `지시 초안 저장: '${short}' (데모 · 실행 안 함)`, 'info'); toast(`${f.name}에게 보낼 지시를 저장했어요. 데모라 실행되지 않아요.`); } }
  $('cmdIn').value = ''; document.querySelector('.cmd').classList.remove('open');
});
$('fab').onclick = () => { const c = document.querySelector('.cmd'); c.classList.toggle('open'); if (c.classList.contains('open')) $('cmdIn').focus(); };
document.querySelector('.mnav').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  document.querySelectorAll('.mnav button').forEach(x => x.classList.toggle('on', x === b));
  ({ studio: () => goMenu('studio'), tasks: openTasks, inbox: openInbox, friends: () => goMenu('friends'), more: openMore })[b.dataset.m]();
});

let tt = 0;
function toast(t) { const el = $('toast'); el.textContent = t; el.hidden = false; clearTimeout(tt); tt = setTimeout(() => el.hidden = true, 3200); }

// ── 시작 ─────────────────────────────────────────
if (!LIVE) {
  addEvent(null, '오늘 계획 3건 정리 (데모)', 'info', ago(42));
  addEvent(byId.fox, '수동 동기화 · 리서치 메모 1건 가져옴', 'man', ago(30));
  addEvent(byId.usagi, '세션 3개 관찰 시작', 'work', ago(25));
  addEvent(byId.chii, '출석 화면 작업 시작', 'work', ago(12));
} else {
  document.documentElement.classList.add('live');
  document.documentElement.classList.toggle('rm', store.get('rm', false));
  document.title = "냥's 작업실"; $('demoCtl').hidden = true; $('connTxt').innerHTML = 'Mac <b>확인 중</b>'; document.querySelector('#connBtn .dot').classList.remove('ok');
  const bd = document.querySelector('.demo-badge'); if (bd) bd.hidden = true;
  renderTimeline();
}
buildChars(); depthSort(); renderPanel(); renderCounts(); loadSheets();
ALL.forEach((f, i) => setTimeout(() => next(f), 200 + i * 350));
// 하치와레의 첫 단계는 승인 대기라 시작 이벤트를 조금 앞 시각으로 남겨요
if (!LIVE) setTimeout(() => { const a = S.approvals.find(x => x.fid === 'hachi'); if (a) { a.at = ago(3); a.exp = new Date(a.at.getTime() + 30 * 60000); } addEvent(byId.hachi, '파일 쓰기 승인 요청', 'wait', ago(3)); S.events.sort((x, y) => y.t - x.t); renderTimeline(); }, 700);
setInterval(() => { if (!S.drawer) renderQuota(); }, 60000);
// ── 라이브: 작업실 서버 값 그리기 (상태 조회만, 모델 호출 없음) ──────────
const SST = { IDLE: 'idle', UNKNOWN: 'idle', ACTIVE: 'typing', THINKING: 'typing', WORKING: 'typing', READING: 'reading', TESTING: 'testing', REVIEWING: 'reviewing', WAITING_APPROVAL: 'waiting', WAITING_INPUT: 'waiting', LIMIT_PAUSED: 'rest', FAILED: 'failed', COMPLETED: 'happy', MANUAL: 'manual' };
const SSTL = { IDLE: '대기', UNKNOWN: '상태 알 수 없음', ACTIVE: '작업 중', THINKING: '생각 중', WORKING: '작업 중', READING: '읽는 중', TESTING: '테스트 중', REVIEWING: '검수 중', WAITING_APPROVAL: '승인 기다림', WAITING_INPUT: '내 답 기다림', LIMIT_PAUSED: '한도 휴식', FAILED: '실패', COMPLETED: '작업 끝', MANUAL: '수동' };
const RANK = ['WAITING_APPROVAL', 'WAITING_INPUT', 'FAILED', 'TESTING', 'REVIEWING', 'READING', 'WORKING', 'ACTIVE', 'THINKING', 'LIMIT_PAUSED', 'COMPLETED', 'IDLE', 'MANUAL', 'UNKNOWN'];
function applySnapshot(snap) {
  if (!LIVE || !snap) return;
  const emp = {}; (snap.employees || []).forEach(e => { const f = ALL.find(x => x.name === e.display_name); if (f) emp[e.id] = f; });
  const by = {}; (snap.sessions || []).forEach(x => { const f = emp[x.employee_id]; if (f) (by[f.id] = by[f.id] || []).push(x); });
  const obs = snap.connections && snap.connections.observed;
  Object.keys(PROV).forEach(k => { if (PROV[k].mode === 'auto') PROV[k].modeL = PROV[k].modeL === '서버 확인 전' ? (obs ? 'Mac 연결됨' : '확인 중') : PROV[k].modeL; });
  FR.forEach(f => {
    const list = (by[f.id] || []).slice().sort((a, b) => RANK.indexOf(a.state) - RANK.indexOf(b.state));
    const top = list[0], manual = PROV[f.prov].mode === 'manual';
    f.sess = list.map(x => ({ ref: x.cwd_label || String(x.provider_session_ref || '').slice(0, 14), st: SSTL[x.state] || '—', ctx: x.context && x.context.used_pct != null ? Math.round(x.context.used_pct) + '%' : '—' }));
    const c = top && top.context;
    f.ctx = c && c.used_pct != null ? { v: '기억 ' + Math.round(c.used_pct) + '%', s: c.used_tokens != null && c.window_tokens ? `${Math.round(c.used_tokens / 1000)}k / ${Math.round(c.window_tokens / 1000)}k 토큰` : '—', q: 'verified', note: '작업실 서버가 받은 값' } : { v: '—', s: '—', q: 'na', note: '서버가 알려 주지 않았어요' };
    let st, b;
    if (!top) { st = manual ? 'manual' : 'idle'; b = manual ? '수동 연결' : '다음 지시 기다리는 중'; }
    else if (top.overlay === 'OFFLINE') { st = 'offline'; b = '연결 끊김'; }
    else { st = SST[top.state] || 'idle'; b = (SSTL[top.state] || '—') + (list.length > 1 ? ` · 세션 ${list.length}개` : '') + (top.overlay === 'STALE' ? ' · 오래된 값' : ''); }
    if (manual && top && top.manual_status) b = top.manual_status;
    f.script = [{ st, b, sticky: true }];
    if (!f.walking && (f.st !== st || f.b !== b) && !f.forced) { clearTimeout(f.timer); f.i = 0; next(f); }
  });
  (snap.quotas || []).forEach(q => { const k = PK[q.provider]; if (k) QUOTA[k] = { live: true, status: q.status, windows: q.windows || [], reason: q.reason }; });
  Object.keys(QUOTA).forEach(k => { if (QUOTA[k].status === 'pending' && PROV[k].mode === 'manual') QUOTA[k] = { live: true, status: 'manual' }; });
  S.liveAppr = snap.approvals_pending || 0; S.budget = snap.budget || null; S.liveAt = new Date();
  renderPanel(); renderCounts();
}
const EVL = { 'session.discovered': '세션 발견', 'session.started': '세션 시작', 'session.ended': '세션 끝', 'session.status': '상태 바뀜', 'turn.started': '작업 시작', 'turn.completed': '작업 끝', 'turn.interrupted': '중단됨', 'tool.started': '도구 실행', 'tool.completed': '도구 끝', 'approval.requested': '승인 요청', 'approval.resolved': '승인 처리', 'input.requested': '답 기다림', 'context.updated': '기억 갱신', 'quota.updated': '한도 갱신', 'connection.lost': '연결 끊김', 'connection.restored': '연결 복구', 'run.failed': '실패', 'run.completed': '완료', 'artifact.added': '결과 추가', 'handoff.accepted': '인수인계 받음', 'review.verdict': '검수 결과', 'manual.status_set': '수동 상태' };
const EVK = { 'approval.requested': 'wait', 'input.requested': 'wait', 'run.failed': 'bad', 'connection.lost': 'bad', 'quota.updated': 'info', 'manual.status_set': 'man' };
function applyEvents(evs, snap) {
  if (!LIVE) return;
  const emp = {}; ((snap && snap.employees) || []).forEach(e => { const f = ALL.find(x => x.name === e.display_name); if (f) emp[e.id] = f; });
  const sess = {}; ((snap && snap.sessions) || []).forEach(x => { if (emp[x.employee_id]) sess[x.provider_session_ref] = emp[x.employee_id]; });
  (evs || []).forEach(e => {
    if (e.type === 'context.updated' || e.type === 'quota.updated') return;
    const f = sess[e.provider_session_ref] || FR.find(x => PROV[x.prov] && PK[e.provider] === x.prov) || null;
    S.events.unshift({ t: new Date(e.observed_at), fid: f ? f.id : null, who: f ? f.name : '작업실', text: EVL[e.type] || e.type, kind: EVK[e.type] || 'work' });
  });
  S.events.sort((x, y) => y.t - x.t); S.events.length = Math.min(S.events.length, 60); renderTimeline();
}

// chat.js(채팅·회의실·기록)와 잇는 창구. 서랍·우편함·목록 함수는 바꿔 끼울 수 있어요.
window.Studio = { LIVE, setProjects, roomLeft, applySnapshot, applyEvents, $, esc, hm, md, store, S, FR, ALL, byId, PROV, CAPV, CAPN, PROJECTS, SPOT, HUB, STM, MASCOT, REAL, NS, SC, hOf, portrait, setSt, next, walkTo, toast, addEvent, select, copyBrief, pending, isLocal,
  get openFriend() { return openFriend; }, set openFriend(f) { openFriend = f; },
  get openDrawer() { return openDrawer; }, set openDrawer(f) { openDrawer = f; },
  get openInbox() { return openInbox; }, set openInbox(f) { openInbox = f; },
  get renderCounts() { return renderCounts; }, set renderCounts(f) { renderCounts = f; },
  get renderPanel() { return renderPanel; }, set renderPanel(f) { renderPanel = f; } };
$('apprBtn').onclick = () => openInbox();
}
