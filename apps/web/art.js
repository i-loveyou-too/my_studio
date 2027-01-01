/* 냥's 작업실 시안 v2 — 원본 그림 (방·가구·친구 기본 스킨). 모든 그림은 이 파일에서 직접 그린 SVG입니다. */
{
const ZS = 34;                       // 높이 1칸의 화면 픽셀
const LN = '#4B4249';                // 선 색
const P = (x, y, z = 0) => [(x - y) * 32, (x + y) * 16 - z * ZS];
const pts = a => a.map(p => p.map(n => n.toFixed(1)).join(',')).join(' ');
const poly = (a, f, extra = '') => `<polygon points="${pts(a)}" fill="${f}" ${/\bstroke=/.test(extra) ? '' : `stroke="${LN}" `}stroke-width="1.25" stroke-linejoin="round" ${extra}/>`;
const line = (a, b, c = LN, w = 1.1, o = 1) => `<line x1="${a[0].toFixed(1)}" y1="${a[1].toFixed(1)}" x2="${b[0].toFixed(1)}" y2="${b[1].toFixed(1)}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" opacity="${o}"/>`;

function shade(hex, f) {
  const n = parseInt(hex.slice(1), 16);
  const c = [n >> 16, (n >> 8) & 255, n & 255].map(v => Math.max(0, Math.min(255, Math.round(f < 0 ? v * (1 + f) : v + (255 - v) * f))));
  return '#' + c.map(v => v.toString(16).padStart(2, '0')).join('');
}
// 상자: 윗면, 앞-왼쪽(y+d) 면, 앞-오른쪽(x+w) 면. 빛은 왼쪽 위에서
function box(x, y, z, w, d, h, col, o = {}) {
  const t = o.t || shade(col, 0.35), l = o.l || col, r = o.r || shade(col, -0.07);
  return poly([P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)], l) +
         poly([P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)], r) +
         poly([P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)], t);
}
// 바닥에 떨어지는 평평한 그림자
const shadow = (x, y, w, d, k = 0.35) => poly([P(x + k, y + k), P(x + w + k, y + k), P(x + w + k, y + d + k), P(x + k, y + d + k)], 'rgba(120,80,100,.10)', 'stroke="none"');
const floorRect = (x, y, w, d, f, extra = '') => poly([P(x, y), P(x + w, y), P(x + w, y + d), P(x, y + d)], f, extra);
const onWallX = (y1, y2, z1, z2, f, ex = '') => poly([P(0.02, y1, z1), P(0.02, y2, z1), P(0.02, y2, z2), P(0.02, y1, z2)], f, ex);
const onWallY = (x1, x2, z1, z2, f, ex = '') => poly([P(x1, 0.02, z1), P(x2, 0.02, z1), P(x2, 0.02, z2), P(x1, 0.02, z2)], f, ex);
function isoEllipse(cx, cy, z, r, f, ex = '') {
  const [sx, sy] = P(cx, cy, z);
  return `<ellipse cx="${sx.toFixed(1)}" cy="${sy.toFixed(1)}" rx="${(r * 45.25).toFixed(1)}" ry="${(r * 22.6).toFixed(1)}" fill="${f}" ${/\bstroke=/.test(ex) ? '' : `stroke="${LN}" stroke-width="1.25"`} ${ex}/>`;
}

// ── 팔레트 ─────────────────────────────────────────
const C = {
  white: '#FFFFFF', desk: '#FFFFFF', deskSide: '#F1EDF3', lav: '#CDBFF2', pink: '#F9C9D7', pinkD: '#F2A9BF', mint: '#BFE7D5', sky: '#CFE4FA',
  butter: '#FFE7A6', peach: '#FFD2BE', leaf: '#86C79A', leaf2: '#A9DCB5', screen: '#D9ECFF', metal: '#B9B2BE',
};

