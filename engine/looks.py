"""Áp màu (bộ màu có sẵn của BeSe + nạp LUT .cube của người dùng) và hiệu ứng ánh nắng.

Mọi bộ màu tự viết bằng công thức (đường cong, tách tông, bão hòa), không lấy preset/LUT của phần mềm khác.
Bộ màu được dựng thành bảng màu 3D 33x33x33 rồi áp bằng nội suy ba chiều, giống cách áp LUT .cube.
"""
import math
import os

import cv2
import numpy as np

from .develop import par

N = 33

LOOKS = ['Không áp màu', 'Trong trẻo', 'Hàn Quốc sáng', 'Phim Nhật', 'Nắng vàng ấm', 'Điện ảnh xanh – cam',
         'Phim cổ điển', 'Cưới pastel', 'Kem sữa', 'Lạnh trầm', 'Rực rỡ', 'Đen trắng tương phản',
         'Đen trắng mềm', 'LUT tự nạp (.cube)…']
LUT_INDEX = len(LOOKS) - 1


# ---------------- công cụ màu ----------------
def _Y(x):
    return x[..., 0:1] * 0.2126 + x[..., 1:2] * 0.7152 + x[..., 2:3] * 0.0722


def _sat(x, s):
    y = _Y(x)
    return y + (x - y) * s


def _curve(x, xs, ys):
    return np.interp(x, xs, ys).astype(np.float32)


def _chan(x, r=None, g=None, b=None):
    o = x.copy()
    for i, c in enumerate((r, g, b)):
        if c is not None:
            o[..., i] = _curve(x[..., i], *c)
    return o


def _hue(deg):
    h = math.radians(deg)
    v = np.array([math.cos(h), math.cos(h - 2 * math.pi / 3), math.cos(h + 2 * math.pi / 3)], np.float32)
    return v - v.mean()


def _split(x, sh_hue, sh, hi_hue, hi):
    """Tách tông: ám màu vùng tối / vùng sáng, giữ độ sáng."""
    y = _Y(x)
    ws = np.clip(1 - y / 0.55, 0, 1) ** 1.5
    wh = np.clip((y - 0.45) / 0.55, 0, 1) ** 1.5
    return x + ws * sh * _hue(sh_hue) + wh * hi * _hue(hi_hue)


def _fade(x, black, white=1.0):
    return black + x * (white - black)


def _s(x, k):
    """Đường cong chữ S quanh 0,5 (k > 0 tăng tương phản, k < 0 giảm)."""
    return np.clip(x + k * (x - 0.5) * (1 - np.abs(2 * x - 1)) * 2, 0, 1)


def _skin_keep(x, out, amt=0.5):
    """Giữ màu da gần với gốc (da không bị xanh, xám) khi bộ màu ám mạnh."""
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    sk = np.clip((r - g) * 6, 0, 1) * np.clip((g - b) * 6, 0, 1) * np.clip((r - b) * 3, 0, 1)
    sk = (sk * amt)[..., None]
    y0, y1 = _Y(x), _Y(out)
    keep = x * (y1 / np.maximum(y0, 1e-4))
    return out * (1 - sk) + np.clip(keep, 0, 1) * sk


