"""Chỉnh sáng và màu kiểu "phòng tối" (tham khảo cách bố trí của Lightroom / Camera Raw / Capture One).
Code viết mới, không dùng mã nguồn của các phần mềm đó.

Thứ tự xử lý:
cân trắng + phơi sáng (tuyến tính) → vùng sáng/tối/trắng/đen (cục bộ) → tương phản → đường cong
→ khử ám mờ → kết cấu / độ trong → HSL 8 màu → độ rực / bão hòa → chỉnh màu 3 vùng
→ ống kính → khử nhiễu → làm nét → đen trắng. Viền tối (vignette) làm sau khi cắt ảnh.
Mọi thanh = 0 thì không đổi gì.
"""
import cv2
import numpy as np

EV_RANGE = 3.0                    # thanh Phơi sáng ±100 = ±3 EV

HSL_COLORS = [('red', 'Đỏ', 0), ('orange', 'Cam', 30), ('yellow', 'Vàng', 60), ('green', 'Lục', 120),
              ('aqua', 'Lam ngọc', 180), ('blue', 'Lam', 225), ('purple', 'Tím', 270), ('magenta', 'Hồng', 315)]

GROUPS = [
    ('Cân bằng trắng', [
        ('temp', 'Nhiệt độ màu (lạnh ↔ ấm)', -100, 100, 0),
        ('tint', 'Sắc (xanh lá ↔ hồng)', -100, 100, 0),
    ]),
    ('Ánh sáng', [
        ('exposure', 'Phơi sáng (±3 EV)', -100, 100, 0),
        ('contrast', 'Tương phản', -100, 100, 0),
        ('highlights', 'Vùng sáng', -100, 100, 0),
        ('shadows', 'Vùng tối', -100, 100, 0),
        ('whites', 'Điểm trắng', -100, 100, 0),
        ('blacks', 'Điểm đen', -100, 100, 0),
    ]),
    ('Hiện diện', [
        ('texture_g', 'Kết cấu (texture)', -100, 100, 0),
        ('clarity', 'Độ trong (clarity)', -100, 100, 0),
        ('dehaze', 'Khử ám mờ (dehaze)', -100, 100, 0),
        ('vibrance', 'Độ rực (vibrance)', -100, 100, 0),
        ('saturation', 'Bão hòa', -100, 100, 0),
    ]),
    ('Đường cong', [
        ('curve_hl', 'Vùng sáng nhất', -100, 100, 0),
        ('curve_lt', 'Vùng sáng vừa', -100, 100, 0),
        ('curve_dk', 'Vùng tối vừa', -100, 100, 0),
        ('curve_sh', 'Vùng tối nhất', -100, 100, 0),
    ]),
    ('HSL · Sắc độ', [(f'hsl_h_{k}', n, -100, 100, 0) for k, n, _ in HSL_COLORS]),
    ('HSL · Bão hòa', [(f'hsl_s_{k}', n, -100, 100, 0) for k, n, _ in HSL_COLORS]),
    ('HSL · Độ sáng', [(f'hsl_l_{k}', n, -100, 100, 0) for k, n, _ in HSL_COLORS]),
    ('Chỉnh màu 3 vùng', [
        ('cg_sh_hue', 'Vùng tối: màu (độ)', 0, 359, 0),
        ('cg_sh_sat', 'Vùng tối: độ đậm', 0, 100, 0),
        ('cg_mid_hue', 'Trung tông: màu (độ)', 0, 359, 0),
        ('cg_mid_sat', 'Trung tông: độ đậm', 0, 100, 0),
        ('cg_hi_hue', 'Vùng sáng: màu (độ)', 0, 359, 0),
        ('cg_hi_sat', 'Vùng sáng: độ đậm', 0, 100, 0),
        ('cg_balance', 'Cân đối tối ↔ sáng', -100, 100, 0),
    ]),
    ('Chi tiết', [
        ('ai_nr', 'Khử nhiễu AI', 0, 100, 0),
        ('ai_detail', 'Tái tạo chi tiết', 0, 100, 0),
        ('sharpen', 'Làm nét', 0, 150, 0),
        ('sharpen_mask', 'Che vùng phẳng khi làm nét', 0, 100, 0),
        ('nr_luma', 'Khử nhiễu hạt (sáng)', 0, 100, 0),
        ('nr_color', 'Khử nhiễu màu', 0, 100, 0),
    ]),
    ('Ống kính', [
        ('lens_vig', 'Bù tối góc ống kính', -100, 100, 0),
        ('defringe', 'Khử viền tím / xanh', 0, 100, 0),
    ]),
    ('Hiệu ứng', [
        ('vignette', 'Viền tối / sáng (sau khi cắt)', -100, 100, 0),
        ('grain', 'Hạt film', 0, 100, 0),
        ('bw', 'Đen trắng', 0, 1, 0),
    ]),
]
KEYS = [k for _, items in GROUPS for k, *_ in items]
HSL_KEYS = [k for k in KEYS if k.startswith('hsl_')]