// ── 가구 ──────────────────────────────────────────
function desk(x, y, w = 2.8, d = 1.1) {
  return shadow(x, y, w, d) +
    box(x + 0.1, y + d - 0.22, 0, 0.14, 0.14, 1, C.deskSide) + box(x + 0.1, y + 0.08, 0, 0.14, 0.14, 1, C.deskSide) +
    box(x + w - 0.95, y + 0.08, 0, 0.85, d - 0.18, 0.96, C.white, { r: '#F3F0F5' }) +
    line(P(x + w - 0.9, y + d - 0.1, 0.66), P(x + w - 0.15, y + d - 0.1, 0.66), '#D9D2DE') + line(P(x + w - 0.9, y + d - 0.1, 0.33), P(x + w - 0.15, y + d - 0.1, 0.33), '#D9D2DE') +
    line(P(x + w - 0.62, y + d - 0.1, 0.82), P(x + w - 0.44, y + d - 0.1, 0.82), LN, 1.6) + line(P(x + w - 0.62, y + d - 0.1, 0.5), P(x + w - 0.44, y + d - 0.1, 0.5), LN, 1.6) +
    box(x, y, 0.96, w, d, 0.12, C.desk, { l: '#F6F2F7', r: '#ECE6EF' });
}
function monitor(x, y, z = 1.08, w = 1.2, glow = C.screen) {
  const s = box(x + w / 2 - 0.22, y + 0.02, z, 0.44, 0.26, 0.04, '#E7E2EA') + box(x + w / 2 - 0.06, y + 0.08, z + 0.04, 0.12, 0.1, 0.26, '#E7E2EA') + box(x, y, z + 0.28, w, 0.1, 0.74, '#5E5663', { t: '#7A7280' });
  const q = (a, b, c2, d2) => [P(x + a, y + 0.11, z + b), P(x + c2, y + 0.11, z + b), P(x + c2, y + 0.11, z + d2), P(x + a, y + 0.11, z + d2)];
  return s + poly(q(0.07, 0.34, w - 0.07, 0.96), glow) + poly(q(0.14, 0.72, 0.62, 0.86), '#FFFFFF', 'stroke="none" opacity=".9"') +
    poly(q(0.14, 0.44, 0.48, 0.64), '#F9C9D7', 'stroke="none"') + poly(q(0.56, 0.44, w - 0.14, 0.64), '#BFE7D5', 'stroke="none"');
}
const laptop = (x, y, z = 1.08) => box(x, y, z, 0.8, 0.5, 0.04, '#E9E4EC') + poly([P(x, y, z + 0.04), P(x + 0.8, y, z + 0.04), P(x + 0.8, y - 0.05, z + 0.52), P(x, y - 0.05, z + 0.52)], '#5E5663') + poly([P(x + 0.06, y - 0.01, z + 0.1), P(x + 0.74, y - 0.01, z + 0.1), P(x + 0.74, y - 0.05, z + 0.46), P(x + 0.06, y - 0.05, z + 0.46)], C.screen, 'stroke="none"');
const keyboard = (x, y) => box(x, y, 1.08, 0.86, 0.28, 0.04, '#FFFFFF', { l: '#EEE9F1' });
const mug = (x, y, z, c = C.pink) => box(x, y, z, 0.17, 0.17, 0.2, c);
function chair(x, y, c = C.lav) {
  const [a, b] = P(x + 0.3, y + 0.3, 0);
  return `<ellipse cx="${a}" cy="${b + 2}" rx="20" ry="9" fill="rgba(120,80,100,.10)"/>` + box(x + 0.26, y + 0.26, 0.06, 0.08, 0.08, 0.44, C.metal) +
    `<g stroke="${LN}" stroke-width="1.1">${[[-14, 0], [14, 0], [0, 7], [0, -6]].map(([dx, dy]) => `<circle cx="${a + dx}" cy="${b + dy}" r="2.3" fill="#7A7280"/>`).join('')}</g>` +
    box(x, y, 0.5, 0.62, 0.62, 0.12, c) + box(x, y, 0.62, 0.62, 0.12, 0.62, c, { t: shade(c, 0.4) }) + box(x + 0.12, y + 0.02, 1.0, 0.38, 0.06, 0.04, shade(c, 0.5));
}
function plant(x, y, s = 1, z = 0, pot = C.white) {
  const [cx, cy] = P(x + 0.25, y + 0.25, z + 0.5 * s);
  const leaf = (dx, dy, rx, ry, rot, f) => `<ellipse cx="${(cx + dx * s).toFixed(1)}" cy="${(cy + dy * s).toFixed(1)}" rx="${rx * s}" ry="${ry * s}" fill="${f}" transform="rotate(${rot} ${(cx + dx * s).toFixed(1)} ${(cy + dy * s).toFixed(1)})"/>`;
  const vein = (dx, dy, len, rot) => `<line x1="${(cx + dx * s).toFixed(1)}" y1="${(cy + dy * s + len * s / 2).toFixed(1)}" x2="${(cx + dx * s).toFixed(1)}" y2="${(cy + dy * s - len * s / 2).toFixed(1)}" stroke="${LN}" stroke-width=".8" opacity=".35" transform="rotate(${rot} ${(cx + dx * s).toFixed(1)} ${(cy + dy * s).toFixed(1)})"/>`;
  return (z === 0 ? shadow(x, y, 0.5, 0.5, 0.18) : '') + box(x, y, z, 0.5, 0.5, 0.42 * s, pot, { t: '#C9A890', r: shade(pot, -0.06) }) +
    `<g stroke="${LN}" stroke-width="1.2">${leaf(-11, -9, 7, 14, -38, C.leaf)}${leaf(11, -10, 7, 15, 34, C.leaf2)}${leaf(-4, -20, 7, 15, -10, C.leaf2)}${leaf(5, -19, 6.5, 14, 14, C.leaf)}</g>` +
    vein(-11, -9, 18, -38) + vein(11, -10, 20, 34) + vein(-4, -20, 20, -10) + vein(5, -19, 18, 14);
}
function shelf(x, y, w, d, h, books, levels = 3) {
  let s = shadow(x, y, w, d) + box(x, y, 0, w, d, h, C.white, { l: '#FBF9FC', r: '#EFEAF2' });
  for (let i = 1; i < levels; i++) s += line(P(x + 0.06, y + d, h * i / levels), P(x + w - 0.06, y + d, h * i / levels), '#DCD4E0', 1.2);
  books.forEach((c, i) => {
    const lvl = i % levels, k = Math.floor(i / levels), bw = 0.16;
    s += box(x + 0.15 + k * (bw + 0.05), y + d - 0.32, h * lvl / levels + 0.02, bw, 0.28, h / levels * (0.62 + (i % 3) * 0.1), c);
  });
  return s;
}
function windowY(x1, x2, z1, z2) {
  const m = (x1 + x2) / 2;
  return onWallY(x1 - 0.06, x2 + 0.06, z1 - 0.06, z2 + 0.06, '#FFFFFF') + onWallY(x1 + 0.06, m - 0.04, z1 + 0.06, z2 - 0.06, '#DDEEFF') + onWallY(m + 0.04, x2 - 0.06, z1 + 0.06, z2 - 0.06, '#DDEEFF') +
    onWallY(x1 + 0.2, x1 + 0.5, z2 - 0.5, z2 - 0.14, 'rgba(255,255,255,.8)', 'stroke="none"') +
    onWallY(x1 - 0.32, x1 - 0.04, z1 - 0.2, z2 + 0.2, C.pink) + onWallY(x2 + 0.04, x2 + 0.32, z1 - 0.2, z2 + 0.2, C.pink) +
    onWallY(x1 - 0.2, x2 + 0.2, z1 - 0.16, z1 - 0.06, '#FFFFFF');
}
function windowX(y1, y2, z1, z2) {
  const m = (y1 + y2) / 2;
  return onWallX(y1 - 0.06, y2 + 0.06, z1 - 0.06, z2 + 0.06, '#FFFFFF') + onWallX(y1 + 0.06, m - 0.04, z1 + 0.06, z2 - 0.06, '#DDEEFF') + onWallX(m + 0.04, y2 - 0.06, z1 + 0.06, z2 - 0.06, '#DDEEFF') +
    onWallX(y1 + 0.2, y1 + 0.5, z2 - 0.5, z2 - 0.14, 'rgba(255,255,255,.8)', 'stroke="none"') +
    onWallX(y1 - 0.32, y1 - 0.04, z1 - 0.2, z2 + 0.2, C.mint) + onWallX(y2 + 0.04, y2 + 0.32, z1 - 0.2, z2 + 0.2, C.mint);
}
function frameY(x1, x2, z1, z2, c) { return onWallY(x1, x2, z1, z2, '#FFFFFF') + onWallY(x1 + 0.08, x2 - 0.08, z1 + 0.08, z2 - 0.08, c); }
function clockY(x, z) {
  const [a, b] = P(x, 0.02, z);
  return `<g transform="translate(${a} ${b}) skewY(26.57)"><circle r="12.5" fill="#FFFFFF" stroke="${LN}" stroke-width="1.6"/><circle r="9.5" fill="none" stroke="${C.pink}" stroke-width="1.4"/><line x1="0" y1="0" x2="0" y2="-6.5" stroke="${LN}" stroke-width="1.6" stroke-linecap="round"/><line x1="0" y1="0" x2="4.6" y2="1.8" stroke="${LN}" stroke-width="1.6" stroke-linecap="round"/></g>`;
}
function sofa(x, y, w, c = C.mint) {
  return shadow(x, y, w, 1.0) + box(x, y, 0, w, 1.0, 0.42, shade(c, -0.04)) + box(x, y, 0.42, w, 0.34, 0.66, c) + box(x, y, 0.42, 0.34, 1.0, 0.34, c) + box(x + w - 0.34, y, 0.42, 0.34, 1.0, 0.34, c) +
    box(x + 0.38, y + 0.36, 0.42, w / 2 - 0.44, 0.6, 0.14, shade(c, 0.45)) + box(x + w / 2 + 0.06, y + 0.36, 0.42, w / 2 - 0.44, 0.6, 0.14, shade(c, 0.45)) +
    box(x + 0.5, y + 0.12, 0.6, 0.56, 0.2, 0.44, C.pink) + box(x + w - 1.1, y + 0.12, 0.6, 0.5, 0.2, 0.4, '#FFFFFF');
}
function rug(x, y, w, d, c) {
  let fr = '';
  for (let i = 0.2; i < w; i += 0.28) fr += line(P(x + i, y + d), P(x + i, y + d + 0.16), '#E7B8C6', 1.2);
  return floorRect(x, y, w, d, c) + poly([P(x + 0.22, y + 0.22), P(x + w - 0.22, y + 0.22), P(x + w - 0.22, y + d - 0.22), P(x + 0.22, y + d - 0.22)], 'none', 'stroke="#FFFFFF" stroke-width="2" stroke-dasharray="2 5"') + fr;
}
function roundTable(cx, cy) {
  return isoEllipse(cx + 0.25, cy + 0.25, 0, 1.15, 'rgba(120,80,100,.10)', 'stroke="none"') + box(cx - 0.1, cy - 0.1, 0, 0.2, 0.2, 0.84, C.deskSide) +
    isoEllipse(cx, cy, 0.84, 1.25, '#EEE9F1') + isoEllipse(cx, cy, 0.9, 1.25, '#FFFFFF') +
    box(cx - 0.55, cy - 0.3, 0.9, 0.6, 0.45, 0.03, '#FFF4F7') + mug(cx + 0.35, cy + 0.15, 0.9, C.sky) + mug(cx - 0.2, cy + 0.45, 0.9, C.pink);
}
const stool = (x, y, c) => isoEllipse(x + 0.12, y + 0.12, 0, 0.34, 'rgba(120,80,100,.10)', 'stroke="none"') + box(x - 0.08, y - 0.08, 0, 0.16, 0.16, 0.42, C.metal) + isoEllipse(x, y, 0.42, 0.34, shade(c, -0.08)) + isoEllipse(x, y, 0.48, 0.34, c);
function rack(x, y) {     // 자동화 장치 (우사기)
  let s = shadow(x, y, 1.0, 1.6) + box(x, y, 0, 1.0, 1.6, 2.0, '#FFFFFF', { r: '#F4F0F7', l: '#EAE4EE' });
  for (let i = 0; i < 4; i++) {
    s += poly([P(x + 1.0, y + 0.18, 1.72 - i * 0.42), P(x + 1.0, y + 1.42, 1.72 - i * 0.42), P(x + 1.0, y + 1.42, 1.44 - i * 0.42), P(x + 1.0, y + 0.18, 1.44 - i * 0.42)], '#F7F4FA');
    const [a, b] = P(x + 1.0, y + 0.36, 1.58 - i * 0.42);
    s += `<circle cx="${a}" cy="${b}" r="2.4" fill="${[C.mint, C.pinkD, C.sky, C.mint][i]}" stroke="${LN}" stroke-width=".9" class="blink b${i}"/>`;
  }
  return s;
}
function board(cards) {      // 냥핸드 보드 (회의실 왼쪽 벽)
  let s = onWallX(8.9, 12.2, 0.95, 2.45, '#FFFFFF') + onWallX(9.0, 12.1, 1.05, 2.35, '#FBF8FC', 'stroke="none"');
  cards.forEach(([y, z, c]) => s += onWallX(y, y + 0.62, z, z + 0.42, c));
  const [px, py] = P(0, 11.7, 1.95);
  s += `<g transform="translate(${px} ${py}) skewY(26.57)" fill="${C.pink}" stroke="${LN}" stroke-width="1"><ellipse cx="0" cy="3" rx="5.5" ry="4.6"/><circle cx="-5.6" cy="-4" r="2.2"/><circle cx="-1.8" cy="-6.6" r="2.2"/><circle cx="2.2" cy="-6.6" r="2.2"/><circle cx="6" cy="-4" r="2.2"/></g>`;
  return s;
}
function catTower(x, y) {
  return shadow(x, y, 1.0, 1.0) + box(x, y, 0, 1.0, 1.0, 0.22, C.pink) + box(x + 0.38, y + 0.38, 0.22, 0.24, 0.24, 1.18, '#F5EDE6', { t: '#E9DCD0' }) +
    box(x + 0.6, y + 0.12, 0.72, 0.5, 0.5, 0.1, C.lav) + box(x - 0.05, y - 0.05, 1.4, 1.1, 1.1, 0.16, C.pink) + isoEllipse(x + 0.5, y + 0.5, 1.56, 0.38, shade(C.pink, 0.4), 'stroke-width="1"');
}
function mailbox(x, y) {
  const [fx, fy] = P(x + 0.66, y + 0.28, 1.62);
  return box(x + 0.26, y + 0.24, 0, 0.12, 0.12, 1.12, C.metal) + box(x, y, 1.12, 0.62, 0.52, 0.44, C.pink) +
    `<path d="M${fx} ${fy} l0 -15 l11 4 l-11 5" fill="${C.pinkD}" stroke="${LN}" stroke-width="1.1" stroke-linejoin="round"/>`;
}
function easel(x, y) {
  const [a, b] = P(x + 0.45, y, 0), [c, d] = P(x + 0.45, y, 2.05);
  return `<g stroke="${LN}" stroke-width="2" stroke-linecap="round"><line x1="${a - 14}" y1="${b - 4}" x2="${c}" y2="${d}"/><line x1="${a + 14}" y1="${b + 8}" x2="${c}" y2="${d}"/></g>` +
    poly([P(x - 0.1, y + 0.1, 0.9), P(x + 1.0, y + 0.1, 0.9), P(x + 1.0, y + 0.1, 1.92), P(x - 0.1, y + 0.1, 1.92)], '#FFFFFF') +
    poly([P(x + 0.02, y + 0.1, 1.38), P(x + 0.44, y + 0.1, 1.38), P(x + 0.44, y + 0.1, 1.8), P(x + 0.02, y + 0.1, 1.8)], C.pink) +
    poly([P(x + 0.5, y + 0.1, 1.38), P(x + 0.88, y + 0.1, 1.38), P(x + 0.88, y + 0.1, 1.8), P(x + 0.5, y + 0.1, 1.8)], C.sky) +
    poly([P(x + 0.02, y + 0.1, 1.0), P(x + 0.88, y + 0.1, 1.0), P(x + 0.88, y + 0.1, 1.3), P(x + 0.02, y + 0.1, 1.3)], C.butter) + box(x - 0.15, y + 0.1, 0.86, 1.2, 0.14, 0.05, '#E7DDE6');
}
const cooler = (x, y) => shadow(x, y, 0.7, 0.7) + box(x, y, 0, 0.7, 0.7, 1.1, '#FFFFFF', { r: '#F2EEF5' }) + box(x + 0.08, y + 0.08, 1.1, 0.54, 0.54, 0.6, C.sky, { t: '#EAF4FF' }) + box(x + 0.58, y + 0.3, 0.7, 0.14, 0.1, 0.1, C.pinkD);
function lamp(x, y, z = 1.08, c = C.pink) {
  const [a, b] = P(x, y, z + 0.72);
  return box(x - 0.1, y - 0.1, z, 0.2, 0.2, 0.05, '#FFFFFF') + `<line x1="${a}" y1="${b + 22}" x2="${a}" y2="${b + 2}" stroke="${LN}" stroke-width="1.8"/>` +
    `<path d="M${a - 11} ${b + 7} L${a - 6} ${b - 6} L${a + 6} ${b - 6} L${a + 11} ${b + 7} Z" fill="${c}" stroke="${LN}" stroke-width="1.2" stroke-linejoin="round"/>`;
}
function camera(x, y) {
  const [a, b] = P(x, y, 0), [c, d] = P(x, y, 1.45);
  return `<g stroke="${LN}" stroke-width="1.8" stroke-linecap="round"><line x1="${a - 11}" y1="${b - 2}" x2="${c}" y2="${d}"/><line x1="${a + 11}" y1="${b - 2}" x2="${c}" y2="${d}"/><line x1="${a}" y1="${b + 7}" x2="${c}" y2="${d}"/></g>` +
    box(x - 0.24, y - 0.15, 1.45, 0.48, 0.3, 0.32, '#5E5663', { t: '#7A7280' }) + `<circle cx="${c - 5}" cy="${d - 3}" r="5" fill="${C.screen}" stroke="${LN}" stroke-width="1.1"/>`;
}
function paperStack(x, y, z) { return box(x, y, z, 0.46, 0.34, 0.05, '#FFFFFF') + box(x + 0.03, y + 0.02, z + 0.05, 0.46, 0.34, 0.05, '#FFF6F8') + box(x, y, z + 0.1, 0.46, 0.34, 0.05, '#FFFFFF'); }
function globe(x, y, z) { const [a, b] = P(x, y, z + 0.42); return box(x - 0.1, y - 0.1, z, 0.2, 0.2, 0.1, '#FFFFFF') + `<line x1="${a}" y1="${b + 12}" x2="${a}" y2="${b + 4}" stroke="${LN}" stroke-width="1.4"/><circle cx="${a}" cy="${b}" r="10" fill="${C.sky}" stroke="${LN}" stroke-width="1.2"/><path d="M${a - 6} ${b - 4} q4 -3 8 0 q-2 5 -6 6 Z M${a + 2} ${b + 3} q4 0 4 3" fill="${C.mint}" stroke="none"/>`; }
function armchair(x, y, c = C.lav) { return shadow(x, y, 1.1, 1.0) + box(x, y, 0, 1.1, 1.0, 0.42, shade(c, -0.05)) + box(x, y, 0.42, 0.32, 1.0, 0.74, c) + box(x, y, 0.42, 1.1, 0.24, 0.38, c) + box(x, y + 0.76, 0.42, 1.1, 0.24, 0.38, c) + box(x + 0.32, y + 0.24, 0.42, 0.78, 0.52, 0.12, shade(c, 0.5)); }
function sideTable(x, y) { return shadow(x, y, 0.8, 0.8) + box(x + 0.34, y + 0.34, 0, 0.12, 0.12, 0.6, C.metal) + isoEllipse(x + 0.4, y + 0.4, 0.6, 0.45, '#EEE9F1') + isoEllipse(x + 0.4, y + 0.4, 0.65, 0.45, '#FFFFFF'); }

