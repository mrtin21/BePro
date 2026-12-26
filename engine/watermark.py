"""Chèn watermark: chữ (font có sẵn của Windows) hoặc logo PNG có nền trong. Áp lên ảnh đã cắt, bước cuối cùng."""
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

POSITIONS = ['Góc dưới phải', 'Góc dưới trái', 'Giữa dưới', 'Góc trên phải', 'Góc trên trái', 'Giữa trên',
             'Chính giữa', 'Giữa trái', 'Giữa phải']
# (ngang, dọc): 0 trái/trên, 0.5 giữa, 1 phải/dưới
_ANCH = [(1, 1), (0, 1), (.5, 1), (1, 0), (0, 0), (.5, 0), (.5, .5), (0, .5), (1, .5)]
COLORS = ['Trắng', 'Đen']
from .he_may import font_files   # noqa: E402
FONTS = font_files()

_logo_cache = {}


def active(p):
    return bool(p.get('wm_on')) and bool((p.get('wm_text') or '').strip() or p.get('wm_logo'))


def _font(px):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, px)
    return ImageFont.load_default()


def _text_layer(text, box_w, white):
    """Lớp RGBA chữ, rộng xấp xỉ box_w, có bóng mờ nhẹ cho dễ đọc trên mọi nền."""
    px = 100
    f = _font(px)
    l, t, r, b = f.getbbox(text)
    px = max(8, int(px * box_w / max(r - l, 1)))
    f = _font(px)
    l, t, r, b = f.getbbox(text)
    pad = max(2, px // 6)
    W, H = r - l + pad * 2, b - t + pad * 2
    col = (255, 255, 255) if white else (20, 20, 20)
    sh = (0, 0, 0) if white else (255, 255, 255)
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    off = max(1, px // 30)
    d.text((pad - l + off, pad - t + off), text, font=f, fill=sh + (90,))
    a = np.asarray(im).astype(np.float32)
    a[..., 3] = cv2.GaussianBlur(a[..., 3], (0, 0), max(1.0, px / 25))
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=col + (255,))
    return np.asarray(im).astype(np.float32) / 255.0


def _logo(path):
    if path not in _logo_cache:
        a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        if a is None:
            raise ValueError('không đọc được file logo')
        if a.ndim == 2:
            a = cv2.cvtColor(a, cv2.COLOR_GRAY2BGRA)
        elif a.shape[2] == 3:
            a = cv2.cvtColor(a, cv2.COLOR_BGR2BGRA)
        a = a.astype(np.float32) / (65535.0 if a.dtype == np.uint16 else 255.0)
        _logo_cache.clear()
        _logo_cache[path] = a[..., [2, 1, 0, 3]]
    return _logo_cache[path]


def apply(img, p):
    if not active(p):
        return img
    H, W = img.shape[:2]
    box_w = max(16, int(W * p.get('wm_size', 18) / 100))
    logo = p.get('wm_logo') or ''
    if logo and os.path.exists(logo):
        lg = _logo(logo)
        s = box_w / lg.shape[1]
        layer = cv2.resize(lg, (box_w, max(2, int(lg.shape[0] * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    else:
        layer = _text_layer(p.get('wm_text', '').strip(), box_w, p.get('wm_color', 0) == 0)
    lh, lw = layer.shape[:2]
    if lw > W or lh > H:
        s = min(W / lw, H / lh) * 0.95
        layer = cv2.resize(layer, (max(2, int(lw * s)), max(2, int(lh * s))), interpolation=cv2.INTER_AREA)
        lh, lw = layer.shape[:2]
    m = int(min(W, H) * p.get('wm_margin', 3) / 100)
    ax, ay = _ANCH[int(p.get('wm_pos', 0)) % len(_ANCH)]
    x = int(m + (W - 2 * m - lw) * ax)
    y = int(m + (H - 2 * m - lh) * ay)
    x, y = max(0, min(W - lw, x)), max(0, min(H - lh, y))
    out = img.copy()
    a = layer[..., 3:4] * (p.get('wm_opacity', 70) / 100)
    roi = out[y:y + lh, x:x + lw]
    out[y:y + lh, x:x + lw] = roi * (1 - a) + layer[..., :3] * a
    return out