# ---------------- tiện ích ----------------
def luma(x):
    return x[..., 0] * 0.2126 + x[..., 1] * 0.7152 + x[..., 2] * 0.0722


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def to_lin(x):
    x = np.clip(x, 0, None)
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def to_srgb(x):
    x = np.clip(x, 0, None)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)


def gblur(x, sigma):
    """Gaussian; sigma lớn thì làm ở ảnh thu nhỏ cho nhanh."""
    if sigma < 0.3:
        return x
    if sigma <= 6:
        return cv2.GaussianBlur(x, (0, 0), sigma)
    h, w = x.shape[:2]
    f = sigma / 4
    sw, sh = max(4, int(w / f)), max(4, int(h / f))
    s = cv2.resize(x, (sw, sh), interpolation=cv2.INTER_AREA)
    s = cv2.GaussianBlur(s, (0, 0), 4)
    return cv2.resize(s, (w, h), interpolation=cv2.INTER_LINEAR)


def guided(I, p, r, eps):
    """Lọc dẫn hướng (He et al.): làm mượt nhưng giữ cạnh. Làm ở ảnh thu nhỏ khi bán kính lớn."""
    h, w = I.shape[:2]
    f = max(1.0, r / 8)
    if f > 1:
        sw, sh = max(8, int(w / f)), max(8, int(h / f))
        Is = cv2.resize(I, (sw, sh), interpolation=cv2.INTER_AREA)
        ps = cv2.resize(p, (sw, sh), interpolation=cv2.INTER_AREA)
        rs = max(1, int(round(r / f)))
    else:
        Is, ps, rs = I, p, max(1, int(r))
    k = (2 * rs + 1, 2 * rs + 1)
    mI = cv2.blur(Is, k)
    mp = cv2.blur(ps, k)
    cIp = cv2.blur(Is * ps, k) - mI * mp
    vI = cv2.blur(Is * Is, k) - mI * mI
    a = cIp / (vI + eps)
    b = mp - a * mI
    ma, mb = cv2.blur(a, k), cv2.blur(b, k)
    if f > 1:
        ma = cv2.resize(ma, (w, h), interpolation=cv2.INTER_LINEAR)
        mb = cv2.resize(mb, (w, h), interpolation=cv2.INTER_LINEAR)
    return ma * I + mb


def apply_luma(img, Y, Yn):
    """Đổi độ sáng mà giữ màu (nhân cùng tỉ lệ cho 3 kênh). Màu đậm vượt ngưỡng thì giảm bão hòa
    vừa đủ thay vì cắt kênh (tránh đỏ thành hồng rực, xanh thành lơ)."""
    out = img * (Yn / np.maximum(Y, 1e-4))[..., None]
    mx = out.max(2)
    over = mx > 1.0
    if over.any():
        y = np.minimum(Yn, 0.999)[..., None]
        k = np.where(over, (1 - y[..., 0]) / np.maximum(mx - y[..., 0], 1e-4), 1.0)[..., None]
        out = np.where(over[..., None], y + (out - y) * k, out)
    return out


def hue_vec(deg):
    """Vectơ màu (tổng = 0) theo góc màu, dùng để ám màu mà không đổi độ sáng."""
    h = np.deg2rad(deg)
    v = np.array([np.cos(h), np.cos(h - 2 * np.pi / 3), np.cos(h + 2 * np.pi / 3)], np.float32)
    return v - v.mean()


def wb_gain(temp, tint):
    """Hệ số kênh R,G,B (tuyến tính) cho nhiệt độ / sắc."""
    t, ti = temp / 100, tint / 100
    g = np.array([2 ** (0.9 * t), 2 ** (-0.6 * ti), 2 ** (-0.9 * t)], np.float32)
    g[[0, 2]] *= 2 ** (0.2 * ti)
    return g / (g @ np.array([0.2126, 0.7152, 0.0722], np.float32))


