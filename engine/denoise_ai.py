"""Khử nhiễu AI + tái tạo chi tiết (chạy cục bộ, không gửi ảnh đi đâu).

Mô hình: SCUNet "color real psnr" (Kai Zhang và cộng sự, ETH Zürich; Apache-2.0,
github.com/cszn/SCUNet). Huấn luyện cho nhiễu ảnh thật (ISO cao, nén JPEG), chuyển sang ONNX ô 384x384.

- Ảnh được chia ô 384 (chồng mép 32 px, hoà mép mềm) để chạy được ảnh 33–61MP trên card 8 GB.
- Kết quả khử nhiễu của mỗi ảnh được nhớ lại: kéo thanh "Khử nhiễu AI" chỉ trộn lại, không chạy mô hình lại.
- "Tái tạo chi tiết": làm nét chi tiết nhỏ trên ảnh đã sạch, bỏ qua dao động rất nhỏ để không làm hạt quay lại.
"""
import os
import threading

import cv2
import numpy as np

from .ai import MODEL_DIR, _session

MODEL = 'scunet-color-real-384.onnx'
TILE, OV = 384, 32

_sess = None
_sess_lock = threading.Lock()     # mở mô hình một lần
_run_lock = threading.Lock()      # DirectML không cho 2 luồng chạy cùng lúc trên một phiên; khoá theo từng ô
_cache = {}                       # id(ảnh) -> (ảnh, ảnh đã khử nhiễu); giữ tham chiếu ảnh để id không bị dùng lại
_mix = {}                         # (id(ảnh), mức, chi tiết) -> ảnh đã trộn (giữ id ổn định cho bộ nhớ bước da)
_cache_lock = threading.Lock()


def available():
    return os.path.exists(os.path.join(MODEL_DIR, MODEL))


def device():
    s = _get()
    return 'CPU' if s.get_providers()[0].startswith('CPU') else 'GPU'


def _get():
    global _sess
    with _sess_lock:
        if _sess is None:
            _sess = _session(MODEL)
        return _sess


def estimate_seconds(shape):
    """Ước lượng thời gian khử nhiễu cả ảnh (để báo cho người dùng)."""
    n = -(-shape[0] // (TILE - 2 * OV)) * -(-shape[1] // (TILE - 2 * OV))
    return n * (0.33 if device() == 'GPU' else 4.0)


def _window():
    r = np.minimum(np.arange(TILE) + 1, TILE - np.arange(TILE)).astype(np.float32)
    r = np.clip(r / OV, 0, 1)
    return np.outer(r, r)[..., None]


def denoise(img, progress=None):
    """img: RGB float32 0..1. Trả về ảnh đã khử nhiễu hoàn toàn (cùng cỡ)."""
    s = _get()
    H, W = img.shape[:2]
    step = TILE - 2 * OV
    win = _window()
    out = np.zeros((H, W, 3), np.float32)
    wsum = np.zeros((H, W, 1), np.float32)
    src = np.clip(img, 0, 1).astype(np.float32)
    ys = list(range(0, H, step))
    xs = list(range(0, W, step))
    total, k = len(ys) * len(xs), 0
    for y in ys:
        for x in xs:
            yy, xx = y - OV, x - OV
            y0, x0 = max(0, yy), max(0, xx)
            y1, x1 = min(H, yy + TILE), min(W, xx + TILE)
            t = src[y0:y1, x0:x1]
            ph, pw = TILE - t.shape[0], TILE - t.shape[1]
            if ph or pw:                         # mép ảnh: phản chiếu cho đủ ô (ô nhỏ hơn mép phản chiếu thì lặp mép)
                mode = cv2.BORDER_REFLECT_101 if ph < t.shape[0] and pw < t.shape[1] else cv2.BORDER_REPLICATE
                t = cv2.copyMakeBorder(t, y0 - yy, ph - (y0 - yy), x0 - xx, pw - (x0 - xx), mode)
            inp = np.ascontiguousarray(t.transpose(2, 0, 1)[None])
            with _run_lock:
                o = s.run(None, {'x': inp})[0][0].transpose(1, 2, 0)
            oy, ox = y0 - yy, x0 - xx
            w = win[oy:oy + y1 - y0, ox:ox + x1 - x0]
            out[y0:y1, x0:x1] += o[oy:oy + y1 - y0, ox:ox + x1 - x0] * w
            wsum[y0:y1, x0:x1] += w
            k += 1
            if progress is not None:
                progress(k, total)
    out /= np.maximum(wsum, 1e-6)
    return np.clip(out, 0, 1)


def _details(img, amt):
    """Làm nét chi tiết nhỏ trên ảnh đã sạch; bỏ qua dao động dưới ngưỡng để hạt không quay lại."""
    if amt <= 0:
        return img
    Y = img @ np.array([0.299, 0.587, 0.114], np.float32)
    hp = Y - cv2.GaussianBlur(Y, (0, 0), 1.0)
    th = 0.006
    hp = np.sign(hp) * np.maximum(np.abs(hp) - th, 0)
    hp = np.clip(hp, -0.08, 0.08)
    return np.clip(img + (amt * 1.6) * hp[..., None], 0, 1)


def apply(img, p, progress=None, keep=True):
    """Bước đầu tiên của dựng ảnh. p['ai_nr'] 0..100 (mức khử nhiễu), p['ai_detail'] 0..100.
    Trả về chính img nếu không bật. keep=False (xuất ảnh): không nhớ kết quả, trả RAM ngay."""
    nr, dt = int(p.get('ai_nr', 0) or 0), int(p.get('ai_detail', 0) or 0)
    if nr <= 0 and dt <= 0:
        return img
    if not available():
        return img
    if not keep:
        den = denoise(img, progress) if nr > 0 else img
        out = img + (den - img) * (nr / 100) if nr > 0 else img
        return _details(np.asarray(out, np.float32), dt / 100).astype(np.float32)
    mk = (id(img), img.shape, nr, dt)
    with _cache_lock:
        m = _mix.get(mk)
        if m is not None and m[0] is img:
            return m[1]
        c = _cache.get(id(img))
    if c is None or c[0] is not img:
        den = denoise(img, progress) if nr > 0 else img
        if nr > 0:
            with _cache_lock:
                if len(_cache) >= 4:             # chỉ nhớ vài ảnh gần nhất (xem trước, xem nhanh, ảnh nét)
                    _cache.pop(next(iter(_cache)))
                _cache[id(img)] = (img, den)
    else:
        den = c[1]
    a = nr / 100
    out = img + (den - img) * a if nr > 0 else img
    out = _details(np.asarray(out, np.float32), dt / 100).astype(np.float32)
    with _cache_lock:
        for k in [k for k in _mix if k[0] == id(img)]:
            _mix.pop(k)
        if len(_mix) >= 6:
            _mix.pop(next(iter(_mix)))
        _mix[mk] = (img, out)
    return out


def is_cached(img):
    with _cache_lock:
        c = _cache.get(id(img))
    return c is not None and c[0] is img


def forget(img):
    """Ảnh không dùng nữa (đổi ảnh khác / bỏ ảnh nét): trả RAM."""
    with _cache_lock:
        _cache.pop(id(img), None)
        for k in [k for k in _mix if k[0] == id(img)]:
            _mix.pop(k)
