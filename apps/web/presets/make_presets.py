import sys, json, numpy as np
from PIL import Image
from collections import deque
SRC = {
 'dora':  '/mnt/user-data/uploads/2194104b-______________________________________.png',
 'hachi': '/mnt/user-data/uploads/2e4987eb-___________________16__________-2.png',
 'usagi': '/mnt/user-data/uploads/93aaa0c9-____________________16___________grid-3.png',
 'momo':  '/mnt/user-data/uploads/de6a7d19-_____________________________16___.png',
 'chii':  '/mnt/user-data/uploads/e4b2e374-____________16________________________-1.png',
}
FS = 256  # 출력 칸 크기
R = 3     # 윤곽선 틈 메우기 (픽셀)
def process(fid, path, out):
    a = np.array(Image.open(path).convert('RGBA')).astype(np.int16)
    H, W = a.shape[:2]; r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mx = np.maximum(np.maximum(r, g), b); mn = np.minimum(np.minimum(r, g), b)
    # 배경 같은 픽셀: 반투명하거나, 밝은 무채색(칸 바탕·테두리·흰 안개)
    light = (mn >= 178) & (mx - mn <= 20)
    haze = ((al >= 128) & (al < 244)).mean() > 0.25   # 흰 안개 같은 반투명 바탕 시트 (몸통도 흰색이라 색으로는 못 가름)
    if haze:
        zone = np.zeros((H, W), bool)
        for i in range(5):
            x0 = round(i * W / 4); zone[:, max(0, x0 - 18):x0 + 18] = True
            y0 = round(i * H / 4); zone[max(0, y0 - 18):y0 + 18, :] = True
        bgl = (al < 244) | (light & zone)
    else:
        bgl = (al < 200) | light
    lum = (r * 3 + g * 6 + b) // 10
    dark = (lum < 150) & (al > 120)
    def dil(m, n):
        m = m.copy()
        for _ in range(n):
            t = m.copy(); t[1:] |= m[:-1]; t[:-1] |= m[1:]; t[:, 1:] |= m[:, :-1]; t[:, :-1] |= m[:, 1:]; m = t
        return m
    bgl0 = bgl.copy()
    bgl = (bgl & ~dil(dark, R)).astype(np.uint8)
    print(' haze' if haze else ' plain', end='')
    seen = np.zeros((H, W), np.uint8)
    xs = [round(i * W / 4) for i in range(5)]; ys = [round(i * H / 4) for i in range(5)]
    q = deque()
    def seed(y, x):
        if 0 <= y < H and 0 <= x < W and bgl[y, x] and not seen[y, x]: seen[y, x] = 1; q.append(y * W + x)
    for y in range(H):
        for x0 in xs:
            for x in (x0 - 2, x0 - 1, x0, x0 + 1): seed(y, min(W - 1, max(0, x)))
    for x in range(W):
        for y0 in ys:
            for y in (y0 - 2, y0 - 1, y0, y0 + 1): seed(min(H - 1, max(0, y)), x)
    bf = bgl.ravel(); sf = seen.ravel()
    while q:
        p = q.popleft(); y, x = divmod(p, W)
        if x > 0 and bf[p - 1] and not sf[p - 1]: sf[p - 1] = 1; q.append(p - 1)
        if x < W - 1 and bf[p + 1] and not sf[p + 1]: sf[p + 1] = 1; q.append(p + 1)
        if y > 0 and bf[p - W] and not sf[p - W]: sf[p - W] = 1; q.append(p - W)
        if y < H - 1 and bf[p + W] and not sf[p + W]: sf[p + W] = 1; q.append(p + W)
    rem = seen == 1
    for _ in range(R + 1): rem = rem | (dil(rem, 1) & bgl0 & ~dark)   # 선 바깥쪽 남은 띠만 조금 더 지워요
    o = a.copy(); o[..., 3] = np.where(rem, 0, al)
    nb = np.zeros_like(rem); nb[1:] |= rem[:-1]; nb[:-1] |= rem[1:]; nb[:, 1:] |= rem[:, :-1]; nb[:, :-1] |= rem[:, 1:]
    edge = nb & ~rem & (mn >= 150) & (mx - mn <= 30)
    o[..., 3] = np.where(edge, o[..., 3] // 2, o[..., 3])
    o[..., 3] = np.where(o[..., 3] < 24, 0, o[..., 3])
    o = o.clip(0, 255).astype(np.uint8)
    # 칸마다 잘라 크기를 맞춰요
    cells = []
    for k in range(16):
        cy, cx = divmod(k, 4); x0, x1, y0, y1 = xs[cx] + 3, xs[cx + 1] - 3, ys[cy] + 3, ys[cy + 1] - 3
        c = o[y0:y1, x0:x1].copy(); m = c[..., 3] > 40
        # 칸 테두리에 붙은 작은 조각(둥근 모서리 선 등)은 지워요
        ch_, cw_ = m.shape; lab = np.zeros(m.shape, np.int32); n = 0
        for sy, sx in zip(*np.where(m)):
            if lab[sy, sx]: continue
            n += 1; st = [(sy, sx)]; lab[sy, sx] = n; pts = []
            while st:
                yy_, xx_ = st.pop(); pts.append((yy_, xx_))
                for ny, nx in ((yy_ - 1, xx_), (yy_ + 1, xx_), (yy_, xx_ - 1), (yy_, xx_ + 1)):
                    if 0 <= ny < ch_ and 0 <= nx < cw_ and m[ny, nx] and not lab[ny, nx]: lab[ny, nx] = n; st.append((ny, nx))
            py_, px_ = zip(*pts); E = 26; E2 = 56
            nearE = (max(py_) < E2 or max(px_) < E2 or min(py_) > ch_ - E2 or min(px_) > cw_ - E2) and len(pts) < 4000 and np.mean([int(c[q_[0], q_[1], :3].min()) for q_ in pts]) > 175
            if nearE or min(py_) < E and max(py_) < E or min(px_) < E and max(px_) < E or min(py_) > ch_ - E or min(px_) > cw_ - E:
                for q_ in pts: c[q_[0], q_[1], 3] = 0
            elif len(pts) < 12:
                for q_ in pts: c[q_[0], q_[1], 3] = 0
        m = c[..., 3] > 40
        if not m.any(): cells.append(None); continue
        yy, xx = np.where(m); bx0, bx1, by0, by1 = xx.min(), xx.max() + 1, yy.min(), yy.max() + 1
        crop = c[by0:by1, bx0:bx1]
        # 몸통 기준 가로 중심: 아래 60% 부분 알파 무게 중심
        sub = crop[int((by1 - by0) * 0.4):, :, 3].astype(float); cxw = (sub.sum(0) * np.arange(sub.shape[1])).sum() / max(1, sub.sum())
        cells.append((crop, cxw))
    hmax = max(c[0].shape[0] for c in cells if c); wmax = max(c[0].shape[1] for c in cells if c)
    sc = min((FS - 14) / hmax, (FS - 8) / wmax)
    atlas = Image.new('RGBA', (FS * 4, FS * 4), (0, 0, 0, 0))
    for k, c in enumerate(cells):
        if not c: continue
        crop, cxw = c; im = Image.fromarray(crop); nw, nh = max(1, round(im.width * sc)), max(1, round(im.height * sc))
        im = im.resize((nw, nh), Image.LANCZOS)
        px = round(FS / 2 - cxw * sc); px = max(2, min(FS - nw - 2, px)); py = FS - 8 - nh
        cy, cx = divmod(k, 4); atlas.alpha_composite(im, (cx * FS + px, cy * FS + max(2, py)))
    atlas.save(out, optimize=True)
    return sc
if __name__ == '__main__':
    for fid in (sys.argv[1:] or SRC):
        print(fid, process(fid, SRC[fid], f'/tmp/ctest/skin/{fid}.png'))