def wb_from_color(rgb):
    """Bấm chọn điểm trắng: tìm temp/tint để màu rgb (sRGB 0..1) thành xám trung tính."""
    lin = to_lin(np.asarray(rgb, np.float32)) + 1e-5
    best, bt, bi = 1e9, 0, 0
    for t in range(-100, 101, 4):
        for ti in range(-100, 101, 4):
            c = lin * wb_gain(t, ti)
            e = float(np.std(np.log(c)))
            if e < best:
                best, bt, bi = e, t, ti
    for t in range(bt - 4, bt + 5):
        for ti in range(bi - 4, bi + 5):
            if -100 <= t <= 100 and -100 <= ti <= 100:
                e = float(np.std(np.log(lin * wb_gain(t, ti))))
                if e < best:
                    best, bt, bi = e, t, ti
    return bt, bi


def active(p):
    return any(p.get(k, 0) for k in KEYS if k not in ('vignette', 'grain', 'ai_nr', 'ai_detail'))


# ---------------- chạy song song theo dải ảnh ----------------
import os
from concurrent.futures import ThreadPoolExecutor

from . import perf

_POOL = ThreadPoolExecutor(perf.THREADS)
MAP_SIDE = perf.MAP_SIDE        # các lớp "bản đồ" vùng (nền sáng/tối, độ mờ) tính ở ảnh nhỏ rồi phóng lên


PAR_MIN = 200_000          # từ cỡ này trở lên thì chia dải chạy nhiều luồng (cả ảnh xem trước)
PAR_PX = 48_000            # mỗi dải chừng này điểm ảnh (~0,6 MB): nằm gọn trong bộ nhớ đệm của nhân CPU.
                           # Ảnh lớn nghẽn ở băng thông RAM chứ không ở tính toán; dải nhỏ làm hết các phép
                           # trong bộ đệm rồi mới ghi ra RAM một lần -> nhanh gấp 3-4 lần dải to.


