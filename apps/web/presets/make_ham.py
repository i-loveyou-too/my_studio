# 햄토리 시트: 행마다 칸 수가 달라 그림 덩어리 기준으로 잘라요. 왼쪽 라벨 칩(주황 없음)은 뺍니다.
import sys, numpy as np
from PIL import Image
from collections import deque
SRC = sys.argv[1] if len(sys.argv) > 1 else '/mnt/user-data/uploads/5d6d03ed-PNG_______.png'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'ham.png'
a = np.array(Image.open(SRC).convert('RGBA')).astype(int)
al, r, g, b = a[..., 3], a[..., 0], a[..., 1], a[..., 2]
orange = (al > 200) & (r > 200) & (g > 90) & (g < 180) & (b < 90)
ys = (al > 200).sum(1)
bands, s = [], None
for y, v in enumerate(ys):
    if v > 3 and s is None: s = y
    if v <= 3 and s is not None:
        if y - s > 60: bands.append((s, y))
        s = None
if s is not None: bands.append((s, len(ys)))
frames = []
for y0, y1 in bands:
    m = al[y0:y1] > 200; xs = m.sum(0); runs, s = [], None
    for x, v in enumerate(xs):
        if v > 3 and s is None: s = x
        if v <= 3 and s is not None: runs.append((s, x)); s = None
    if s is not None: runs.append((s, len(xs)))
    row = [(s, e) for s, e in runs if e - s > 30 and orange[y0:y1, s:e].sum() > 500]  # 라벨 칩 제외
    frames.append([(y0, y1, s, e) for s, e in row])
print([len(r_) for r_ in frames])
def clean(c):
    A = c[..., 3].copy()
    A[A < 150] = 0
    A[(A >= 150) & (A < 245)] = ((A[(A >= 150) & (A < 245)] - 150) * 255 // 95)
    # 작은 부스러기(10px 미만) 지우기
    H, W = A.shape; seen = np.zeros((H, W), bool)
    for y in range(H):
        for x in range(W):
            if A[y, x] > 0 and not seen[y, x]:
                q = deque([(y, x)]); seen[y, x] = True; pts = []
                while q:
                    py, px = q.popleft(); pts.append((py, px))
                    for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
                        ny, nx = py+dy, px+dx
                        if 0 <= ny < H and 0 <= nx < W and A[ny, nx] > 0 and not seen[ny, nx]:
                            seen[ny, nx] = True; q.append((ny, nx))
                if len(pts) < 10:
                    for py, px in pts: A[py, px] = 0
    c = c.copy(); c[..., 3] = A; return c
crops = []
for row in frames:
    rc = []
    for y0, y1, x0, x1 in row:
        c = clean(a[y0:y1, max(0, x0-6):x1+6].astype(np.uint8))
        yy, xx = np.where(c[..., 3] > 40)
        rc.append(c[yy.min():yy.max()+1, xx.min():xx.max()+1])
    crops.append(rc)
CELL = 256; maxd = max(max(c.shape[0], c.shape[1]) for rc in crops for c in rc)
k = min(1.0, 236 / maxd)
atlas = Image.new('RGBA', (CELL * 8, CELL * 4), (0, 0, 0, 0))
for ri, rc in enumerate(crops):
    for ci, c in enumerate(rc):
        im = Image.fromarray(c); im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        A = np.array(im)[..., 3].astype(float); hh = A.shape[0]
        low = A[int(hh * 0.4):]; cx = (low.sum(0) * np.arange(A.shape[1])).sum() / max(1, low.sum())
        x = ci * CELL + round(CELL / 2 - cx); y = ri * CELL + (CELL - 8) - im.height
        atlas.alpha_composite(im, (max(ci * CELL, min(x, ci * CELL + CELL - im.width)), max(ri * CELL, y)))
atlas.save(OUT); print('k', round(k, 3), atlas.size)
