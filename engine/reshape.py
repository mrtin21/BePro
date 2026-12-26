"""Nắn mặt / nắn dáng bằng trường dịch chuyển (liquify) dựng từ điểm mốc.

- Mặt: viền má/hàm lấy từ bản đồ vùng da (face parsing), mắt/mũi từ 5 điểm mốc YuNet.
- Dáng: vai/hông/gối/cổ chân từ RTMPose, viền eo lấy từ mask người.
Trường dịch chuyển dựng ở độ phân giải phân tích rồi phóng lên độ phân giải gốc, nên xem trước và xuất giống nhau.
Quy ước: D(p) là độ lệch lấy mẫu: out(p) = in(p + D(p)).
"""
import cv2
import numpy as np

from .ai import NOSE, SKIN, label_in

LS, RS, LH, RH, LK, RK, LA, RA = 5, 6, 11, 12, 13, 14, 15, 16


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Field:
    """Cộng dồn các 'đẩy' Gaussian có chuẩn hóa (không bị cộng chồng khi các điểm gần nhau)."""

    def __init__(self, h, w):
        self.h, self.w = h, w
        self.D = np.zeros((h, w, 2), np.float32)   # phần cộng thẳng (phóng mắt, co mũi...)
        self.N = np.zeros((h, w, 2), np.float32)   # tử số các đẩy viền
        self.W = np.zeros((h, w), np.float32)      # tổng trọng số

    def _win(self, c, rad):
        x0, x1 = int(max(0, c[0] - rad)), int(min(self.w, c[0] + rad + 1))
        y0, y1 = int(max(0, c[1] - rad)), int(min(self.h, c[1] + rad + 1))
        if x1 <= x0 or y1 <= y0:
            return None
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        return y0, y1, x0, x1, xx, yy

    def push(self, c, t, r):
        """Dời nội dung quanh điểm c đi một vector t (bán kính ảnh hưởng r)."""
        win = self._win(c, 3 * r)
        if win is None:
            return
        y0, y1, x0, x1, xx, yy = win
        g = np.exp(-((xx - c[0]) ** 2 + (yy - c[1]) ** 2) / (2 * r * r))
        self.N[y0:y1, x0:x1, 0] -= t[0] * g
        self.N[y0:y1, x0:x1, 1] -= t[1] * g
        self.W[y0:y1, x0:x1] += g

    def bulge(self, c, R, a):
        """Phóng to (a>0) vùng tròn bán kính R quanh c."""
        win = self._win(c, R)
        if win is None:
            return
        y0, y1, x0, x1, xx, yy = win
        dx, dy = xx - c[0], yy - c[1]
        k = np.clip(1 - (dx * dx + dy * dy) / (R * R), 0, 1) ** 2
        self.D[y0:y1, x0:x1, 0] -= dx * a * k
        self.D[y0:y1, x0:x1, 1] -= dy * a * k

    def pinch_axis(self, c, ex, ey, rx, ry, a):
        """Co vùng elip quanh c theo trục ex (mũi gọn)."""
        win = self._win(c, max(rx, ry))
        if win is None:
            return
        y0, y1, x0, x1, xx, yy = win
        dx, dy = xx - c[0], yy - c[1]
        u = dx * ex[0] + dy * ex[1]
        v = dx * ey[0] + dy * ey[1]
        k = np.clip(1 - (u / rx) ** 2 - (v / ry) ** 2, 0, 1) ** 2
        self.D[y0:y1, x0:x1, 0] += u * a * k * ex[0]
        self.D[y0:y1, x0:x1, 1] += u * a * k * ex[1]

    def squeeze_x(self, cx, half, y0, y1, ramp, a):
        """Thon người: co ngang về trục dọc cx trong dải y0..y1 (có dốc vào/ra), ảnh hưởng tắt dần ngoài 1.6*half."""
        ya, yb = int(max(0, y0 - ramp)), int(min(self.h, y1 + ramp))
        xa, xb = int(max(0, cx - 1.7 * half)), int(min(self.w, cx + 1.7 * half))
        if yb <= ya or xb <= xa:
            return
        yy, xx = np.mgrid[ya:yb, xa:xb].astype(np.float32)
        u = xx - cx
        ku = 1 - smoothstep(half, 1.6 * half, np.abs(u))
        kv = smoothstep(y0 - ramp, y0 + ramp, yy) * (1 - smoothstep(y1 - ramp * 0.5, y1 + ramp, yy))
        self.D[ya:yb, xa:xb, 0] += u * a * ku * kv

    def result(self):
        return self.D + self.N / np.maximum(self.W, 1.0)[..., None]


