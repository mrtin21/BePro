"""BeWe: chia một đống ảnh (vài nghìn tấm, chưa lọc) thành các ĐOẠN CHỤP LIÊN TỤC, mỗi đoạn làm được một video.

Chỉ đọc giờ chụp trong EXIF (không giải mã ảnh) nên 5000 ảnh mất vài chục giây. Hai ảnh liền nhau cách nhau quá
lâu (lâu hơn nhiều lần nhịp chụp bình thường của loạt) thì coi là sang đoạn mới. Đoạn đủ dài mới thành video.
"""
import datetime
import os
import struct

import numpy as np

MIN_FRAMES = 24          # ít nhất 24 ảnh (2 giây video ở 12 ảnh / giây) mới thành một video


def _parse_dt(t, sub):
    try:
        dt = datetime.datetime.strptime(str(t).strip().strip('\0')[:19], '%Y:%m:%d %H:%M:%S')
    except Exception:
        return None
    s = str(sub or '').strip().strip('\0')
    return dt.timestamp() + (float('0.' + s) if s.isdigit() else 0.0)


def _tiff_time(path):
    """RAW kiểu TIFF (ARW, NEF, CR2, DNG, ORF, RW2…): đọc thẳng thẻ DateTimeOriginal + SubSec, không cần thư viện."""
    with open(path, 'rb') as f:
        d = f.read(512 * 1024)
    if d[:2] not in (b'II', b'MM'):
        return None
    e = '<' if d[:2] == b'II' else '>'

    def ifd(off):
        out = {}
        if off <= 0 or off + 2 > len(d):
            return out
        n = struct.unpack(e + 'H', d[off:off + 2])[0]
        for i in range(min(n, 400)):
            p = off + 2 + i * 12
            if p + 12 > len(d):
                break
            t, ty, c, v = struct.unpack(e + 'HHI4s', d[p:p + 12])
            if ty == 2:
                raw = v[:c] if c <= 4 else d[struct.unpack(e + 'I', v)[0]:struct.unpack(e + 'I', v)[0] + c]
                out[t] = raw.split(b'\0')[0].decode('latin-1')
            elif ty == 4:
                out[t] = struct.unpack(e + 'I', v)[0]
        return out
    i0 = ifd(struct.unpack(e + 'I', d[4:8])[0])
    ex = ifd(i0.get(0x8769, 0))
    t = ex.get(0x9003) or i0.get(0x0132)
    return _parse_dt(t, ex.get(0x9291)) if t else None


_FOCAL = {}             # đường dẫn -> tiêu cự (mm) đọc cùng lúc với giờ chụp


def focal(path):
    """Tiêu cự ống kính lúc chụp (mm), None nếu không có. Đổi tiêu cự (zoom) giữa loạt = sang cảnh khác."""
    return _FOCAL.get(path)


def capture_time(path):
    """Giờ chụp (giây, có phần lẻ nếu máy ghi). Không có EXIF thì lấy giờ sửa file. Có trong bộ nhớ thì lấy luôn."""
    from . import bo_nho
    v = bo_nho.get(path, 't')
    if v is not bo_nho.MISSING:
        fl = bo_nho.get(path, 'f', None)
        if fl:
            _FOCAL[path] = fl
        return v
    v = _capture_time(path)
    bo_nho.put(path, 't', v)
    bo_nho.put(path, 'f', _FOCAL.get(path))
    return v


def _capture_time(path):
    try:
        ext = os.path.splitext(path)[1].lower()
        if ext in ('.jpg', '.jpeg', '.heic', '.heif', '.tif', '.tiff', '.png', '.webp'):
            from PIL import Image
            if ext in ('.heic', '.heif'):
                try:
                    from pi_heif import register_heif_opener
                    register_heif_opener()
                except Exception:
                    pass
            with Image.open(path) as im:
                ex = im.getexif()
                sub = ex.get_ifd(0x8769)
                t = sub.get(0x9003) or ex.get(0x0132)
                v = _parse_dt(t, sub.get(0x9291)) if t else None
                try:
                    fl = sub.get(0x920A)
                    if fl:
                        _FOCAL[path] = float(fl)
                except Exception:
                    pass
        else:
            v = _tiff_time(path)
        if v is not None:
            return v
    except Exception:
        pass
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def times(files, progress=None, cancel=None):
    out = []
    for i, f in enumerate(files):
        out.append(capture_time(f))
        if progress and (i % 25 == 0 or i == len(files) - 1):
            progress(i, f'Đang đọc giờ chụp {i + 1}/{len(files)}')
        if cancel and cancel():
            return None
    from . import bo_nho
    bo_nho.save()
    return out


