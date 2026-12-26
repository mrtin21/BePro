"""BeWe: BỘ NHỚ NẠP ẢNH giữa các lần mở (history / proxy).

Mỗi thư mục ảnh một file nhớ trong %LOCALAPPDATA%\\BePro\\bewe_nho (Mac: ~/Library/Application Support/BePro/...),
KHÔNG ghi gì cạnh ảnh gốc. Nhớ theo từng ảnh: giờ chụp, tiêu cự, độ nét, khung con vật, kết quả tìm mắt chim, ảnh
nhỏ cho danh sách; ảnh xem trước 1400 điểm ảnh lưu thành file proxy JPG. Ảnh nhận ra bằng dung lượng + giờ sửa file:
ảnh bị sửa / thay thì dò lại, ảnh không đổi lấy kết quả cũ ngay.

Thư mục 2.000 ảnh: lần đầu vài phút, lần sau mở lại vài giây.
"""
import hashlib
import os
import pickle
import threading

import numpy as np

from .he_may import data_dir

VER = 1                    # đổi cách đo / mô hình thì tăng số này: nhớ cũ bỏ đi, đo lại
MISSING = object()
ROOT = data_dir('bewe_nho')
_lock = threading.RLock()
_db = {}                   # thư mục -> {'ver', 'files': {tên ảnh: {'sig': ..., khoá: giá trị}}}
_dirty = set()
_sigs = {}                 # đường dẫn -> dấu (dung lượng, giờ sửa) đã đọc trong lần chạy này


def _key(d):
    return hashlib.md5(os.path.normcase(os.path.abspath(d)).encode('utf-8')).hexdigest()[:16]


def _file(d):
    return os.path.join(ROOT, _key(d) + '.pkl')


def proxy_dir(d):
    return os.path.join(ROOT, _key(d))


def _sig(path):
    s = _sigs.get(path)
    if s is None:
        try:
            st = os.stat(path)
            s = (st.st_size, int(st.st_mtime))
        except OSError:
            s = (0, 0)
        _sigs[path] = s
    return s


def _folder(d):
    with _lock:
        db = _db.get(d)
        if db is None:
            try:
                with open(_file(d), 'rb') as fi:
                    db = pickle.load(fi)
                if db.get('ver') != VER:
                    db = None
            except Exception:
                db = None
            db = db or {'ver': VER, 'files': {}}
            _db[d] = db
        return db


def _rec(path, make=False):
    d, n = os.path.split(path)
    files = _folder(d)['files']
    r = files.get(n)
    sig = _sig(path)
    if r is not None and r.get('sig') != sig:        # ảnh đã đổi: bỏ hết kết quả cũ của ảnh này
        r = None
        files.pop(n, None)
    if r is None and make:
        r = files[n] = {'sig': sig}
    return r


def get(path, key, default=MISSING):
    with _lock:
        r = _rec(path)
        return default if r is None else r.get(key, default)


def put(path, key, value):
    with _lock:
        _rec(path, make=True)[key] = value
        _dirty.add(os.path.dirname(path))


def save():
    """Ghi các thư mục có kết quả mới (ghi file tạm rồi đổi tên: tắt máy giữa chừng không hỏng file nhớ)."""
    with _lock:
        todo = [(d, pickle.dumps(_db[d], protocol=pickle.HIGHEST_PROTOCOL)) for d in _dirty if d in _db]
        _dirty.clear()
    for d, blob in todo:
        try:
            os.makedirs(ROOT, exist_ok=True)
            tmp = _file(d) + '.tmp'
            with open(tmp, 'wb') as fo:
                fo.write(blob)
            os.replace(tmp, _file(d))
        except Exception:
            pass


# ---------- proxy: ảnh xem trước 1400 điểm ảnh lưu thành JPG trên ổ máy ----------
def proxy_get(path, side):
    p = get(path, ('proxy', side), None)
    if not p:
        return None
    try:
        import cv2
        a = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        return None if a is None else np.ascontiguousarray(a[..., ::-1])
    except Exception:
        return None


def proxy_put(path, side, rgb_u8):
    try:
        import cv2
        d = proxy_dir(os.path.dirname(path))
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f'{os.path.splitext(os.path.basename(path))[0]}_{side}.jpg')
        ok, buf = cv2.imencode('.jpg', np.ascontiguousarray(rgb_u8[..., ::-1]), [cv2.IMWRITE_JPEG_QUALITY, 93])
        if ok:
            buf.tofile(p)
            put(path, ('proxy', side), p)
    except Exception:
        pass


def size_mb():
    """Dung lượng bộ nhớ đang chiếm (MB)."""
    tot = 0
    for r, _, fs in os.walk(ROOT):
        for f in fs:
            try:
                tot += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return tot / 1e6


def clear():
    """Xoá toàn bộ bộ nhớ nạp ảnh (chỉ trong thư mục bewe_nho của BePro)."""
    import shutil
    with _lock:
        _db.clear()
        _dirty.clear()
        _sigs.clear()
    if os.path.basename(ROOT) == 'bewe_nho' and os.path.isdir(ROOT):
        shutil.rmtree(ROOT, ignore_errors=True)