def _walk(mask, q, d, maxlen):
    """Đi từ q theo hướng d tới khi ra khỏi mask; trả về khoảng cách tới mép (None nếu q ngoài mask)."""
    h, w = mask.shape
    s = np.arange(0, int(maxlen), 1.0, dtype=np.float32)
    xs = np.clip((q[0] + d[0] * s).astype(int), 0, w - 1)
    ys = np.clip((q[1] + d[1] * s).astype(int), 0, h - 1)
    v = mask[ys, xs]
    if not v[0]:
        return None
    out = np.nonzero(~v)[0]
    return float(out[0]) if len(out) else None


# ---------------- mặt ----------------
def _face(F, an, f, p):
    lm = f['lm']
    le, re_, nose, ml, mr = lm
    em = (le + re_) / 2
    mm = (ml + mr) / 2
    de = float(np.linalg.norm(re_ - le))
    hem = float(np.linalg.norm(mm - em))
    if de < 8 or hem < 6:
        return
    ey = (mm - em) / hem                      # trục dọc mặt (xuống)
    ex = np.array([-ey[1], ey[0]], np.float32)   # trục ngang
    if np.dot(ex, re_ - le) < 0:
        ex = -ex

    if p['eye_size']:
        a = 0.22 * p['eye_size'] / 100
        for c in (le, re_):
            F.bulge(c, 0.42 * de, a)
    if p['nose']:
        c = nose - ey * 0.05 * hem
        F.pinch_axis(c, ex, ey, 0.45 * de, 0.38 * de, 0.28 * p['nose'] / 100)

    slim, jaw, chin = p['face_slim'] / 100, p['jaw'] / 100, p['chin'] / 100
    if not (slim or jaw or chin):
        return
    lab = an.labels
    m = label_in(lab, (SKIN, NOSE)).astype(np.uint8)
    n, cc = cv2.connectedComponents(m)
    nid = cc[int(np.clip(nose[1], 0, lab.shape[0] - 1)), int(np.clip(nose[0], 0, lab.shape[1] - 1))]
    if nid == 0:
        return
    mask = cc == nid
    # cằm: đi dọc trục từ miệng xuống
    dch = _walk(mask, mm + ey * 0.15 * hem, ey, 2.5 * hem)
    vchin = (0.15 * hem + dch) / hem + 1.0 if dch is not None else 1.75
    r = 0.30 * de
    for v in np.arange(0.2, vchin, 0.1):
        q = em + ey * v * hem
        for sgn in (-1, 1):
            d = ex * sgn
            e = _walk(mask, q, d, 1.8 * de)
            if e is None or e < 0.3 * de:
                continue
            pt = q + d * e
            t = np.zeros(2, np.float32)
            ws = smoothstep(0.2, 0.9, v)
            t += -d * slim * 0.17 * de * ws
            wj = smoothstep(0.55, 0.85, v / vchin)
            t += (-d * 0.9 - ey * 0.35) * jaw * 0.15 * de * wj
            if np.any(t):
                F.push(pt, t, r)
    if chin:
        pt = em + ey * vchin * hem
        F.push(pt, ey * chin * 0.10 * hem, 0.40 * de)
        F.push(em + ey * 0.4 * hem, np.zeros(2, np.float32), 0.35 * de)   # neo mũi/mắt đứng yên


# ---------------- dáng ----------------
def _ok(k, *ids, thr=0.3):
    return all(k[i, 2] > thr for i in ids)