def split(files, ts, min_frames=MIN_FRAMES, gap=None, focals=None):
    """files, ts: cùng độ dài. Trả về danh sách đoạn [(đầu, cuối) chỉ số trong danh sách đã xếp theo giờ chụp]
    và thứ tự xếp. Ngắt đoạn khi khoảng cách giữa 2 ảnh liền nhau > ngưỡng tự tính theo nhịp chụp của cả loạt,
    hoặc khi tiêu cự ống kính đổi (zoom vào / ra giữa chừng là cảnh khác, khoá mắt nối qua sẽ ra khung trống)."""
    n = len(files)
    if n < 2:
        return [], list(range(n))
    order = sorted(range(n), key=lambda i: (ts[i], os.path.basename(files[i]).lower()))
    t = np.array([ts[i] for i in order], np.float64)
    gaps = np.diff(t)
    burst = gaps[(gaps >= 0) & (gaps < 10)]
    typ = float(np.median(burst)) if len(burst) else 1.0
    # nhả nút chụp rồi bấm lại (cách lâu hơn ~10 nhịp chụp) là cảnh mới: 30 ảnh/s -> 0,8 s; 10 ảnh/s -> 1 s
    thr = float(np.clip(10 * typ, 0.8, 30.0))
    if gap:                                                  # người dùng tự đặt thời gian nghỉ
        thr = float(gap)
    fl = [focals[i] if focals else None for i in order]
    zoom_cut = lambda i: (fl[i] and fl[i + 1] and abs(fl[i + 1] - fl[i]) > 0.1 * min(fl[i], fl[i + 1]))
    cuts = [0] + [i + 1 for i, g in enumerate(gaps) if g > thr or zoom_cut(i)] + [n]
    blocks = [(a, b - 1) for a, b in zip(cuts[:-1], cuts[1:]) if b - a >= min_frames]
    return blocks, order


def blocks_of(files, progress=None, cancel=None, min_frames=MIN_FRAMES):
    """Đọc giờ chụp rồi chia đoạn. Trả về danh sách đoạn, mỗi đoạn là danh sách đường dẫn theo thứ tự chụp."""
    ts = times(files, progress, cancel)
    if ts is None:
        return None
    blocks, order = split(files, ts, min_frames, focals=[focal(f) for f in files])
    out = []
    for a, b in blocks:
        fs = [files[order[k]] for k in range(a, b + 1)]
        out.append(dict(files=fs, seconds=float(ts[order[b]] - ts[order[a]])))
    return out


# ---------------- độ nét con vật trong từng ảnh (cảnh báo chuỗi nhiều ảnh out nét) ----------------
BLUR_RATIO = 0.55        # nét dưới 55% mức nét tốt của chính chuỗi đó thì coi là out nét / nhoè


def sharpness(path, side=900):
    """Độ nét của CON VẬT (không đo nền): tìm con vật bằng D-FINE trên ảnh xem trước nhúng trong file, rồi đo độ dốc
    mép mạnh nhất trong khung con vật so với độ tương phản của nó. Mép sắc -> số lớn; out nét / nhoè -> số nhỏ.
    Không thấy con vật -> None. Đã đo lần trước (ảnh không đổi) thì lấy trong bộ nhớ."""
    from . import bo_nho
    v = bo_nho.get(path, 'sharp')
    if v is not bo_nho.MISSING:
        return v
    v = _sharpness(path, side)
    bo_nho.put(path, 'sharp', v)
    return v


def _sharpness(path, side=900):
    import cv2
    from . import imageio, subject
    a = imageio.load_thumb(path, side)
    a = a if a.dtype == np.uint8 else (np.clip(a, 0, 1) * 255).astype(np.uint8)
    d = subject.detect(a) if subject.available() else np.zeros((0, 6))
    H, W = a.shape[:2]
    if len(d):
        _, _, x, y, w, h = d[0]
    else:
        return None
    x0, y0, x1, y1 = int(max(0, x)), int(max(0, y)), int(min(W, x + w)), int(min(H, y + h))
    g = cv2.cvtColor(a[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    if g.size < 64:
        return None
    m = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    rng = float(np.percentile(g, 98) - np.percentile(g, 2)) + 10
    return float(np.percentile(m, 99)) / rng


def blur_count(vals):
    """vals: độ nét từng ảnh của một chuỗi (None = không thấy con vật). Trả (số ảnh out nét, số ảnh không thấy
    con vật, danh sách chỉ số ảnh out nét). So với mức nét tốt của chính chuỗi (bách phân vị 85)."""
    ok = [v for v in vals if v is not None]
    if len(ok) < 3:
        return 0, len(vals) - len(ok), []
    ref = float(np.percentile(ok, 85))
    bad = [i for i, v in enumerate(vals) if v is not None and v < BLUR_RATIO * ref]
    return len(bad), len(vals) - len(ok), bad


def warn_level(n_bad, n_none, n):
    """'' = ổn; 'warn' = nhiều ảnh out nét / mất con vật (từ 20% chuỗi): video có thể không đẹp."""
    return 'warn' if n and (n_bad + n_none) / n >= 0.2 else ''