// ── 방 (바닥 좌표) ─────────────────────────────────
const ROOMS = [
  { id: 'dev', name: '개발실', x: 0, y: 0, w: 9, d: 8, floor: '#FDEEF2', line: '#F6DCE4', dot: '#F2A9BF' },
  { id: 'make', name: '제작실', x: 9, y: 0, w: 13, d: 6, floor: '#F1F6FE', line: '#DFEAF8', dot: '#9CC3EE' },
  { id: 'lab', name: '비서·연구실', x: 12, y: 6, w: 10, d: 10, floor: '#EEF8F3', line: '#DAEFE4', dot: '#86C7A6' },
  { id: 'meet', name: '회의실', x: 0, y: 8, w: 6, d: 8, floor: '#F6F2FD', line: '#E6DEF7', dot: '#B5A4E8' },
  { id: 'rest', name: '휴게실', x: 6, y: 8, w: 6, d: 8, floor: '#FFF3EF', line: '#F8E1D8', dot: '#F4B39A' },
];
const GW = 22, GD = 16, WH = 3.0;

function scene() {
  let back = '';
  back += poly([P(0, GD, 0), P(GW, GD, 0), P(GW, GD, -0.4), P(0, GD, -0.4)], '#F6D6DF') + poly([P(GW, 0, 0), P(GW, GD, 0), P(GW, GD, -0.4), P(GW, 0, -0.4)], '#EEC6D2');
  back += floorRect(0, 0, GW, GD, '#FFF7F9');
  back += poly([P(0, 0, 0), P(0, GD, 0), P(0, GD, WH), P(0, 0, WH)], '#FFFFFF') + poly([P(0, 0, 0), P(GW, 0, 0), P(GW, 0, WH), P(0, 0, WH)], '#FBF8FB');
  back += poly([P(0, GD, WH), P(0, 0, WH), P(-0.28, -0.28, WH), P(-0.28, GD, WH)], '#F3EBF0') + poly([P(0, 0, WH), P(GW, 0, WH), P(GW, -0.28, WH), P(-0.28, -0.28, WH)], '#F3EBF0');
  back += poly([P(0, GD, 0), P(0, GD, -0.4), P(-0.28, GD, -0.4), P(-0.28, GD, WH), P(0, GD, WH)], '#F3EBF0') + poly([P(GW, 0, 0), P(GW, 0, WH), P(GW, -0.28, WH), P(GW, -0.28, -0.4), P(GW, 0, -0.4)], '#EADFE6');
  back += poly([P(0, 0, 0), P(0, GD, 0), P(0, GD, 0.2), P(0, 0, 0.2)], '#F9DCE5') + poly([P(0, 0, 0), P(GW, 0, 0), P(GW, 0, 0.2), P(0, 0, 0.2)], '#F6D3DE');
  const floors = ROOMS.map(r => `<g class="room" data-room="${r.id}" tabindex="0" role="button" aria-label="${r.name} 보기">${floorRect(r.x, r.y, r.w, r.d, r.floor, 'stroke="#EFDCE3" stroke-width="1"')}</g>`).join('');
  let grain = '';
  ROOMS.forEach(r => {
    for (let i = r.x + 0.7; i < r.x + r.w - 0.1; i += 0.7) grain += line(P(i, r.y + 0.05), P(i, r.y + r.d - 0.05), r.line, 1, 1);
    for (let j = r.y + 1.4, k = 0; j < r.y + r.d; j += 1.4, k++) for (let i = r.x + (k % 2 ? 0.35 : 0.7); i < r.x + r.w - 0.1; i += 1.4) grain += line(P(i, j), P(i + 0.7, j), r.line, 1, 1);
  });
  return { back, floors: floors + `<g pointer-events="none">${grain}</g>` };
}

