"""Nhận diện con vật trong ảnh (BeWe): D-FINE-M (Apache-2.0, COCO) chạy ONNX trên CPU.
Trả khung con vật từng ảnh để dò mắt chỉ tìm TRONG con vật, không trượt sang dây, lá, nền."""
import json
import os

import cv2
import numpy as np

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(APP_DIR, 'models', 'dfine_m_obj2coco.onnx')
# lớp con vật trong COCO: chim, mèo, chó, ngựa, cừu, bò, voi, gấu, ngựa vằn, hươu cao cổ
ANIMALS = (14, 15, 16, 17, 18, 19, 20, 21, 22, 23)
_sess = None


def par():
    """Số ảnh nhận diện song song: một phiên ONNX gọi từ nhiều luồng cùng lúc (an toàn), mỗi lượt ~8 luồng CPU
    (đo trên máy 24 nhân: 8 luồng nhanh nhất; 3 lượt song song 145 ms/ảnh so với 190 ms chạy một lượt)."""
    from . import perf
    c = os.cpu_count() or 4
    return 1 if perf.LOW else int(np.clip(c // 8, 1, 3))


def available():
    return os.path.exists(MODEL)


def _session():
    global _sess
    if _sess is None:
        import onnxruntime as ort
        ort.set_default_logger_severity(3)            # bỏ cảnh báo kỹ thuật của CUDA trong cửa sổ lệnh
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(np.clip(((os.cpu_count() or 4) - 2) // par(), 2, 8))
        so.log_severity_level = 3
        # DirectML cho kết quả sai với mô hình này (đã thử lại ORT 1.24: lệch logits ~4) -> CUDA nếu có, không thì CPU
        _sess = ort.InferenceSession(MODEL, so, providers=_providers())
    return _sess


def _cuda_dlls():
    """Gói NVIDIA (onnxruntime-gpu + nvidia-cudnn/cublas): thêm thư mục DLL CUDA để ONNX tìm thấy."""
    import glob
    import site
    try:
        roots = site.getsitepackages() + [os.path.join(APP_DIR, 'cuda')]
    except Exception:
        roots = [os.path.join(APP_DIR, 'cuda')]
    for sp in roots:
        for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')) + glob.glob(os.path.join(sp, 'bin')):
            try:
                os.add_dll_directory(b)
                os.environ['PATH'] = b + os.pathsep + os.environ.get('PATH', '')
            except Exception:
                pass


def _providers():
    """CUDA (card NVIDIA, bản có gói onnxruntime-gpu) nếu có, không thì CPU. DirectML bị loại vì cho kết quả sai.
    Đo trên RTX 3070: CUDA 23 ms/ảnh, CPU 24 nhân 145 ms/ảnh, khung con vật giống nhau (lệch 0,02 điểm ảnh)."""
    try:
        import onnxruntime as ort
        if 'CUDAExecutionProvider' in ort.get_available_providers() and not os.environ.get('BEPRO_CPU'):
            if os.name == 'nt':
                _cuda_dlls()
            return ['CUDAExecutionProvider', 'CPUExecutionProvider']
    except Exception:
        pass
    return ['CPUExecutionProvider']


def on_gpu():
    return _session().get_providers()[0] == 'CUDAExecutionProvider'


def par_gpu():
    return 1 if on_gpu() else par()


def detect(img):
    """img: RGB (uint8 hoặc 0..1). Trả mảng (k, 6): điểm, lớp, x, y, w, h (điểm ảnh của img), các con vật > 0.2."""
    H, W = img.shape[:2]
    a = img if img.dtype == np.uint8 else (np.clip(img, 0, 1) * 255).astype(np.uint8)
    x = cv2.resize(a[..., :3], (640, 640), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    x = x.transpose(2, 0, 1)[None] / 255.0
    lo, bx = _session().run(None, {'pixel_values': x})
    p = 1 / (1 + np.exp(-lo[0]))
    pa = p[:, ANIMALS]
    sc = pa.max(1)
    cl = np.array(ANIMALS)[pa.argmax(1)]
    keep = np.where(sc > 0.2)[0]
    out = []
    for k in keep[np.argsort(-sc[keep])][:10]:
        cx, cy, w, h = bx[0][k]
        out.append((float(sc[k]), int(cl[k]), (cx - w / 2) * W, (cy - h / 2) * H, w * W, h * H))
    return np.array(out, np.float64).reshape(-1, 6)


def boxes(small, start=None, progress=None, cancel=None, cache=None, keys=None, pins=None):
    """Khung con vật CHÍNH trên từng ảnh: bám theo con gần khung ảnh trước (cùng loài), ảnh không thấy thì nội suy.
    start: (chỉ số, (x, y)) điểm mắt khách chấm -> chọn đúng con có chứa điểm đó (khi có nhiều con).
    pins: {chỉ số: (x, y)} mọi điểm mắt khách chấm: tới ảnh đó thì ép chọn con chứa điểm chấm (sửa khi máy bám
    nhầm bóng con chim dưới nước, con khác bay ngang…).
    Trả (mảng (n, 4) x, y, w, h; danh sách ảnh có thấy con vật thật)."""
    from . import bo_nho
    n = len(small)
    dets = [None] * n
    todo = []
    W0 = small[0].shape[1] if n else 0
    for i in range(n):
        k = keys[i] if keys else None
        if cache is not None and k in cache:
            dets[i] = cache[k]
        elif k is not None and isinstance(k, str):
            d = bo_nho.get(k, ('det', W0))          # nhận diện lần trước, cùng cỡ ảnh nhỏ
            if d is bo_nho.MISSING:
                todo.append(i)
            else:
                dets[i] = d
                if cache is not None:
                    cache[k] = d
        else:
            todo.append(i)
    done = [n - len(todo)]

    def one(i):
        if cancel and cancel():
            return
        d = detect(small[i])
        dets[i] = d
        k = keys[i] if keys else None
        if cache is not None and k is not None:
            cache[k] = d
        if isinstance(k, str):
            bo_nho.put(k, ('det', small[i].shape[1]), d)
        done[0] += 1
        if progress:
            progress(done[0] - 1, f'Đang nhận diện con vật {done[0]}/{n}')
    if todo:
        _session()
        np_ = par_gpu()                              # card: một luồng gửi ảnh là đủ
        if np_ > 1 and len(todo) > 2:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(np_) as ex:
                list(ex.map(one, todo))
        else:
            for i in todo:
                one(i)
    if cancel and cancel() or any(d is None for d in dets):
        return None, []
    # chọn con chính ở ảnh bắt đầu
    i0, pt = start if start else (None, None)
    if i0 is None:
        i0 = int(np.argmax([d[0, 0] if len(d) else 0 for d in dets]))
    d0 = dets[i0]
    out = np.full((n, 4), np.nan)
    seen = []
    if not len(d0):
        return out, seen
    if pt is not None:
        j0 = _pick(d0, pt)
    else:
        j0 = _not_reflection(d0)
    cls = int(d0[j0, 1])
    pins = dict(pins or {})
    out[i0] = d0[j0, 2:6]
    if pt is not None and not _near(d0[j0, 2:6], pt):  # điểm chấm không nằm trong con nào máy thấy (bóng nước…)
        out[i0] = _pin_box(pt, d0[j0, 2:6])
    seen.append(i0)
    H, W = small[0].shape[:2]
    for rng in (range(i0 + 1, n), range(i0 - 1, -1, -1)):
        prev = out[i0].copy()
        for i in rng:
            d = dets[i]
            if i in pins and len(d):                 # khách chấm mắt ở ảnh này: lấy đúng con chứa điểm chấm
                px, py = pins[i]
                j = _pick(d, (px, py))
                out[i] = d[j, 2:6] if _near(d[j, 2:6], (px, py)) else _pin_box((px, py), prev)
                prev = out[i].copy()
                seen.append(i)
                continue
            best, bs = None, -1.0
            for r in d:
                if int(r[1]) != cls and r[0] < 0.5:
                    continue
                dc = np.hypot(r[2] + r[4] / 2 - prev[0] - prev[2] / 2, r[3] + r[5] / 2 - prev[1] - prev[3] / 2)
                size = max(prev[2], prev[3], W * 0.05)
                s = r[0] * np.exp(-dc / (size * 2.5))
                if s > bs:
                    best, bs = r, s
            if best is not None and bs > 0.05:
                out[i] = best[2:6]
                prev = out[i].copy()
                seen.append(i)
    # nội suy ảnh không thấy
    idx = np.arange(n)
    ok = ~np.isnan(out[:, 0])
    if ok.sum() >= 1:
        for c in range(4):
            out[:, c] = np.interp(idx, idx[ok], out[ok, c])
    return out, sorted(seen)


def _near(box, pt, pad=0.25):
    """Điểm pt nằm trong khung con vật (nới thêm pad mỗi bên)."""
    x, y, w, h = box
    return x - pad * w <= pt[0] <= x + w * (1 + pad) and y - pad * h <= pt[1] <= y + h * (1 + pad)


def _pin_box(pt, ref):
    """Khách chấm mắt vào chỗ máy không nhận ra con vật (máy chỉ thấy cái bóng dưới nước, con khác…): tin điểm chấm,
    đặt khung con vật quanh điểm đó với cỡ của khung tham chiếu."""
    w, h = max(float(ref[2]), 8.0), max(float(ref[3]), 8.0)
    return np.array([pt[0] - w / 2, pt[1] - h / 2, w, h])


def _pick(d, pt):
    """Con vật chứa điểm pt (nhiều con thì con nhỏ nhất), không có thì con có tâm gần nhất."""
    inside = [j for j in range(len(d)) if d[j, 2] <= pt[0] <= d[j, 2] + d[j, 4] and d[j, 3] <= pt[1] <= d[j, 3] + d[j, 5]]
    if inside:
        return min(inside, key=lambda j: d[j, 4] * d[j, 5])
    return int(np.argmin([np.hypot(d[j, 2] + d[j, 4] / 2 - pt[0], d[j, 3] + d[j, 5] / 2 - pt[1]) for j in range(len(d))]))


def _not_reflection(d):
    """Chọn con chính khi khách chưa chấm: con điểm cao nhất, NHƯNG nếu nó nằm ngay dưới một con khác cùng cỡ
    (thẳng hàng dọc) thì đó là bóng dưới nước -> lấy con ở trên."""
    j = 0
    for _ in range(2):
        x, y, w, h = d[j, 2:6]
        up = [k for k in range(len(d)) if k != j and d[k, 0] >= 0.25 and
              abs((d[k, 2] + d[k, 4] / 2) - (x + w / 2)) < 0.5 * max(w, d[k, 4]) and
              0.6 < d[k, 4] / max(w, 1) < 1.6 and d[k, 3] + d[k, 5] / 2 < y + h / 2 - 0.4 * h]
        if not up:
            break
        j = max(up, key=lambda k: d[k, 0])
    return j


# ---- mắt chim: YOLO11n-pose "eye-pose-v0" (synthet, AGPL-3.0, học trên CUB-200: CHỈ DÙNG PHI THƯƠNG MẠI) ----
EYE_MODEL = os.path.join(APP_DIR, 'models', 'bird_eye_pose_v0.onnx')
_eye_sess = None


def eye_available():
    return os.path.exists(EYE_MODEL)


def _eye_session():
    global _eye_sess
    if _eye_sess is None:
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(np.clip((os.cpu_count() or 4) // 4, 2, 6))   # gọi song song nhiều ảnh
        _eye_sess = ort.InferenceSession(EYE_MODEL, so, providers=['CPUExecutionProvider'])
    return _eye_sess


def bird_eyes(path, box, small_w):
    """Tìm 2 mắt chim trên ẢNH GỐC, cắt quanh khung con vật (box: x,y,w,h theo ảnh nhỏ rộng small_w).
    Trả [(x, y, độ tin), (x, y, độ tin)] theo toạ độ ảnh nhỏ, hoặc [] nếu không đọc được."""
    try:
        im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        im = None
    if im is not None:
        im = im[..., ::-1]
    else:                                           # RAW / HEIC…: đọc qua bộ đọc ảnh của BePro (cạnh dài ~3000)
        try:
            from . import imageio
            a, _ = imageio.load(path, 3000)
            im = (np.clip(a[..., :3], 0, 1) * 255).astype(np.uint8)
        except Exception:
            return []
    H, W = im.shape[:2]
    sc = W / small_w
    x, y, w, h = [v * sc for v in box]
    m = max(w, h) * 1.4
    cx, cy = x + w / 2, y + h / 2
    x0, y0 = int(max(0, cx - m / 2)), int(max(0, cy - m / 2))
    x1, y1 = int(min(W, cx + m / 2)), int(min(H, cy + m / 2))
    c = im[y0:y1, x0:x1]
    ch, cw = c.shape[:2]
    if ch < 8 or cw < 8:
        return []
    r = 640 / max(ch, cw)
    pad = np.full((640, 640, 3), 114, np.uint8)
    rs = cv2.resize(c, (max(1, int(cw * r)), max(1, int(ch * r))), interpolation=cv2.INTER_AREA)
    pad[:rs.shape[0], :rs.shape[1]] = rs
    o = _eye_session().run(None, {'images': pad.astype(np.float32).transpose(2, 0, 1)[None] / 255})[0][0]
    k = int(np.argmax(o[4]))
    conf = float(o[4, k])
    kp = o[5:, k].reshape(-1, 3)
    out = []
    for j in (1, 2):
        ex, ey = (x0 + kp[j, 0] / r) / sc, (y0 + kp[j, 1] / r) / sc
        out.append((float(ex), float(ey), float(min(conf, kp[j, 2]))))
    return out