def _body(F, an, k, p, legs_info):
    if not _ok(k, LS, RS, LH, RH):
        return
    S = (k[LS, :2] + k[RS, :2]) / 2
    Hh = (k[LH, :2] + k[RH, :2]) / 2
    L = float(np.linalg.norm(Hh - S))
    sw = float(np.linalg.norm(k[LS, :2] - k[RS, :2]))
    if L < 20 or sw < 10:
        return
    a = (Hh - S) / L
    ex = np.array([-a[1], a[0]], np.float32)
    mask = an.person() > 0.5

    if p['waist']:
        amt = p['waist'] / 100
        for t in np.arange(0.35, 1.05, 0.07):
            q = S + a * t * L
            w = np.exp(-((t - 0.68) / 0.2) ** 2)
            for sgn in (-1, 1):
                d = ex * sgn
                e = _walk(mask, q, d, 1.0 * sw)
                if e is None or e < 0.15 * sw:
                    continue
                F.push(q + d * e, -d * amt * 0.08 * sw * w, 0.14 * L)

    if p.get('belly'):
        # bóp bụng: chỉ đẩy phần bụng PHÌNH ra khỏi đường nối ngực → hông (dáng nghiêng: bụng trước; dáng thẳng: hai bên)
        amt = p['belly'] / 100
        for sgn in (-1, 1):
            d = ex * sgn
            ts = np.arange(0.25, 1.06, 0.05)
            es = []
            for t in ts:
                e = _walk(mask, S + a * t * L, d, 1.2 * sw)
                es.append(np.nan if e is None else e)
            es = np.array(es, np.float32)
            ok = ~np.isnan(es)
            if ok.sum() < 8:
                continue
            i0 = int(np.argmax(ok))                        # điểm ngực
            i1 = len(es) - 1 - int(np.argmax(ok[::-1]))     # điểm hông
            for i, t in enumerate(ts):
                if not ok[i] or t < 0.4 or t > 1.0:
                    continue
                base = es[i0] + (es[i1] - es[i0]) * (t - ts[i0]) / max(1e-3, ts[i1] - ts[i0])
                bul = float(es[i]) - base
                if bul > 0.14 * sw:            # phình quá lớn: là tay, đồ vật cầm trước bụng, không phải bụng
                    continue
                bul = max(0.0, bul)
                # chỉ bóp khi các điểm kề cũng là thân người (viền liền mạch, không nhảy sang vật khác)
                nb = [es[j] for j in (i - 1, i + 1) if 0 <= j < len(es) and ok[j]]
                if any(abs(float(es[i]) - float(v)) > 0.08 * sw for v in nb):
                    continue
                wv = np.exp(-((t - 0.72) / 0.22) ** 2)
                mv = amt * (0.85 * bul + 0.025 * sw * wv)
                if mv > 0.3:
                    F.push(S + a * t * L + d * es[i], -d * mv, 0.12 * L)

    if p['body_slim']:
        amt = p['body_slim'] / 100
        bottom = max(k[LA, 1], k[RA, 1]) if _ok(k, LA, RA) else (
            max(k[LK, 1], k[RK, 1]) if _ok(k, LK, RK) else Hh[1] + 0.5 * L)
        half = max(sw * 0.75, float(abs(k[LH, 0] - k[RH, 0])) * 1.0)
        F.squeeze_x(float((S[0] + Hh[0]) / 2), half, float(S[1]), float(bottom), 0.25 * L, 0.07 * amt)

    if _ok(k, LH, RH, LA, RA, LK, RK) and abs(a[0]) < 0.4:
        head = float(k[0, 1] - 0.9 * abs(S[1] - k[0, 1])) if k[0, 2] > 0.3 else float(S[1] - 0.9 * L * 0.45)
        legs_info.append((float(Hh[1]), float(max(k[LA, 1], k[RA, 1])), L, float(S[1]), head))


# ---------------- áp dụng ----------------
FACE_KEYS = ('face_slim', 'jaw', 'chin', 'eye_size', 'nose')
BODY_KEYS = ('waist', 'belly', 'body_slim', 'legs', 'height')


def needs_pose(p):
    return any(p.get(k) for k in BODY_KEYS)


def build(an, p):
    """Trả về (trường D ở độ phân giải phân tích hoặc None, thông tin kéo chân hoặc None)."""
    h, w = an.size
    F = Field(h, w)
    used = False
    if an.faces and any(p.get(k) for k in FACE_KEYS):
        for f in an.faces:
            _face(F, an, f, p)
        used = True
    legs = []
    if needs_pose(p):
        for k in an.poses():
            _body(F, an, k, p, legs)
        used = True
    D = F.result() if used else None
    if D is not None and np.abs(D).max() < 0.05:
        D = None
    leg = None
    if (p.get('legs') or p.get('height')) and legs:
        hip, ankle, L, sh, head = max(legs, key=lambda x: x[1] - x[0])
        if ankle < h * 0.985:
            foot = min(1.0, (ankle + 0.05 * (ankle - hip)) / h)
            leg = dict(hip=hip / h, foot=foot, sh=sh / h, head=max(0.0, head / h),
                       legs=p.get('legs', 0) / 100, height=p.get('height', 0) / 100)
    return D, leg