def _bands(h, w):
    n = int(min(_POOL._max_workers, max(1, (h * w) // 120_000)))
    return np.linspace(0, h, n + 1).astype(int)


def par(fn, *arrs):
    """Chạy hàm theo từng điểm ảnh trên nhiều luồng, chia ảnh thành nhiều dải ngang mỏng. Ảnh nhỏ thì chạy thẳng."""
    a0 = arrs[0]
    h, w = a0.shape[:2]
    if h * w < PAR_MIN:
        return fn(*arrs)
    rows = max(1, PAR_PX // max(1, w))
    ys = list(range(0, h, rows)) + [h]
    first = fn(*[None if a is None else a[0:ys[1]] for a in arrs])
    out = np.empty((h,) + first.shape[1:], first.dtype)
    out[0:ys[1]] = first

    def job(i):
        y0, y1 = ys[i], ys[i + 1]
        out[y0:y1] = fn(*[None if a is None else a[y0:y1] for a in arrs])
    for _ in _POOL.map(job, range(1, len(ys) - 1)):
        pass
    return out


def par_ov(fn, img, ov):
    """Như par nhưng mỗi dải lấy thêm ov dòng chồng mép (cho bộ lọc có bán kính) rồi cắt bỏ phần chồng."""
    h = img.shape[0]
    if img.shape[0] * img.shape[1] < PAR_MIN:
        return fn(img)
    ov = int(ov)
    ys = _bands(*img.shape[:2])
    n = min(len(ys) - 1, h // max(1, 2 * ov))          # dải phải cao hơn hẳn phần chồng mép
    if n < 2:
        return fn(img)
    ys = np.linspace(0, h, n + 1).astype(int)

    def run(y0, y1):
        a0, a1 = max(0, y0 - ov), min(h, y1 + ov)
        return fn(img[a0:a1])[y0 - a0: y0 - a0 + (y1 - y0)]
    fs = [_POOL.submit(run, y0, y1) for y0, y1 in zip(ys[:-1], ys[1:])]
    return np.concatenate([f.result() for f in fs], 0)


def _small(img):
    h, w = img.shape[:2]
    f = MAP_SIDE / max(h, w)
    if f >= 1:
        return img
    return cv2.resize(img, (max(8, round(w * f)), max(8, round(h * f))), interpolation=cv2.INTER_AREA)


def _up(m, shape):
    if m.shape[:2] == tuple(shape[:2]):
        return m
    return cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


# ---------------- các bước ----------------
def _wb_px(img, p):
    ev = p['exposure'] / 100 * EV_RANGE
    lin = to_lin(img) * wb_gain(p['temp'], p['tint']) * np.float32(2 ** ev)
    # nén vùng sáng mềm khi vượt trắng (không cắt cụt đột ngột như máy ảnh)
    Y = luma(lin)
    knee = 0.8
    over = Y > knee
    if over.any():
        t = np.maximum(Y - knee, 0) / (1 - knee)
        Yc = np.where(over, knee + (1 - knee) * t / (1 + t), Y)
        lin = apply_luma(lin, Y, Yc)
        mx = lin.max(2, keepdims=True)
        lin = lin / np.maximum(mx, 1)                     # giữ sắc khi một kênh tràn
    return to_srgb(lin).astype(np.float32)


def _wb_exposure(img, p):
    if not (p['exposure'] or p['temp'] or p['tint']):
        return img
    return par(lambda x: _wb_px(x, p), img)


def _tone_meas(img):
    # đo sáng theo cả kênh mạnh nhất: áo đỏ đậm không bị coi là vùng tối (không bị đẩy thành hồng)
    return np.clip(0.4 * luma(img) + 0.6 * img.max(2), 0, 1.5).astype(np.float32)


def _tone_px(img, Bv, p):
    hl, sh, wh, bl = p['highlights'] / 100, p['shadows'] / 100, p['whites'] / 100, p['blacks'] / 100
    Y = _tone_meas(img)
    Yn = Y
    if Bv is not None:
        gain = np.zeros_like(Y)
        if hl:
            gain += hl * 1.0 * smoothstep(0.35, 0.95, Bv)
        if sh:
            gain += sh * 1.4 * (1 - smoothstep(0.02, 0.5, Bv))
        Yn = Y * np.power(np.float32(2.0), gain)
        if hl < 0:                                   # kéo vùng sáng về: nén mềm nốt phần còn cháy
            o = np.maximum(Yn - 0.9, 0)
            Yn = np.where(Yn > 0.9, 0.9 + o / (1 + o * 6 * -hl), Yn)
    if wh:
        Yn = Yn * (1 + 0.35 * wh * smoothstep(0.35, 1.0, Yn))
    if bl:
        d = (1 - smoothstep(0.0, 0.35, Yn))
        Yn = Yn + bl * 0.10 * d * (1 - Yn) if bl > 0 else Yn * (1 + bl * 0.9 * d)
    return apply_luma(img, Y, np.clip(Yn, 0, None)).astype(np.float32)


def _tone(img, p, big):
    if not (p['highlights'] or p['shadows'] or p['whites'] or p['blacks']):
        return img
    Bv = None
    if p['highlights'] or p['shadows']:
        # lớp nền giữ cạnh (tính ở ảnh nhỏ): chỉnh theo vùng, không mất chi tiết nhỏ, không quầng quanh viền
        sm = _small(img)
        L = np.log2(_tone_meas(sm) + 1e-3)
        B = guided(L, L, max(sm.shape[:2]) / 40, 0.25)
        Bv = _up(np.clip(np.power(np.float32(2.0), B), 0, 1.2).astype(np.float32), img.shape)
    return par(lambda x, b: _tone_px(x, b, p), img, Bv)


def _contrast(img, p):
    c = p['contrast'] / 100
    if not c:
        return img
    k = 1.5 if c > 0 else 1.0

    def f(x):
        x = np.clip(x, 0, 1)
        return (x + c * k * (x - x * x) * (2 * x - 1)).astype(np.float32)
    return par(f, img)


def _curve(img, p):
    a = [p['curve_sh'], p['curve_dk'], p['curve_lt'], p['curve_hl']]
    if not any(a):
        return img
    x = np.linspace(0, 1, 1024, dtype=np.float32)
    y = x.copy()
    for amt, c in zip(a, (0.125, 0.375, 0.625, 0.875)):
        if amt:
            w = np.clip(1 - np.abs(x - c) / 0.25, 0, 1)
            w = np.sin(w * np.pi / 2) ** 2
            y = y + amt / 100 * 0.14 * w * np.maximum(np.sin(np.clip(x, 0, 1) * np.pi), 0) ** 0.5
    y = np.maximum.accumulate(np.clip(y, 0, 1)).astype(np.float32)   # giữ đường cong đi lên

    def f(im):
        Y = np.clip(luma(im), 0, 1)
        Yn = np.interp(Y, x, y).astype(np.float32)
        return apply_luma(im, np.maximum(Y, 1e-4), Yn).astype(np.float32)
    return par(f, img)


def _dehaze(img, p, big):
    d = p['dehaze'] / 100
    if not d:
        return img
    sm = np.clip(_small(img), 0, 1).astype(np.float32)
    k = max(3, int(max(sm.shape[:2]) / 230) | 1)
    dark = cv2.erode(sm.min(2), np.ones((k, k), np.uint8))
    flat = dark.reshape(-1)
    idx = np.argsort(flat)[-max(1, flat.size // 1000):]
    A = np.clip(sm.reshape(-1, 3)[idx].mean(0), 0.5, 1.0).astype(np.float32)
    if d > 0:
        dk = guided(luma(sm).astype(np.float32), dark.astype(np.float32), max(sm.shape[:2]) / 100, 1e-3)
        t_s = np.clip(1 - 0.9 * d * dk / A.max(), 0.15, 1).astype(np.float32)
        o_s = (sm - A) / t_s[..., None] + A
        m0, m1 = float(luma(sm).mean()), float(luma(np.clip(o_s, 0, 1)).mean())
        g = np.float32((m0 / max(m1, 1e-3)) ** 0.5)          # giữ độ sáng chung, chỉ lấy lại độ trong và màu
        t = _up(t_s, img.shape)
        return par(lambda x, tt: ((np.clip(x, 0, 1) - A) / tt[..., None] + A) * g, img, t)
    return par(lambda x: (np.clip(x, 0, 1) * (1 + d * 0.5) - A * d * 0.5).astype(np.float32), img)


def _detail_boost(img, p, big, skin):
    tx, cl = p['texture_g'] / 100, p['clarity'] / 100
    if not (tx or cl):
        return img
    Y = par(lambda x: np.clip(luma(x), 0, 1).astype(np.float32), img)
    band = B = None
    if tx:
        s1, s2 = max(0.8, big / 1500), max(2.0, big / 300)
        band = gblur(Y, s1) - gblur(Y, s2)
    if cl:
        sm = _small(Y)
        B = _up(guided(sm, sm, max(sm.shape[:2]) / 60, 0.02).astype(np.float32), Y.shape)

    def f(im, y, bd, b, sk):
        add = np.zeros_like(y)
        if bd is not None:
            w = 1.0 if sk is None or tx < 0 else (1 - 0.7 * sk)
            add += tx * 1.2 * bd * w
        if b is not None:
            wmid = 1 - np.abs(2 * y - 1) ** 2
            if sk is not None and cl > 0:
                wmid = wmid * (1 - 0.6 * sk)
            add += cl * 1.0 * (y - b) * wmid
        return apply_luma(im, np.maximum(y, 1e-4), np.clip(y + add, 0, None)).astype(np.float32)
    return par(f, img, Y, band, B, skin)


def _hsl_px(img, p):
    hv = [(p[f'hsl_h_{k}'], p[f'hsl_s_{k}'], p[f'hsl_l_{k}'], c) for k, _, c in HSL_COLORS]
    if not any(h or s or l for h, s, l, _ in hv):
        return img
    x = np.clip(img, 0, 1).astype(np.float32)
    hsv = cv2.cvtColor(x, cv2.COLOR_RGB2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    centers = [c for *_, c in hv]
    dH = np.zeros_like(H)
    dS = np.zeros_like(H)
    dL = np.zeros_like(H)
    for i, (h, s, l, c) in enumerate(hv):
        if not (h or s or l):
            continue
        prev_c = centers[i - 1] if i > 0 else centers[-1] - 360
        next_c = centers[i + 1] if i < len(centers) - 1 else centers[0] + 360
        d = (H - c + 540) % 360 - 180                         # lệch màu so với tâm, −180..180
        lo, hi = c - prev_c, next_c - c
        w = np.where(d < 0, 1 + d / lo, 1 - d / hi)
        w = np.clip(w, 0, 1)
        w = w * w * (3 - 2 * w)
        if h:
            dH += w * h / 100 * 0.5 * (hi if h > 0 else lo)
        if s:
            dS += w * s / 100
        if l:
            dL += w * l / 100
    satw = smoothstep(0.03, 0.3, S)                           # màu xám không bị ảnh hưởng
    H2 = (H + dH * satw) % 360
    S2 = np.clip(S * (1 + dS), 0, 1)
    out = cv2.cvtColor(np.dstack([H2, S2, V]).astype(np.float32), cv2.COLOR_HSV2RGB)
    if dL.any():
        Y0 = luma(out)
        out = apply_luma(out, Y0, Y0 * np.power(2.0, dL * 0.9 * satw))
    return out


def _vib_px(img, p, skin):
    vib, sat = p['vibrance'] / 100, p['saturation'] / 100
    if not (vib or sat):
        return img
    Y = luma(img)[..., None]
    s = img.max(2) - img.min(2)
    low = 1 - np.clip(s * 1.6, 0, 1)
    k = 1 + sat + vib * low
    if skin is not None and vib > 0:
        k = k - vib * 0.6 * skin * low                         # độ rực bảo vệ màu da (như Lightroom)
    return Y + (img - Y) * k[..., None]


def _grade_px(img, p):
    zones = [(p['cg_sh_hue'], p['cg_sh_sat']), (p['cg_mid_hue'], p['cg_mid_sat']), (p['cg_hi_hue'], p['cg_hi_sat'])]
    if not any(s for _, s in zones):
        return img
    Y = np.clip(luma(img), 0, 1)
    b = p['cg_balance'] / 100
    pivot = 0.5 - 0.3 * b
    lo = 1 - smoothstep(0.0, pivot + 0.15, Y)
    hi = smoothstep(pivot - 0.15, 1.0, Y)
    mid = np.clip(1 - lo - hi, 0, 1) + 4 * Y * (1 - Y) * 0.25
    out = img.copy()
    for (h, s), w in zip(zones, (lo, mid, hi)):
        if s:
            out = out + (w * s / 100 * 0.22)[..., None] * hue_vec(h)
    return apply_luma(out, np.maximum(luma(out), 1e-4), Y)


def _hsl(img, p):
    if not any(p[k] for k in HSL_KEYS):
        return img
    return par(lambda x: _hsl_px(x, p).astype(np.float32), img)


def _vib_sat(img, p, skin):
    if not (p['vibrance'] or p['saturation']):
        return img
    return par(lambda x, sk: _vib_px(x, p, sk).astype(np.float32), img, skin)


def _grade(img, p):
    if not any(p[k] for k in ('cg_sh_sat', 'cg_mid_sat', 'cg_hi_sat')):
        return img
    return par(lambda x: _grade_px(x, p).astype(np.float32), img)


def _radial(shape, n=256):
    """r² chuẩn hóa từ tâm ảnh (0 ở tâm, 1 ở góc), tính ở lưới nhỏ rồi phóng lên."""
    h, w = shape[:2]
    sh, sw = (n, max(8, round(n * w / h))) if h >= w else (max(8, round(n * h / w)), n)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    yy = (yy + 0.5) / sh * 2 - 1
    xx = (xx + 0.5) / sw * 2 - 1
    r2 = (xx * xx + yy * yy) / 2
    return cv2.resize(r2, (w, h), interpolation=cv2.INTER_LINEAR)


def _lens(img, p, big):
    v, df = p['lens_vig'] / 100, p['defringe'] / 100
    out = img
    if v:
        r2 = _radial(img.shape)
        g = 1 + v * 0.8 * r2 * np.sqrt(r2)
        out = par(lambda x, gg: to_srgb(to_lin(x) * gg[..., None]).astype(np.float32), out, g)
    if df:
        out = par_ov(lambda x: _defringe_px(x, df, big), out, 48)
    return out


def _defringe_px(out, df, big):
    x = np.clip(out, 0, 1).astype(np.float32)
    Y = luma(x)
    gx = cv2.Sobel(Y, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(Y, cv2.CV_32F, 0, 1, ksize=3)
    e = cv2.dilate(np.clip(np.hypot(gx, gy) * 3, 0, 1), np.ones((5, 5), np.uint8))
    e = gblur(e, max(1.0, big / 2000))
    hsv = cv2.cvtColor(x, cv2.COLOR_RGB2HSV)
    H, S = hsv[..., 0], hsv[..., 1]
    purple = smoothstep(240, 275, H) * (1 - smoothstep(320, 345, H))
    green = smoothstep(75, 100, H) * (1 - smoothstep(150, 170, H)) * (1 - smoothstep(0.35, 0.7, Y))
    m = np.clip((purple + green * 0.7) * e * smoothstep(0.08, 0.3, S) * df * 1.5, 0, 1)[..., None]
    return (x * (1 - m) + Y[..., None] * m).astype(np.float32)


def _denoise(img, p, big):
    nl, nc = p['nr_luma'] / 100, p['nr_color'] / 100
    if not (nl or nc):
        return img
    r = max(1.0, big / 600) * (0.5 + 1.5 * nc) * 2
    return par_ov(lambda x: _denoise_px(x, p, big), img, r * 3 + 16)


def _denoise_px(img, p, big):
    nl, nc = p['nr_luma'] / 100, p['nr_color'] / 100
    if not (nl or nc):
        return img
    x = np.clip(img, 0, 1).astype(np.float32)
    lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
    if nc:
        r = max(1.0, big / 600) * (0.5 + 1.5 * nc)
        for i in (1, 2):
            sm = guided(lab[..., 0] / 100, lab[..., i], r * 2, 0.02)
            lab[..., i] = lab[..., i] * (1 - nc) + sm * nc
    if nl:
        L = lab[..., 0] / 100
        r = max(1, int(round(big / 1800 * (1 + 2 * nl))))
        sm = guided(L, L, r, (0.0004 + 0.004 * nl ** 2))
        lab[..., 0] = (L * (1 - nl) + sm * nl) * 100
    return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)


def _sharpen(img, p, big):
    if not p['sharpen']:
        return img
    return par_ov(lambda x: _sharpen_px(x, p, big), img, 24)


def _sharpen_px(img, p, big):
    a = p['sharpen'] / 100
    if not a:
        return img
    x = np.clip(img, 0, 1).astype(np.float32)
    Y = luma(x)
    r = max(0.6, big / 4000)
    det = Y - cv2.GaussianBlur(Y, (0, 0), r)
    m = p['sharpen_mask'] / 100
    if m:
        gx = cv2.Sobel(Y, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(Y, cv2.CV_32F, 0, 1, ksize=3)
        e = gblur(np.hypot(gx, gy), 1.5)
        det = det * smoothstep(m * 0.25 * 0.4, m * 0.25 + 0.02, e)
    det = np.clip(det * a * 1.6, -0.12, 0.12)                 # tránh quầng trắng/đen quanh cạnh
    return apply_luma(x, np.maximum(Y, 1e-4), np.clip(Y + det, 0, None))


def _bw(img, p):
    if not p['bw']:
        return img
    return par(lambda x: np.repeat((x[..., 0] * 0.30 + x[..., 1] * 0.59 + x[..., 2] * 0.11)[..., None], 3, 2), img)


def apply(img, p, skin=None):
    """Toàn bộ bước sáng/màu (trừ viền tối và hạt). img sRGB float 0..1."""
    big = max(img.shape[:2])
    out = img
    out = _wb_exposure(out, p)
    out = _tone(out, p, big)
    out = _contrast(out, p)
    out = _curve(out, p)
    out = _dehaze(out, p, big)
    out = _detail_boost(out, p, big, skin)
    out = _hsl(out, p)
    out = _vib_sat(out, p, skin)
    out = _grade(out, p)
    out = _lens(out, p, big)
    out = _denoise(out, p, big)
    out = _sharpen(out, p, big)
    out = _bw(out, p)
    return np.clip(out, 0, 1).astype(np.float32)


def vignette(img, p):
    v = p.get('vignette', 0) / 100
    if not v:
        return img
    r = np.sqrt(_radial(img.shape))
    m = smoothstep(0.35, 1.0, r).astype(np.float32)
    if v < 0:
        return par(lambda x, mm: x * (1 + v * 0.75 * mm[..., None]), img, m)
    return par(lambda x, mm: x + (1 - x) * v * 0.6 * mm[..., None], img, m)


def auto_levels(img):
    """Gợi ý điểm trắng / điểm đen như nút Auto: kéo cho vùng sáng nhất gần trắng, tối nhất gần đen."""
    Y = luma(cv2.resize(img, (max(8, img.shape[1] // 4), max(8, img.shape[0] // 4)), interpolation=cv2.INTER_AREA))
    lo, hi = np.percentile(Y, [0.5, 99.5])
    wh = int(np.clip((0.97 - hi) * 250, -30, 40))
    bl = int(np.clip(-(lo - 0.02) * 400, -30, 15))
    return wh, bl