# ---------------- các bộ màu ----------------
def _look(i, x):
    if i == 1:      # Trong trẻo: sáng, sạch, hơi lạnh trung tính
        o = _curve(x, [0, .25, .5, .75, 1], [0.02, .27, .54, .79, 1])
        o = _split(o, 210, 0.02, 40, 0.01)
        o = _sat(o, 1.08)
    elif i == 2:    # Hàn Quốc sáng: thoáng, tương phản thấp, xanh lá dịu, da hồng nhẹ
        o = _curve(x, [0, .2, .5, .8, 1], [0.05, .27, .58, .85, .98])
        y = _Y(o)
        o = _sat(o, 0.86)
        o = o + np.clip(1 - np.abs(y - 0.65) * 2.5, 0, 1) * 0.012 * _hue(345)
        o = _chan(o, g=([0, .5, 1], [0, .51, .99]), b=([0, .5, 1], [0.03, .52, 1]))
    elif i == 3:    # Phim Nhật: đen nhạt, vùng tối xanh ngọc, vùng sáng kem, bão hòa thấp
        o = _fade(x, 0.07, 0.97)
        o = _s(o, -0.08)
        o = _split(o, 175, 0.05, 45, 0.035)
        o = _sat(o, 0.82)
    elif i == 4:    # Nắng vàng ấm
        o = _chan(x, r=([0, .5, 1], [0.01, .56, 1]), b=([0, .5, 1], [0, .42, .9]))
        o = _split(o, 30, 0.02, 45, 0.05)
        o = _s(o, 0.06)
        o = _sat(o, 1.08)
    elif i == 5:    # Điện ảnh xanh – cam
        o = _s(x, 0.14)
        o = _split(o, 190, 0.07, 30, 0.06)
        o = _sat(o, 1.05)
        o = _skin_keep(x, o, 0.35)
    elif i == 6:    # Phim cổ điển: phai, ấm, tím nhẹ vùng tối
        o = _fade(x, 0.08, 0.94)
        o = _split(o, 300, 0.03, 40, 0.05)
        o = _sat(o, 0.75)
        o = _chan(o, r=([0, .5, 1], [0.02, .52, 1]))
    elif i == 7:    # Cưới pastel: sáng, mềm, bão hòa thấp, ấm nhẹ
        o = _curve(x, [0, .25, .5, .75, 1], [0.08, .34, .6, .83, .98])
        o = _sat(o, 0.78)
        o = _split(o, 330, 0.015, 45, 0.02)
    elif i == 8:    # Kem sữa: be kem, nhạt màu
        o = _fade(x, 0.05, 0.97)
        o = _sat(o, 0.7)
        o = o + 0.025 * _hue(40)
        o = _s(o, -0.05)
    elif i == 9:    # Lạnh trầm
        o = _curve(x, [0, .3, .6, 1], [0.03, .25, .55, .95])
        o = _split(o, 215, 0.05, 200, 0.02)
        o = _sat(o, 0.8)
        o = _skin_keep(x, o, 0.4)
    elif i == 10:   # Rực rỡ
        o = _s(x, 0.1)
        o = _sat(o, 1.3)
        o = _skin_keep(x, o, 0.45)
    elif i == 11:   # Đen trắng tương phản
        y = x[..., 0:1] * 0.3 + x[..., 1:2] * 0.6 + x[..., 2:3] * 0.1
        o = np.repeat(_s(_curve(y, [0, .1, 1], [0, .06, 1]), 0.22), 3, -1)
    elif i == 12:   # Đen trắng mềm, hơi ấm
        y = x[..., 0:1] * 0.35 + x[..., 1:2] * 0.55 + x[..., 2:3] * 0.1
        o = np.repeat(_fade(_s(y, -0.05), 0.05, 0.97), 3, -1) + 0.012 * _hue(40)
    else:
        o = x
    return np.clip(o, 0, 1).astype(np.float32)


_tables = {}


def _grid():
    v = np.linspace(0, 1, N, dtype=np.float32)
    r, g, b = np.meshgrid(v, v, v, indexing='ij')
    return np.stack([r, g, b], -1)


def table(i):
    if i not in _tables:
        _tables[i] = _look(i, _grid())
    return _tables[i]


# ---------------- LUT .cube ----------------
_cube_cache = {}


def load_cube(path):
    """Đọc file .cube (3D). Trả về bảng [r, g, b, 3]. Lỗi định dạng thì báo ValueError."""
    key = (path, os.path.getmtime(path))
    if key in _cube_cache:
        return _cube_cache[key]
    size, lo, hi, rows = None, np.zeros(3, np.float32), np.ones(3, np.float32), []
    with open(path, encoding='utf-8', errors='ignore') as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            u = s.upper()
            if u.startswith('LUT_3D_SIZE'):
                size = int(s.split()[1])
            elif u.startswith('LUT_1D_SIZE'):
                raise ValueError('LUT 1D chưa hỗ trợ')
            elif u.startswith('DOMAIN_MIN'):
                lo = np.array(s.split()[1:4], np.float32)
            elif u.startswith('DOMAIN_MAX'):
                hi = np.array(s.split()[1:4], np.float32)
            elif u.startswith('TITLE') or u[0].isalpha():
                continue
            else:
                p = s.split()
                if len(p) >= 3:
                    rows.append([float(p[0]), float(p[1]), float(p[2])])
    if not size or size < 2 or size > 129 or len(rows) != size ** 3:
        raise ValueError('file .cube không hợp lệ')
    a = np.asarray(rows, np.float32).reshape(size, size, size, 3)      # thứ tự file: b ngoài, r trong
    a = (a - lo) / np.maximum(hi - lo, 1e-6)
    t = np.ascontiguousarray(a.transpose(2, 1, 0, 3))                    # -> [r, g, b]
    _cube_cache.clear()
    _cube_cache[key] = t
    return t


_atlas_cache = {}


