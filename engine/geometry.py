"""Cắt ảnh, đổi tỉ lệ, xoay thẳng, lật. Áp sau cùng (sau mọi bước retouch), không phá hủy.

Khung cắt lưu theo phần nghìn của ảnh ĐÃ xoay: crop_x, crop_y, crop_w, crop_h (0..1000).
Khi chọn tỉ lệ cố định mà khung lệch tỉ lệ (vd. áp cho cả loạt ảnh), khung tự co về đúng tỉ lệ, giữ tâm.
"""
import math

import cv2
import numpy as np

RATIOS = [('Gốc / tự do', None), ('1:1 vuông', 1.0), ('4:5 dọc (Instagram)', 4 / 5), ('5:4 ngang', 5 / 4),
          ('2:3 dọc', 2 / 3), ('3:2 ngang', 3 / 2), ('3:4 dọc', 3 / 4), ('4:3 ngang', 4 / 3),
          ('9:16 dọc (Story/TikTok)', 9 / 16), ('16:9 ngang', 16 / 9)]
RATIO_NAMES = [n for n, _ in RATIOS]
GRIDS = ['Không lưới', 'Một phần ba', 'Đường chéo', 'Tỉ lệ vàng', 'Lưới 4×4']
CROP_KEYS = ('crop_x', 'crop_y', 'crop_w', 'crop_h')


def ratio_value(p):
    i = int(p.get('crop_ratio', 0))
    return RATIOS[i][1] if 0 <= i < len(RATIOS) else None


def is_identity(p):
    return (not p.get('rotate') and not p.get('flip_h') and ratio_value(p) is None
            and (p.get('crop_x', 0), p.get('crop_y', 0), p.get('crop_w', 1000), p.get('crop_h', 1000)) == (0, 0, 1000, 1000))


def fit_rect(rect, ratio, W, H):
    """rect=(x,y,w,h) theo phần 0..1. Trả khung lớn nhất đúng tỉ lệ (theo pixel) nằm trong rect, giữ tâm."""
    x, y, w, h = rect
    if ratio is None:
        return rect
    pw, ph = w * W, h * H
    if pw / max(ph, 1e-6) > ratio:
        nw = ph * ratio / W
        return (x + (w - nw) / 2, y, nw, h)
    nh = pw / ratio / H
    return (x, y + (h - nh) / 2, w, nh)


def rect_of(p, W, H):
    x = min(max(p.get('crop_x', 0) / 1000, 0.0), 0.95)
    y = min(max(p.get('crop_y', 0) / 1000, 0.0), 0.95)
    # khung hỏng (preset / file cài đặt lỗi) vẫn ra ảnh hợp lệ: tối thiểu 5% cạnh, không tràn mép
    w = min(max(p.get('crop_w', 1000) / 1000, 0.05), 1 - x)
    h = min(max(p.get('crop_h', 1000) / 1000, 0.05), 1 - y)
    r = (x, y, w, h)
    rv = ratio_value(p)
    if rv is not None:
        pr = r[2] * W / max(r[3] * H, 1e-6)
        if abs(pr / rv - 1) > 0.01:
            r = fit_rect(r, rv, W, H)
    return r


def rotate(img, deg):
    """Xoay quanh tâm và phóng vừa đủ để không lộ góc đen (giữ nguyên kích thước khung)."""
    if abs(deg) < 1e-3:
        return img
    h, w = img.shape[:2]
    a = math.radians(abs(deg))
    s = max((w * math.cos(a) + h * math.sin(a)) / w, (w * math.sin(a) + h * math.cos(a)) / h)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), -deg, s)
    out = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    return np.clip(out, 0, 1)     # nội suy cubic có thể vượt 0..1 ở mép tương phản mạnh


def straighten(img, p):
    """Xoay + lật (chưa cắt) — dùng cho màn hình chỉnh khung cắt."""
    out = img
    if p.get('flip_h'):
        out = np.ascontiguousarray(out[:, ::-1])
    deg = p.get('rotate', 0) / 10.0
    return rotate(out, deg)


def apply(img, p):
    if is_identity(p):
        return img
    out = straighten(img, p)
    H, W = out.shape[:2]
    x, y, w, h = rect_of(p, W, H)
    x0, y0 = int(round(x * W)), int(round(y * H))
    x1, y1 = int(round((x + w) * W)), int(round((y + h) * H))
    x0, y0 = max(0, min(W - 2, x0)), max(0, min(H - 2, y0))
    x1, y1 = max(x0 + 2, min(W, x1)), max(y0 + 2, min(H, y1))
    return np.ascontiguousarray(out[y0:y1, x0:x1])