// 깊이 순서가 필요한 가구들 [깊이, 마크업]
function furniture() {
  const F = [];
  const add = (d, m) => F.push([d, m]);
  add(-10, windowY(2.0, 4.0, 1.25, 2.45) + windowY(6.0, 7.8, 1.25, 2.45) + windowX(1.6, 3.6, 1.25, 2.45) + windowY(18.8, 20.8, 1.25, 2.45) + windowX(13.2, 15.2, 1.2, 2.4));
  add(-10, frameY(10.2, 11.2, 1.9, 2.6, C.peach) + frameY(11.5, 12.2, 2.0, 2.65, C.mint) + clockY(4.95, 2.25));
  add(-10, onWallY(13.4, 17.2, 1.05, 2.45, '#FFFFFF') + [[13.6, 1.85, C.pink], [14.3, 1.85, C.sky], [15.0, 1.85, C.butter], [15.7, 1.85, C.mint], [16.4, 1.85, C.lav], [13.6, 1.2, C.lav], [14.3, 1.2, C.pink], [15.7, 1.2, C.sky]].map(([a, z, c]) => onWallY(a, a + 0.58, z, z + 0.45, c)).join(''));
  add(-10, board([[9.2, 1.75, C.pink], [9.95, 1.75, C.sky], [10.7, 1.75, C.butter], [9.2, 1.2, C.mint], [9.95, 1.2, C.lav]]));
  // 개발실
  add(1.6, shelf(0.25, 0.25, 1.3, 0.7, 1.5, [C.pink, C.sky, C.lav, C.mint, C.butter, C.pinkD], 3) + plant(0.5, 0.3, 0.6, 1.5));
  add(2.6, desk(1.6, 1.0) + monitor(2.3, 1.12) + keyboard(2.45, 1.58) + mug(3.95, 1.5, 1.08) + plant(1.75, 1.15, 0.55, 1.08, C.pink));
  add(2.7, desk(5.2, 1.0) + monitor(5.8, 1.12) + keyboard(5.95, 1.58) + paperStack(7.3, 1.35, 1.08) + lamp(5.45, 1.35));
  add(4.2, chair(2.65, 2.3, C.lav));
  add(7.8, chair(6.25, 2.3, C.pink));
  add(5.5, rack(0.25, 4.6));
  add(8.8, plant(8.2, 0.45, 1.05));
  // 제작실
  add(10.6, shelf(9.7, 0.25, 3.0, 0.7, 1.6, [C.pink, C.butter, C.sky, C.mint, C.lav, C.pinkD, C.sky, C.peach, C.mint, C.pink, C.lav, C.butter], 3));
  add(13.6, shadow(11.2, 1.3, 2.8, 1.6) + box(11.35, 1.45, 0, 0.14, 0.14, 0.9, C.deskSide) + box(13.7, 2.65, 0, 0.14, 0.14, 0.9, C.deskSide) + box(11.35, 2.65, 0, 0.14, 0.14, 0.9, C.deskSide) + box(13.7, 1.45, 0, 0.14, 0.14, 0.9, C.deskSide) +
    box(11.2, 1.3, 0.9, 2.8, 1.6, 0.1, '#FFFFFF', { l: '#F6F2F7', r: '#ECE6EF' }) + paperStack(11.5, 1.6, 1.0) + box(12.4, 1.55, 1.0, 0.75, 0.55, 0.03, C.lav) + box(13.3, 1.95, 1.0, 0.3, 0.3, 0.2, C.butter) + laptop(12.4, 2.4, 1.0));
  add(16.0, easel(14.6, 3.0));
  add(17.6, desk(16.4, 1.3, 2.6, 1.2) + box(17.0, 1.55, 1.08, 0.9, 0.62, 0.04, '#5E5663', { t: '#7A7280' }) + box(17.07, 1.6, 1.12, 0.76, 0.52, 0.01, C.pink, { t: '#FDE2EA' }) + mug(18.5, 1.7, 1.08, C.butter) + lamp(16.65, 1.5, 1.08, C.sky));
  add(19.8, camera(19.7, 3.0));
  add(21.2, plant(21.1, 0.4, 1.15, 0, C.pink));
  // 비서·연구실
  add(21.5, desk(14.0, 7.2, 2.4, 1.1) + box(14.3, 7.4, 1.08, 0.7, 0.5, 0.16, C.butter) + box(14.35, 7.45, 1.24, 0.6, 0.4, 0.04, '#FFFFFF') + lamp(15.9, 7.5, 1.08, C.mint));
  add(24, mailbox(16.7, 7.3));
  add(28.4, shelf(18.0, 9.6, 3.0, 0.75, 2.3, [C.pink, C.sky, C.butter, C.mint, C.lav, C.pinkD, C.sky, C.butter, C.mint, C.pink, C.lav, C.peach, C.sky, C.mint, C.pink], 3) + plant(20.4, 9.75, 0.6, 2.3, C.pink));
  add(33.6, armchair(20.5, 12.4, C.lav));
  add(32.0, sideTable(17.4, 13.3) + globe(17.8, 13.7, 0.65));
  add(20.4, plant(12.35, 6.35, 0.95));
  add(28.0, plant(12.7, 15.3, 1.1, 0, C.pink));
  // 회의실
  add(12, roundTable(3, 12));
  add(12.5, stool(2.0, 11.0, C.pink) + stool(4.1, 11.1, C.sky));
  add(15.6, stool(2.0, 13.3, C.butter) + stool(4.1, 13.4, C.mint));
  add(14.6, catTower(0.4, 13.7));
  add(16.0, plant(5.2, 15.1, 0.95));
  // 휴게실
  add(9.5, rug(6.7, 9.6, 4.6, 4.0, '#FBE1E9'));
  add(16.8, sofa(7.0, 8.35, 3.8));
  add(22.6, shadow(8.1, 12.4, 1.6, 1.0) + box(8.1, 12.4, 0, 1.6, 1.0, 0.46, '#FFFFFF', { r: '#F1EDF3', l: '#F8F5FA' }) + mug(8.4, 12.7, 0.46) + mug(8.9, 12.6, 0.46, C.sky) + box(9.3, 12.8, 0.46, 0.3, 0.3, 0.36, '#FFF4E0', { t: C.butter }));
  add(25.5, cooler(11.0, 14.6));
  add(21.8, plant(6.4, 15.2, 1.1));
  return F.sort((a, b) => a[0] - b[0]).map(f => f[1]).join('');
}

