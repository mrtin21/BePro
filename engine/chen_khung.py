"""Chèn khung giữa hai ảnh (BeWe, tuỳ chọn thử nghiệm): mô hình RIFE 4.9 (Huang và cộng sự, Practical-RIFE,
giấy phép MIT; bản ONNX của yuvraj108c). Chạy trên card qua DirectML (RTX 3070: ~90 ms một khung 1080p, kết quả
giống hệt CPU), không có card thì CPU (~2 giây một khung).

Ảnh chụp liên tục cách nhau xa (cánh chim đập khác hẳn) thì khung chèn có thể nhoè ở cánh: vì vậy là tuỳ chọn."""
import os
import threading

import cv2
import numpy as np

from .ai import MODEL_DIR

MODEL = os.path.join(MODEL_DIR, 'rife49.onnx')
MAX_W = 1920                     # khung 4K: tính ở 1920 rồi phóng (nhanh gấp 4, khung chèn chỉ hiện 1/24 giây)
_sess = None
_lock = threading.RLock()          # middle() giữ khoá rồi gọi _session(): phải khoá lặp được


def available():
    return os.path.exists(MODEL)


def _session():
    global _sess
    with _lock:
        if _sess is None:
            import onnxruntime as ort
            from . import he_may
            so = ort.SessionOptions()
            so.log_severity_level = 3
            try:
                _sess = ort.InferenceSession(MODEL, so, providers=he_may.providers())
            except Exception:
                _sess = ort.InferenceSession(MODEL, so, providers=['CPUExecutionProvider'])
    return _sess


def on_gpu():
    return not _session().get_providers()[0].startswith('CPU')


def _prep(a, H, W):
    p = np.pad(a, ((0, H - a.shape[0]), (0, W - a.shape[1]), (0, 0)), mode='edge')
    return np.ascontiguousarray(p.transpose(2, 0, 1)[None].astype(np.float32) / 255)


def middle(a, b, t=0.5):
    """a, b: khung uint8 RGB cùng cỡ -> khung chèn ở thời điểm t (0..1), uint8 cùng cỡ."""
    h, w = a.shape[:2]
    if w > MAX_W:
        s = MAX_W / w
        sa = cv2.resize(a, (MAX_W, int(round(h * s))), interpolation=cv2.INTER_AREA)
        sb = cv2.resize(b, (MAX_W, int(round(h * s))), interpolation=cv2.INTER_AREA)
        m = middle(sa, sb, t)
        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LANCZOS4)
        bl = cv2.GaussianBlur(m, (5, 5), 0)
        return cv2.addWeighted(m, 1.3, bl, -0.3, 0)
    H, W = -(-h // 32) * 32, -(-w // 32) * 32
    with _lock:                                   # DirectML: một lượt chạy một lúc
        o = _session().run(None, {'img0': _prep(a, H, W), 'img1': _prep(b, H, W),
                                  'timestep': np.array([t], np.float32)})[0]
    return (np.clip(o[0, :3, :h, :w].transpose(1, 2, 0), 0, 1) * 255 + 0.5).astype(np.uint8)