def _remap_roi(img, D, sc):
    """Áp trường D (độ phân giải phân tích) lên img ở độ phân giải gốc, chỉ trong vùng có dịch chuyển."""
    mag = np.abs(D).max(2)
    ys, xs = np.nonzero(mag > 0.03)
    if len(ys) == 0:
        return img
    H, W = img.shape[:2]
    pad = 2
    y0, y1 = max(0, ys.min() - pad), min(D.shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(D.shape[1], xs.max() + pad + 1)
    Y0, Y1 = int(y0 * sc), min(H, int(np.ceil(y1 * sc)))
    X0, X1 = int(x0 * sc), min(W, int(np.ceil(x1 * sc)))
    sub = D[y0:y1, x0:x1]
    out = img.copy()
    step = 1024
    for r0 in range(Y0, Y1, step):
        r1 = min(Y1, r0 + step)
        # nội suy D tại các hàng r0..r1 (toạ độ gốc -> toạ độ phân tích)
        gy = (np.arange(r0, r1, dtype=np.float32) + 0.5) / sc - 0.5 - y0
        gx = (np.arange(X0, X1, dtype=np.float32) + 0.5) / sc - 0.5 - x0
        mx, my = [m.astype(np.float32) for m in np.meshgrid(gx, gy)]
        dx = cv2.remap(np.ascontiguousarray(sub[..., 0]), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * sc
        dy = cv2.remap(np.ascontiguousarray(sub[..., 1]), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * sc
        xx, yy = np.meshgrid(np.arange(X0, X1, dtype=np.float32), np.arange(r0, r1, dtype=np.float32))
        out[r0:r1, X0:X1] = cv2.remap(img, (xx + dx).astype(np.float32), (yy + dy).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    return out


def _stretch_y(img, segs):
    """Kéo giãn theo chiều dọc: segs = [(y0, y1, hệ số)] (toạ độ 0..1, tăng dần, không chồng nhau).
    Phần ngoài các đoạn (trời trên đầu, sàn dưới chân) co lại đều để giữ nguyên chiều cao ảnh."""
    H = img.shape[0]
    y = np.arange(H, dtype=np.float32) + 0.5
    sig = np.ones(H, np.float32)
    inside = np.zeros(H, bool)
    extra = 0.0
    for y0, y1, s, *_ in segs:
        m = (y >= y0 * H) & (y < y1 * H)
        sig[m] = s
        inside |= m
        extra += (s - 1) * m.sum()
    # vùng được co: trên đỉnh đầu và dưới bàn chân (không co đầu, không co người)
    top = segs[0][3] if len(segs[0]) > 3 else segs[0][0]
    free = (~inside) & ((y < top * H) | (y >= segs[-1][1] * H))
    nf = float(free.sum())
    if nf < 4 or extra <= 0:
        return img
    c = (nf - extra) / nf
    if c < 0.4:                                  # quá ít khoảng trống: giảm mức kéo cho cân đối
        k = (nf * 0.6) / extra
        for i, (y0, y1, s, *_) in enumerate(segs):
            m = (y >= y0 * H) & (y < y1 * H)
            sig[m] = 1 + (s - 1) * k
        c = 0.4
    sig[free] = c
    span = max(2.0, 0.02 * H)
    sig = cv2.GaussianBlur(sig[:, None], (1, 0), sigmaX=0.1, sigmaY=span)[:, 0]
    o = np.concatenate([[0], np.cumsum(sig)])
    o *= H / o[-1]
    src = np.interp(np.arange(H, dtype=np.float32) + 0.5, o, np.arange(H + 1, dtype=np.float32)).astype(np.float32)
    out = np.empty_like(img)
    W = img.shape[1]
    xs = np.arange(W, dtype=np.float32)
    step = 768
    for r0 in range(0, H, step):
        r1 = min(H, r0 + step)
        mx = np.broadcast_to(xs, (r1 - r0, W)).astype(np.float32)
        my = np.broadcast_to(src[r0:r1, None] - 0.5, (r1 - r0, W)).astype(np.float32)
        out[r0:r1] = cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    return out


def _stretch_body(img, g):
    """Chân dài: kéo đoạn hông → bàn chân. Tăng chiều cao: kéo cả vai → bàn chân (giữ nguyên đầu)."""
    hs = 1 + 0.07 * g['height']
    ls = 1 + 0.15 * g['legs']
    segs = []
    if g['height'] > 0 and g['hip'] > g['sh'] + 0.01:
        segs.append((g['sh'], g['hip'], hs, g['head']))
    segs.append((g['hip'], g['foot'], hs * ls, g['head'] if not segs else g['head']))
    return _stretch_y(img, segs)


def apply(img, an, p):
    if an is None:
        return img
    if not any(p.get(k) for k in FACE_KEYS + BODY_KEYS):
        return img
    D, leg = build(an, p)
    if D is not None:
        img = _remap_roi(img, D, img.shape[1] / an.size[1])
    if leg is not None:
        img = _stretch_body(img, leg)
    return img