def _atlas(t):
    """Trải bảng 3D thành ảnh 2D: hàng = g, cột = b*N + r. Nội suy song tuyến của cv2.remap theo (r, g)
    nằm gọn trong một lát b, nên chỉ cần 2 lần remap (2 lát b kề nhau) rồi trộn: nhanh hơn nhiều lần."""
    k = id(t)
    if k not in _atlas_cache:
        n = t.shape[0]
        a = np.ascontiguousarray(t.transpose(1, 2, 0, 3).reshape(n, n * n, 3)).astype(np.float32)
        if len(_atlas_cache) > 8:
            _atlas_cache.clear()
        _atlas_cache[k] = (a, t)
    return _atlas_cache[k][0]


def _apply_table(x, t):
    n = t.shape[0]
    A = _atlas(t)

    def run(c):
        c = np.clip(c, 0, 1)
        r, g, b = c[..., 0] * (n - 1), c[..., 1] * (n - 1), c[..., 2] * (n - 1)
        b0 = np.minimum(np.floor(b), n - 2)
        fb = (b - b0)[..., None]
        mx = (b0 * n + r).astype(np.float32)
        my = g.astype(np.float32)
        o0 = cv2.remap(A, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        o1 = cv2.remap(A, mx + n, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return o0 + (o1 - o0) * fb
    return par(run, x)


def apply(img, p):
    i = int(p.get('look', 0))
    amt = p.get('look_amt', 0) / 100
    if not i or amt <= 0:
        return img
    if i == LUT_INDEX:
        path = p.get('lut_file') or ''
        if not (path and os.path.isfile(path)):
            return img
        try:
            t = load_cube(path)
        except Exception:
            return img
    else:
        t = table(i)
    x = np.clip(img, 0, 1).astype(np.float32)
    o = _apply_table(x, t)
    return x + (o - x) * amt if amt < 1 else o


# ---------------- ánh nắng ----------------
SUN_POS = ['Trên trái', 'Trên giữa', 'Trên phải', 'Bên trái', 'Bên phải']
_SRC = [(-0.08, -0.12), (0.5, -0.25), (1.08, -0.12), (-0.2, 0.35), (1.2, 0.35)]


def sun(img, p):
    a = p.get('sun', 0) / 100
    if a <= 0:
        return img
    H, W = img.shape[:2]
    sx, sy = _SRC[int(p.get('sun_pos', 0)) % len(_SRC)]
    # tính ở ảnh nhỏ rồi phóng lên (ánh sáng mượt, nhanh)
    s = min(1.0, 900 / max(H, W))
    h, w = max(8, round(H * s)), max(8, round(W * s))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    D = math.hypot(w, h)
    dx, dy = xx - sx * w, yy - sy * h
    d = np.sqrt(dx * dx + dy * dy) / D
    th = np.arctan2(dy, dx)
    glow = np.exp(-(d / 0.42) ** 2)
    # tia nắng: dải sáng theo góc, mờ dần theo khoảng cách (cố định, không ngẫu nhiên mỗi lần vẽ)
    rng = np.random.default_rng(7)
    ray = np.zeros_like(th)
    for k, amp in ((7, 1.0), (13, 0.55), (23, 0.3)):
        ray += amp * np.cos(th * k + rng.uniform(0, 6.28))
    ray = (np.clip(ray / 1.85, 0, 1) ** 1.6) * np.exp(-d / 0.5) * smooth(d, 0.02, 0.3)
    ray = cv2.GaussianBlur(ray.astype(np.float32), (0, 0), max(1.0, max(h, w) / 300))   # tia mềm như qua sương
    L = (glow * 0.75 + ray * 0.32)
    L = cv2.resize((L * a).astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    gl = cv2.resize((glow * a).astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
    warm = np.array([1.0, 0.80, 0.52], np.float32)
    hue = _hue(40).astype(np.float32)

    def px(x, Lv, gv):
        x = np.clip(x, 0, 1)
        light = Lv[..., None] * warm
        out = 1 - (1 - x) * (1 - light * 0.85)                 # hòa sáng (screen)
        # sương nắng: giảm tương phản nhẹ gần nguồn sáng, ám ấm vùng sáng của cả ảnh
        g = gv[..., None]
        out = out * (1 - 0.18 * g) + warm * 0.18 * g
        y = _Y(out)
        out = out + (np.clip((y - 0.4) / 0.6, 0, 1) * np.float32(0.04 * a)) * hue
        return np.clip(out, 0, 1).astype(np.float32)
    return par(px, img, L, gl)


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
