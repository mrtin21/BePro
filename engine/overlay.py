"""Chèn lên video timelapse (BeWe): logo PNG và thông số máy ảnh + ống kính đọc từ EXIF từng ảnh."""
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import imageio, watermark

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_B = os.path.join(APP_DIR, 'assets', 'fonts', 'Montserrat-SemiBold.otf')
FONT_R = os.path.join(APP_DIR, 'assets', 'fonts', 'Montserrat-Regular.otf')
POSITIONS = ['Góc dưới phải', 'Góc dưới trái', 'Góc trên phải', 'Góc trên trái', 'Giữa dưới', 'Giữa trên']
_ANCH = [(1, 1), (0, 1), (1, 0), (0, 0), (.5, 1), (.5, 0)]
_cache = {}


def _font(path, px):
    try:
        return ImageFont.truetype(path, px)
    except Exception:
        return watermark._font(px)


def info_lines(path):
    """2 dòng: máy + ống kính; tiêu cự · khẩu · tốc · ISO. Không có EXIF -> []."""
    try:
        _, d = imageio.shot_info(path)
    except Exception:
        d = {}
    if not d:
        return []
    l1 = ' · '.join(x for x in (d.get('camera'), d.get('lens') if d.get('lens') not in (d.get('camera') or '') else '') if x)
    p = []
    if d.get('focal'):
        p.append(f"{d['focal']:g} mm")
    if d.get('aperture'):
        p.append(f"f/{d['aperture']:.1f}".replace('.0', ''))
    t = d.get('shutter')
    if t:
        p.append(f'1/{round(1 / t)} s' if t < 0.5 else f'{t:g} s')
    if d.get('iso'):
        p.append(f"ISO {d['iso']}")
    return [x for x in (l1, '  ·  '.join(p)) if x]