// 낮은 유리 칸막이 (문이 될 틈을 남김)
function partitions() {
  const glass = 'rgba(220,236,252,.55)', H = 0.72, seg = [];
  const px = (x, y1, y2) => poly([P(x, y1, 0), P(x, y2, 0), P(x, y2, H), P(x, y1, H)], glass, 'stroke="#AFC9E2"') + line(P(x, y1, H), P(x, y2, H), '#FFFFFF', 2);
  const py = (y, x1, x2) => poly([P(x1, y, 0), P(x2, y, 0), P(x2, y, H), P(x1, y, H)], glass, 'stroke="#AFC9E2"') + line(P(x1, y, H), P(x2, y, H), '#FFFFFF', 2);
  seg.push(px(9, 0, 3.8), py(6, 15.5, 22), py(8, 0, 3.2), py(8, 6.4, 9), px(6, 11.5, 16), px(12, 10.6, 16));
  return seg.join('');
}

// ── 친구 기본 스킨 (발 기준 0,0) ──────────────────────
let CID = 0;
const SW = `stroke="${LN}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"`;
// 몸통: 오른쪽 아래를 조금 짙게 (클립으로 윤곽 안에만)
function blob(shape, fill, sx = 4, sy = 5) {
  const id = 'nyc' + (++CID);
  return `<clipPath id="${id}"><${shape}/></clipPath><${shape} fill="${shade(fill, -0.1)}"/>` +
    `<g clip-path="url(#${id})"><g transform="translate(${-sx} ${-sy})"><${shape} fill="${fill}"/></g></g><${shape} fill="none" ${SW}/>`;
}
const hi = (x, y, rx = 4, ry = 2.6, r = -25) => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="#FFFFFF" opacity=".75" transform="rotate(${r} ${x} ${y})"/>`;
function face(cx, cy, mood, gap = 7.5, mouth = true) {
  let e;
  if (mood === 'happy') e = `<path d="M${cx - gap - 3.2} ${cy + 1} q3.2 -4.4 6.4 0 M${cx + gap - 3.2} ${cy + 1} q3.2 -4.4 6.4 0" fill="none" stroke="#2E2A30" stroke-width="2" stroke-linecap="round"/>`;
  else if (mood === 'sleep') e = `<path d="M${cx - gap - 3} ${cy} q3 2.6 6 0 M${cx + gap - 3} ${cy} q3 2.6 6 0" fill="none" stroke="#2E2A30" stroke-width="1.9" stroke-linecap="round"/>`;
  else e = `<g class="eyes"><ellipse cx="${cx - gap}" cy="${cy}" rx="3" ry="3.7" fill="#2E2A30"/><ellipse cx="${cx + gap}" cy="${cy}" rx="3" ry="3.7" fill="#2E2A30"/><circle cx="${cx - gap + 1}" cy="${cy - 1.4}" r="1.2" fill="#fff"/><circle cx="${cx + gap + 1}" cy="${cy - 1.4}" r="1.2" fill="#fff"/><circle cx="${cx - gap - 1}" cy="${cy + 1.5}" r=".6" fill="#fff"/><circle cx="${cx + gap - 1}" cy="${cy + 1.5}" r=".6" fill="#fff"/></g>`;
  let m = '';
  if (mouth) {
    if (mood === 'worry') m = `<ellipse cx="${cx}" cy="${cy + 5.6}" rx="1.8" ry="2.2" fill="#E77A95" stroke="#2E2A30" stroke-width="1.1"/>`;
    else if (mood === 'sad') m = `<path d="M${cx - 2.6} ${cy + 7} q2.6 -2.6 5.2 0" fill="none" stroke="#2E2A30" stroke-width="1.5" stroke-linecap="round"/>`;
    else m = `<path d="M${cx - 3.4} ${cy + 4.6} q1.7 2 3.4 0 q1.7 2 3.4 0" fill="none" stroke="#2E2A30" stroke-width="1.4" stroke-linecap="round"/>`;
  }
  const blush = `<ellipse cx="${cx - gap - 4.2}" cy="${cy + 4.2}" rx="3.4" ry="2" fill="#FF9FB8" opacity=".6"/><ellipse cx="${cx + gap + 4.2}" cy="${cy + 4.2}" rx="3.4" ry="2" fill="#FF9FB8" opacity=".6"/>`;
  return blush + e + m;
}
const arm = (cls, x, y, c, r = 4.4) => `<ellipse class="arm ${cls}" cx="${x}" cy="${y}" rx="${r}" ry="${r + 1.2}" fill="${c}" ${SW}/>`;
const arms = (y, dx, c, r) => arm('al', -dx, y, c, r) + arm('ar', dx, y, c, r);
const feet = (c, dx = 6.5) => `<ellipse cx="${-dx}" cy="-2.4" rx="5.6" ry="3.4" fill="${c}" ${SW}/><ellipse cx="${dx}" cy="-2.4" rx="5.6" ry="3.4" fill="${c}" ${SW}/>`;

const SKINS = {
  bean: { name: '솜털 콩', h: 60, draw: m =>
    feet('#A9DCC0') + blob('path d="M0 -48 C 18 -48 21 -31 20 -21 C 19 -8 10 -4 0 -4 C -10 -4 -19 -8 -20 -21 C -21 -31 -18 -48 0 -48 Z"', '#D8F2E4') + hi(-9, -38) +
    `<path d="M0 -48 q.6 -5 0 -8" fill="none" ${SW}/><ellipse cx="-5.6" cy="-57" rx="6" ry="3.3" fill="${C.leaf}" transform="rotate(-24 -5.6 -57)" ${SW}/><ellipse cx="5.8" cy="-59" rx="6.4" ry="3.5" fill="${C.leaf2}" transform="rotate(20 5.8 -59)" ${SW}/>` +
    arms(-19, 18.5, '#D8F2E4', 4.2) + face(0, -28, m) },
  sodacat: { name: '귀가 다른 소다냥', h: 60, draw: m =>
    `<path d="M13 -11 C 28 -12 29 -30 21 -34" fill="none" stroke="${LN}" stroke-width="6.6" stroke-linecap="round"/><path d="M13 -11 C 28 -12 29 -30 21 -34" fill="none" stroke="#C9E1F8" stroke-width="3.6" stroke-linecap="round"/>` +
    feet('#C3DCF5', 6) + blob('ellipse cx="0" cy="-16" rx="15.5" ry="13.5"', '#DCEBFB') + `<ellipse cx="0" cy="-13" rx="8.5" ry="7.5" fill="#FFFFFF"/>` +
    `<path d="M-16 -39 L-11 -55 L-3 -45 Z" fill="#DCEBFB" ${SW}/><path d="M-12.8 -43 L-11 -49.5 L-7.4 -45.2 Z" fill="#FFC9D6"/>` +
    `<path d="M4 -45 C 9 -51 17 -52 19 -46 C 20 -42 16 -40.5 12 -41.5 Z" fill="#C9E1F8" ${SW}/>` +
    blob('ellipse cx="0" cy="-33" rx="19" ry="14.5"', '#DCEBFB', 3, 4) + hi(-9, -41) +
    `<path d="M12.6 -41 l1.1 2.4 2.6 .3 -2 1.8 .6 2.6 -2.3 -1.3 -2.3 1.3 .6 -2.6 -2 -1.8 2.6 -.3 Z" fill="#FFE7A6" stroke="#D7A75A" stroke-width=".8"/>` +
    `<g stroke="#8EA4BA" stroke-width="1" stroke-linecap="round"><line x1="-19.5" y1="-30" x2="-26" y2="-32"/><line x1="-19.5" y1="-27" x2="-26" y2="-26"/><line x1="19.5" y1="-30" x2="26" y2="-32"/><line x1="19.5" y1="-27" x2="26" y2="-26"/></g>` +
    arms(-15, 14.5, '#DCEBFB', 4.2) + face(0, -32, m, 7) },
  bunny: { name: '단추 토끼', h: 58, draw: m =>
    `<ellipse cx="-18" cy="-33" rx="6" ry="13" fill="#FFD8E3" transform="rotate(28 -18 -33)" ${SW}/><ellipse cx="18" cy="-33" rx="6" ry="13" fill="#FFD8E3" transform="rotate(-28 18 -33)" ${SW}/>` +
    `<ellipse cx="-18" cy="-32" rx="2.8" ry="8" fill="#FFF0F4" transform="rotate(28 -18 -32)"/><ellipse cx="18" cy="-32" rx="2.8" ry="8" fill="#FFF0F4" transform="rotate(-28 18 -32)"/>` +
    feet('#F7BCCD') + blob('ellipse cx="0" cy="-24" rx="19.5" ry="20.5"', '#FFE2EA') + hi(-9, -35) +
    `<path d="M9 -42 l1.4 3 3.2 .4 -2.4 2.2 .7 3.2 -2.9 -1.6 -2.9 1.6 .7 -3.2 -2.4 -2.2 3.2 -.4 Z" fill="#CFE4FA" stroke="${LN}" stroke-width="1"/>` +
    `<circle cx="0" cy="-10.5" r="4.4" fill="#FFFFFF" ${SW}/><g fill="${LN}"><circle cx="-1.4" cy="-11.9" r=".85"/><circle cx="1.4" cy="-11.9" r=".85"/><circle cx="-1.4" cy="-9.1" r=".85"/><circle cx="1.4" cy="-9.1" r=".85"/></g>` +
    arms(-19, 18.5, '#FFE2EA', 4.2) + face(0, -26, m, 7) },
  squirrel: { name: '별꼬리 다람쥐', h: 60, draw: m =>
    `<path d="M20 -58 L24.5 -45 L38 -45 L27 -37 L31 -24 L20 -32 L9 -24 L13 -37 L2 -45 L15.5 -45 Z" fill="#FFE7A6" stroke="${LN}" stroke-width="1.6" stroke-linejoin="round"/><path d="M20 -50 L22 -44 L18 -44 Z" fill="#FFFFFF" opacity=".8"/>` +
    feet('#E4AE80', 6) + blob('ellipse cx="0" cy="-22" rx="16" ry="19"', '#F5D2AE') + `<ellipse cx="0" cy="-17" rx="9.5" ry="11" fill="#FFF3E4"/>` + hi(-8, -33) +
    `<circle cx="-10" cy="-38.5" r="5.2" fill="#F5D2AE" ${SW}/><circle cx="10" cy="-38.5" r="5.2" fill="#F5D2AE" ${SW}/><circle cx="-10" cy="-38.5" r="2.3" fill="#FFC9D6"/><circle cx="10" cy="-38.5" r="2.3" fill="#FFC9D6"/>` +
    arms(-18, 15, '#F5D2AE', 4.2) + face(0, -26, m, 6.5) },
  sheep: { name: '구름 양', h: 56, draw: m => {
    let c = ''; for (let i = 0; i < 10; i++) { const a = i / 10 * Math.PI * 2; c += `<circle cx="${(Math.cos(a) * 16).toFixed(1)}" cy="${(-25 + Math.sin(a) * 16).toFixed(1)}" r="8" fill="#ECE5FD" ${SW}/>`; }
    return feet('#9C8CC8', 6) + c + `<circle cx="0" cy="-25" r="16.5" fill="#ECE5FD"/>` + hi(-11, -37) +
      `<path d="M-13 -36 q-6 -2 -5 4 q1 3 4 1" fill="#FFE7A6" ${SW}/><path d="M13 -36 q6 -2 5 4 q-1 3 -4 1" fill="#FFE7A6" ${SW}/>` +
      blob('ellipse cx="0" cy="-24" rx="12" ry="11"', '#FFFAF5', 2, 3) + face(0, -25, m, 5.5) +
      `<g fill="none" stroke="#7E69B8" stroke-width="1.3"><circle cx="-5.5" cy="-25" r="4.6"/><circle cx="5.5" cy="-25" r="4.6"/><line x1="-1" y1="-25" x2="1" y2="-25"/></g>` + arms(-13.5, 17, '#ECE5FD', 4); } },
  chick: { name: '꿀떡 병아리', h: 56, draw: m =>
    feet('#F2B26E', 6) + blob('ellipse cx="0" cy="-22" rx="18" ry="20"', '#FFF0BE') + hi(-8, -34) +
    `<path d="M-2 -41.5 q-3 -8 2 -9 M1 -41.5 q2 -9 7 -6" fill="none" ${SW}/>` +
    `<path d="M-15 -14 Q0 -6 15 -14 L15 -9 Q0 -1 -15 -9 Z" fill="#F9C9D7" ${SW}/><path d="M8 -9 l4 10 l4 -2 l-3 -9 Z" fill="#F9C9D7" ${SW}/>` +
    arms(-19, 18, '#FFF0BE', 4.2) + face(0, -26, m, 7, false) + `<path d="M-4 -21 L0 -17 L4 -21 L0 -24 Z" fill="#FFB577" stroke="${LN}" stroke-width="1.1" stroke-linejoin="round"/>` },
  fox: { name: '둥근 여우', h: 62, draw: m =>
    `<path d="M-10 -10 C -34 -8 -36 -34 -22 -40 C -18 -28 -14 -20 -8 -18 Z" fill="#FBD0B3" ${SW}/><path d="M-22 -40 C -30 -36 -31 -30 -27 -28 C -24 -32 -22 -36 -22 -40 Z" fill="#FFFFFF" ${SW}/>` +
    feet('#EBA985', 6) + blob('ellipse cx="0" cy="-18" rx="15" ry="16"', '#FBD0B3') + `<ellipse cx="0" cy="-14" rx="8" ry="9" fill="#FFF8F2"/>` +
    `<path d="M-17 -40 L-14 -57 L-4 -46 Z" fill="#FBD0B3" ${SW}/><path d="M17 -40 L14 -57 L4 -46 Z" fill="#FBD0B3" ${SW}/><path d="M-14.6 -51 L-14 -57 L-11 -53.4 Z M14.6 -51 L14 -57 L11 -53.4 Z" fill="#9C6B50"/>` +
    blob('ellipse cx="0" cy="-37" rx="19" ry="14.5"', '#FBD0B3', 3, 4) + `<ellipse cx="0" cy="-31" rx="10" ry="7" fill="#FFF8F2"/>` + hi(-9, -44) +
    `<path d="M-14 -24 Q0 -18 14 -24 L13 -19 Q0 -13 -13 -19 Z" fill="${C.mint}" ${SW}/>` +
    arms(-15, 14, '#FBD0B3', 4.2) + face(0, -38, m, 7.5, false) + `<ellipse cx="0" cy="-31.5" rx="2.3" ry="1.7" fill="#2E2A30"/><path d="M-3 -28.6 q3 2 6 0" fill="none" stroke="#2E2A30" stroke-width="1.3" stroke-linecap="round"/>` },
  meringue: { name: '머랭', h: 60, draw: m =>
    `<path d="M14 -6 C 30 -6 30 -24 22 -26" fill="none" stroke="${LN}" stroke-width="6.6" stroke-linecap="round"/><path d="M14 -6 C 30 -6 30 -24 22 -26" fill="none" stroke="#FFFFFF" stroke-width="3.6" stroke-linecap="round"/>` +
    blob('ellipse cx="0" cy="-15" rx="16" ry="14"', '#FFFFFF') + `<ellipse cx="-7" cy="-3" rx="5.4" ry="3.3" fill="#FFFFFF" ${SW}/><ellipse cx="7" cy="-3" rx="5.4" ry="3.3" fill="#FFFFFF" ${SW}/>` +
    `<path d="M-16 -36 L-12 -51 L-3 -42 Z M16 -36 L12 -51 L3 -42 Z" fill="#FFFFFF" ${SW}/><path d="M-12.8 -40 L-12 -46.5 L-7.4 -42 Z M12.8 -40 L12 -46.5 L7.4 -42 Z" fill="#FFC9D6"/>` +
    blob('ellipse cx="0" cy="-31" rx="18" ry="14"', '#FFFFFF', 3, 4) +
    `<path d="M-6 -44 C -6 -52 2 -54 3 -50 C 4 -47 0 -46 0 -48 C 0 -50 4 -55 6 -58 C 8 -52 8 -46 6 -44 Z" fill="#FFFFFF" ${SW}/>` +
    `<path d="M-12 -20 Q0 -14 12 -20" fill="none" stroke="#F49AB3" stroke-width="3.4" stroke-linecap="round"/><circle cx="0" cy="-15.6" r="3.9" fill="#FFE7A6" ${SW}/>` +
    `<g fill="#D7A75A"><circle cx="0" cy="-14.8" r="1.1"/><circle cx="-1.5" cy="-17" r=".65"/><circle cx="1.5" cy="-17" r=".65"/></g>` +
    face(0, -31, m, 7) + `<g stroke="#C3BAC2" stroke-width="1" stroke-linecap="round"><line x1="-18" y1="-28" x2="-25" y2="-30"/><line x1="18" y1="-28" x2="25" y2="-30"/></g>` },
};

// 상태별 소품 (발 기준 좌표)
function prop(st, top) {
  const y = -top;
  switch (st) {
    case 'typing': return `<g class="pr-typing"><path d="M13 -9 l17 0 l-3 -2.4 l-14 0 Z" fill="#E9E4EC" stroke="${LN}" stroke-width="1.1" stroke-linejoin="round"/><rect x="15" y="-24" width="13" height="12.5" rx="1.6" fill="#5E5663" stroke="${LN}" stroke-width="1.1" transform="skewX(-10)"/><rect x="16.4" y="-22.6" width="10" height="9" rx="1" fill="${C.screen}" transform="skewX(-10)"/><g class="spark"><circle cx="34" cy="-20" r="1.6" fill="${C.pinkD}"/><circle cx="37" cy="-14" r="1.3" fill="${C.leaf}"/></g></g>`;
    case 'testing': return `<g class="pr-test"><rect x="17" y="-30" width="7" height="20" rx="3.5" fill="#F4FAFF" stroke="${LN}" stroke-width="1.1"/><rect x="17.6" y="-20" width="5.8" height="9.4" rx="2.9" fill="${C.mint}"/><circle class="bub1" cx="20.5" cy="-24" r="1.4" fill="${C.leaf}"/><circle class="bub2" cx="22" cy="-28" r="1" fill="${C.leaf}"/></g>`;
    case 'reading': return `<g><path d="M-12 -18 L0 -15 L12 -18 L12 -6 L0 -3 L-12 -6 Z" fill="#FFFFFF" stroke="${LN}" stroke-width="1.2" stroke-linejoin="round"/><line x1="0" y1="-15" x2="0" y2="-3" stroke="${LN}" stroke-width="1"/><path d="M-9 -13 l6 1.2 M-9 -10 l6 1.2 M3 -11.8 l6 -1.2" stroke="#D2C8D6" stroke-width="1"/></g>`;
    case 'reviewing': case 'handoff': return `<g class="pr-clip"><rect x="-30" y="-34" width="14" height="18" rx="2" fill="#FFFFFF" stroke="${LN}" stroke-width="1.2"/><rect x="-26" y="-36" width="6" height="4" rx="1" fill="${C.pinkD}" stroke="${LN}" stroke-width="1"/><path d="M-27 -28 h8 M-27 -24 h8 M-27 -20 h5" stroke="#D2C8D6" stroke-width="1.2"/><path d="M-23 -21 l2 2 l4 -5" fill="none" stroke="#3A9A6E" stroke-width="1.6" stroke-linecap="round"/></g>`;
    case 'tool': return `<g class="pr-gear" transform="translate(21 ${y})"><g class="spin"><circle r="6.5" fill="${C.butter}" stroke="${LN}" stroke-width="1.1" stroke-dasharray="3.2 1.9"/><circle r="5" fill="${C.butter}"/><circle r="2.2" fill="#FFFFFF" stroke="${LN}" stroke-width="1"/></g></g>`;
    case 'waiting': return `<g class="pr-letter"><rect x="15" y="-24" width="16" height="11" rx="1.6" fill="#FFFFFF" stroke="${LN}" stroke-width="1.1"/><path d="M15 -24 l8 6 l8 -6" fill="none" stroke="${LN}" stroke-width="1.1"/><path d="M23 -17.4 c-1.6 -1.4 -2.8 -.2 -1.8 1 l1.8 1.6 1.8 -1.6 c1 -1.2 -.2 -2.4 -1.8 -1 Z" fill="${C.pinkD}"/></g>`;
    case 'rest': return `<g class="pr-zzz" font-family="Pretendard, 'Noto Sans KR', sans-serif" font-weight="700" fill="#7AA6D6"><text class="z1" x="16" y="${y + 4}" font-size="10">z</text><text class="z2" x="23" y="${y - 4}" font-size="13">Z</text></g>`;
    case 'failed': return `<g><path d="M18 ${y + 6} q4 -6 0 -10 q5 3 3 9" fill="${C.sky}" stroke="${LN}" stroke-width="1"/></g>`;
    case 'offline': return `<g transform="translate(17 ${y + 4})"><rect x="-6" y="-6" width="12" height="9" rx="2" fill="#EEEAF0" stroke="#8D8590" stroke-width="1.1"/><path d="M-3 -6 v-4 M3 -6 v-4 M0 3 v5" stroke="#8D8590" stroke-width="1.5" stroke-linecap="round"/><path d="M-8 -12 L8 6" stroke="#8D8590" stroke-width="1.5"/></g>`;
    case 'happy': return `<g class="pr-spark" fill="#FFC9D6" stroke="${LN}" stroke-width=".8"><path d="M-24 ${y + 8} l2 -5 2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 Z"/><path d="M22 ${y + 2} l1.4 -3.6 1.4 3.6 3.6 1.4 -3.6 1.4 -1.4 3.6 -1.4 -3.6 -3.6 -1.4 Z" fill="#FFE7A6"/></g>`;
    case 'notify': return `<g class="pr-wave"><path d="M20 ${y + 12} q6 -6 4 -12 M26 ${y + 14} q8 -8 5 -16" fill="none" stroke="${C.pinkD}" stroke-width="1.7" stroke-linecap="round"/></g>`;
    default: return '';
  }
}

window.Art = { P, ZS, scene, furniture, partitions, SKINS, prop, ROOMS, GW, GD, WH, shade };
}