def _text_layer(lines, px, right, center=False):
    key = ('t', tuple(lines), px, right, center)
    if key in _cache:
        return _cache[key]
    fb, fr = _font(FONT_B, px), _font(FONT_R, int(px * 0.86))
    fonts = [fb] + [fr] * (len(lines) - 1)
    boxes = [f.getbbox(s) for f, s in zip(fonts, lines)]
    gap = int(px * 0.35)
    w = max(b[2] - b[0] for b in boxes)
    h = sum(b[3] - b[1] for b in boxes) + gap * (len(lines) - 1)
    pad = max(4, px // 2)
    im = Image.new('RGBA', (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    y = pad
    for f, s, b in zip(fonts, lines, boxes):
        x = pad + ((w - (b[2] - b[0])) if right else (w - (b[2] - b[0])) // 2 if center else 0) - b[0]
        ds.text((x, y - b[1]), s, font=f, fill=(0, 0, 0, 170))
        d.text((x, y - b[1]), s, font=f, fill=(255, 255, 255, 240))
        y += b[3] - b[1] + gap
    a = np.asarray(sh).astype(np.float32)
    a[..., 3] = cv2.GaussianBlur(a[..., 3], (0, 0), max(1.5, px / 8))
    base = a / 255.0
    top = np.asarray(im).astype(np.float32) / 255.0
    al = top[..., 3:4] + base[..., 3:4] * (1 - top[..., 3:4])
    rgb = (top[..., :3] * top[..., 3:4] + base[..., :3] * base[..., 3:4] * (1 - top[..., 3:4])) / np.maximum(al, 1e-6)
    out = np.concatenate([rgb, al], 2)
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = out
    return out


def _logo_layer(path, w):
    key = ('l', path, w)
    if key not in _cache:
        lg = watermark._logo(path)
        s = w / lg.shape[1]
        _cache[key] = cv2.resize(lg, (w, max(2, int(lg.shape[0] * s))),
                                 interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    return _cache[key]


def _place(W, H, layer, pos, margin):
    lh, lw = layer.shape[:2]
    ax, ay = _ANCH[pos % len(_ANCH)]
    return int(margin + (W - 2 * margin - lw) * ax), int(margin + (H - 2 * margin - lh) * ay)


def _blend(out, layer, x, y, opacity):
    H, W = out.shape[:2]
    lh, lw = layer.shape[:2]
    x, y = max(0, min(W - lw, x)), max(0, min(H - lh, y))
    a = layer[..., 3:4] * opacity
    roi = out[y:y + lh, x:x + lw].astype(np.float32) / 255.0
    out[y:y + lh, x:x + lw] = ((roi * (1 - a) + layer[..., :3] * a) * 255 + 0.5).astype(np.uint8)


def _fit(layer, maxw, maxh):
    lh, lw = layer.shape[:2]
    s = min(1.0, maxw / lw, maxh / lh)
    if s < 1:
        layer = cv2.resize(layer, (max(2, int(lw * s)), max(2, int(lh * s))), interpolation=cv2.INTER_AREA)
    return layer


def apply(u8, opt, path):
    """u8: khung video RGB uint8. opt: logo, logo_pos, logo_size (% cạnh ngắn), logo_op (0..100),
    info (bool), info_text (chữ khách đã duyệt/sửa; None = tự đọc từng ảnh), info_pos, info_size (%), info_op.
    Logo và thông số cùng ở dưới (hoặc cùng ở trên) mà chạm nhau: đặt CẠNH NHAU theo hàng ngang, logo phía góc,
    chữ phía trong; không đủ chỗ (khung dọc hẹp) thì thu nhỏ chữ cho vừa."""
    H, W = u8.shape[:2]
    short = min(W, H)
    margin = int(short * 0.04)
    gap = int(short * 0.02)
    out = u8.copy()
    T = L = None
    if opt.get('info'):
        lines = opt.get('info_text')
        lines = [x for x in lines if x.strip()] if lines is not None else info_lines(path)
        if lines:
            ip = opt.get('info_pos', 1)
            ax = _ANCH[ip % len(_ANCH)][0]
            px = max(10, int(short * 0.024 * opt.get('info_size', 100) / 100))
            T = _fit(_text_layer(lines, px, ax == 1, ax == .5), W - 2 * margin, H * 0.4)
    logo = opt.get('logo')
    if logo and os.path.exists(logo):
        try:
            L = _fit(_logo_layer(logo, max(16, int(short * opt.get('logo_size', 18) / 100))), W - 2 * margin, H * 0.4)
        except Exception:
            L = None
    lp, ip = opt.get('logo_pos', 0), opt.get('info_pos', 1)
    t_op, l_op = opt.get('info_op', 100) / 100, opt.get('logo_op', 100) / 100
    if T is not None and L is not None:
        tx, ty = _place(W, H, T, ip, margin)
        lx, ly = _place(W, H, L, lp, margin)
        th, tw = T.shape[:2]
        lh, lw = L.shape[:2]
        hit = lx < tx + tw + gap and tx < lx + lw + gap and ly < ty + th + gap and ty < ly + lh + gap
        lay_ = _ANCH[lp % len(_ANCH)][1]
        if hit and lay_ == _ANCH[ip % len(_ANCH)][1]:
            # cùng hàng: xếp cạnh nhau. Thu chữ nếu không đủ bề ngang
            room = W - 2 * margin - lw - gap
            if tw > room and room > 20:
                T = _fit(T, room, H)
                th, tw = T.shape[:2]
            lax = _ANCH[lp % len(_ANCH)][0]
            total = lw + gap + tw
            if lax == 1:                                  # logo góc phải, chữ bên trái logo
                lx = W - margin - lw
                tx = lx - gap - tw
            elif lax == 0:                                # logo góc trái, chữ bên phải logo
                lx = margin
                tx = lx + lw + gap
            else:                                         # giữa: cụm chữ + logo ở giữa
                tx = (W - total) // 2
                lx = tx + tw + gap
            if lay_ >= .5:                                # canh đáy chung
                base = H - margin
                ly, ty = base - lh, base - th
            else:                                         # canh đỉnh chung
                ly = ty = margin
        elif hit:                                         # khác hàng mà vẫn chạm (ảnh thấp): đẩy logo ra khỏi chữ
            ly = ty - gap - lh if lay_ >= .5 else ty + th + gap
        _blend(out, T, tx, ty, t_op)
        _blend(out, L, lx, ly, l_op)
    elif T is not None:
        _blend(out, T, *_place(W, H, T, ip, margin), t_op)
    elif L is not None:
        _blend(out, L, *_place(W, H, L, lp, margin), l_op)
    return out


def apply_float(img, opt, path):
    """Như apply nhưng cho ảnh 0..1 (dùng cho ảnh xem trước)."""
    u8 = (np.clip(img[..., :3], 0, 1) * 255 + 0.5).astype(np.uint8)
    return apply(u8, opt, path).astype(np.float32) / 255.0
