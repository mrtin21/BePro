"""Đọc / ghi ảnh: JPEG, PNG, TIFF, RAW. Không bao giờ ghi đè ảnh gốc."""
import io
import os

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps

try:                                   # ảnh HEIC/HEIF của iPhone: pi-heif chỉ giải mã (libheif + libde265, LGPLv3)
    import pi_heif
    pi_heif.register_heif_opener()
    HEIF_EXT = {'.heic', '.heif'}
except Exception:
    HEIF_EXT = set()

RAW_EXT = {'.arw', '.cr2', '.cr3', '.nef', '.nrw', '.dng', '.raf', '.orf', '.rw2', '.pef', '.srw', '.3fr', '.iiq'}
STD_EXT = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp'} | HEIF_EXT
IMG_EXT = STD_EXT | RAW_EXT
OUT_DIR = 'BeSe'

_SRGB = ImageCms.createProfile('sRGB')
_SRGB_BYTES = ImageCms.ImageCmsProfile(_SRGB).tobytes()


def is_image(path):
    return os.path.splitext(path)[1].lower() in IMG_EXT


def _resize_max(rgb, max_side):
    h, w = rgb.shape[:2]
    s = max_side / max(h, w)
    if s >= 1:
        return rgb
    return cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)


def load(path, max_side=None, fast=False):
    """Trả về (ảnh RGB float32 0..1, meta). meta: exif (bytes|None), raw (bool).
    fast=True (ảnh nhỏ dải ảnh): giải nén JPEG ở cỡ nhỏ nhất đủ dùng. Ảnh xem trước / phân tích AI giữ cách đọc
    chuẩn để kết quả nhận mặt, mắt, lọc ảnh y như đã hiệu chỉnh."""
    ext = os.path.splitext(path)[1].lower()
    meta = {'exif': None, 'raw': ext in RAW_EXT}
    if ext in RAW_EXT:
        meta['exif'] = raw_exif(path)
        try:
            rgb = develop_raw(path, max_side)
        except Exception:
            dng = _dng_convert(path)
            if dng:
                rgb = develop_raw(dng, max_side, ref_jpeg_from=path)
                meta['raw_via'] = 'dng'
            else:
                # máy ảnh quá mới so với LibRaw (vd Sony A7 V) và máy chưa cài Adobe DNG Converter:
                # dùng ảnh JPEG lớn nhất nhúng trong RAW
                rgb = _embedded_jpeg(path, max_side)
                meta['raw_fallback'] = True
    else:
        im = Image.open(path)
        exif = im.getexif()
        if max_side and fast and im.format in ('JPEG', 'MPO'):     # MPO = JPEG máy ảnh có kèm ảnh phụ
            # giải nén JPEG ở 1/2, 1/4, 1/8 cỡ ngay từ đầu (nhanh gấp nhiều lần): chỉ cần cạnh DÀI đạt max_side
            w0, h0 = im.size
            s0 = max_side / max(w0, h0)
            if s0 < 1:
                im.draft('RGB', (int(np.ceil(w0 * s0)), int(np.ceil(h0 * s0))))
        elif max_side and im.format == 'JPEG':
            im.draft('RGB', (max_side, max_side))
        icc = im.info.get('icc_profile')
        deep = im.mode in ('I;16', 'I;16B', 'I', 'F') or (ext in ('.tif', '.tiff') and im.mode not in ('RGB', 'RGBA', 'L', 'P', 'CMYK'))
        if deep:
            buf = np.fromfile(path, dtype=np.uint8)
            a = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED | cv2.IMREAD_ANYDEPTH)
            if a.ndim == 2:
                a = np.repeat(a[..., None], 3, 2)
            a = a[..., :3][..., ::-1]
            mx = 65535.0 if a.dtype == np.uint16 else (1.0 if a.dtype.kind == 'f' else 255.0)
            rgb = a.astype(np.float32) / mx
            orient = exif.get(0x0112, 1)
            rgb = _apply_orientation(rgb, orient)
        else:
            im = ImageOps.exif_transpose(im)
            if im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info):
                # ảnh nền trong suốt: đặt lên nền trắng (không lộ màu ẩn ở vùng trong suốt)
                rgba = im.convert('RGBA')
                bg = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
                im = Image.alpha_composite(bg, rgba).convert('RGB')
            if im.mode == 'CMYK' or im.mode not in ('RGB',):
                im = im.convert('RGB') if im.mode != 'CMYK' else im
            if icc:
                try:
                    src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                    im = ImageCms.profileToProfile(im, src, _SRGB, outputMode='RGB')
                except Exception:
                    im = im.convert('RGB')
            im = im.convert('RGB')
            rgb = np.asarray(im, dtype=np.float32) / 255.0
        try:
            exif[0x0112] = 1
            meta['exif'] = exif.tobytes()
        except Exception:
            meta['exif'] = None
    if max_side:
        rgb = _resize_max(rgb, max_side)
    return np.ascontiguousarray(rgb, dtype=np.float32), meta


# ---------------- RAW chuyên sâu ----------------
def _srgb_oetf(x):
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(np.maximum(x, 0.0031308), 1 / 2.4) - 0.055)


def _srgb_eotf(x):
    return np.where(x <= 0.04045, x / 12.92, np.power((x + 0.055) / 1.055, 2.4))


def _lum(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def develop_raw(path, max_side=None, ref_jpeg_from=None):
    """Đọc RAW như phần mềm "camera raw": dữ liệu cảm biến tuyến tính 16-bit, nội suy màu DHT,
    cân trắng theo máy, phục dựng vùng cháy sáng; độ sáng khớp ảnh JPEG của máy ảnh,
    vùng sáng được nén mềm (không cắt cụt) để thanh Vùng sáng còn kéo lại được chi tiết."""
    import rawpy
    with rawpy.imread(path) as r:
        half = max_side is not None and max(r.sizes.width, r.sizes.height) / 2 >= max_side
        alg = rawpy.DemosaicAlgorithm.DHT if rawpy.DemosaicAlgorithm.DHT.isSupported else rawpy.DemosaicAlgorithm.AHD
        arr = r.postprocess(use_camera_wb=True, output_bps=16, half_size=half, demosaic_algorithm=alg,
                            no_auto_bright=True, gamma=(1, 1), highlight_mode=rawpy.HighlightMode.Blend,
                            output_color=rawpy.ColorSpace.sRGB, user_flip=None)
    lin = arr.astype(np.float32) / 65535.0
    if max_side:
        lin = _resize_max(lin, max_side)
    # độ sáng: khớp trung vị với ảnh JPEG máy ảnh nhúng trong file (ý đồ phơi sáng của người chụp)
    small = cv2.resize(lin, (256, max(1, round(256 * lin.shape[0] / lin.shape[1]))), interpolation=cv2.INTER_AREA)
    m_raw = float(np.median(_lum(small))) + 1e-6
    target = None
    try:
        ref = _embedded_jpeg(ref_jpeg_from or path, 512)
        if ref.shape[0] > 32:
            ref = cv2.resize(ref, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_AREA)
            target = float(np.median(_lum(_srgb_eotf(ref))))
    except Exception:
        pass
    if target is None:
        target = 0.16
    gain = float(np.clip(target / m_raw, 0.5, 16.0))
    x = lin * gain
    # nén vùng sáng mềm (kiểu Reinhard mở rộng) từ 0.75, điểm trắng theo dữ liệu thật
    knee = 0.75
    white = max(1.0, float(np.percentile(_lum(small) * gain, 99.95)) * 1.05)
    if white > 1.0:
        hi = x > knee
        t = np.maximum(x - knee, 0) / (1 - knee)
        w = (white - knee) / (1 - knee)
        comp = knee + (1 - knee) * t * (1 + t / (w * w)) / (1 + t)
        x = np.where(hi, comp, x)
    out = _srgb_oetf(np.clip(x, 0, 1))
    # đường cong nền: thêm chút tương phản trung tông như phần mềm camera raw (giữ nguyên điểm đen, điểm trắng)
    out = 0.78 * out + 0.22 * (out * out * (3 - 2 * out))
    return np.ascontiguousarray(out, dtype=np.float32)


from .he_may import dng_converter_paths   # noqa: E402
_DNGC = dng_converter_paths()


def dng_converter():
    for c in _DNGC:
        if os.path.exists(c):
            return c
    return None


import threading
_DNG_LOCK = threading.Lock()


def full_size(path):
    """Cạnh dài (pixel) của ảnh gốc, đọc nhanh từ phần đầu file."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in RAW_EXT:
            import rawpy
            for f in (path, _dng_convert(path) if not libraw_ok(path) else None):
                if f:
                    try:
                        with rawpy.imread(f) as r:
                            return max(r.sizes.width, r.sizes.height)
                    except Exception:
                        pass
            return None
        with Image.open(path) as im:
            return max(im.size)
    except Exception:
        return None


def libraw_ok(path):
    """LibRaw có đọc được file RAW này không (máy ảnh quá mới thì không)."""
    import rawpy
    try:
        with rawpy.imread(path):
            return True
    except Exception:
        return False


def prepare_raw(path):
    """Chạy nền khi mở thư mục: RAW nào LibRaw chưa đọc được thì chuyển sẵn sang DNG để lúc chọn ảnh mở ngay."""
    if os.path.splitext(path)[1].lower() in RAW_EXT and not libraw_ok(path):
        return _dng_convert(path)
    return None


def raw_support():
    """Trạng thái bộ đọc RAW để hiện trong phần Giới thiệu."""
    import rawpy
    lr = '.'.join(map(str, rawpy.libraw_version))
    return lr, dng_converter()


def _jpeg_small(data, size, orient=True):
    """Giải nén JPEG ở cỡ nhỏ bằng OpenCV (libjpeg-turbo, thu nhỏ ngay lúc giải nén 1/2, 1/4, 1/8), nhanh gấp 2–3 lần
    PIL ở ảnh lớn. data: bytes / mảng uint8. orient: xoay theo EXIF. Trả RGB float32 0..1 hoặc None."""
    buf = np.frombuffer(data, np.uint8) if isinstance(data, (bytes, bytearray)) else data
    w = h = 0
    try:                                               # cỡ gốc từ phần đầu file (không giải nén)
        with Image.open(io.BytesIO(buf[:256 * 1024].tobytes())) as im:
            w, h = im.size
    except Exception:
        pass
    r = 1
    for k in (8, 4, 2):
        if w and max(w, h) / k >= size:
            r = k
            break
    flag = {1: cv2.IMREAD_COLOR, 2: cv2.IMREAD_REDUCED_COLOR_2, 4: cv2.IMREAD_REDUCED_COLOR_4,
            8: cv2.IMREAD_REDUCED_COLOR_8}[r]
    if not orient:
        flag |= cv2.IMREAD_IGNORE_ORIENTATION
    a = cv2.imdecode(buf, flag)
    if a is None:
        return None
    a = cv2.cvtColor(a, cv2.COLOR_BGR2RGB)
    hh, ww = a.shape[:2]
    sc = size / max(hh, ww)
    if sc < 1:                                         # thu nhỏ khi còn là uint8 (nhanh hơn float)
        a = cv2.resize(a, (round(ww * sc), round(hh * sc)), interpolation=cv2.INTER_AREA)
    return a.astype(np.float32) * (1 / 255.0)


def load_thumb(path, size=300):
    """Ảnh nhỏ cho dải ảnh: RAW lấy ảnh JPEG nhúng (nhanh), ảnh thường đọc bản nháp."""
    if os.path.splitext(path)[1].lower() in ('.jpg', '.jpeg'):
        try:
            a = _jpeg_small(np.fromfile(path, np.uint8), size)
            if a is not None:
                return a
        except Exception:
            pass
    if os.path.splitext(path)[1].lower() in RAW_EXT:
        try:
            import rawpy
            with rawpy.imread(path) as r:
                th = r.extract_thumb()
                flip = r.sizes.flip
            if th.format == rawpy.ThumbFormat.JPEG:
                a = _jpeg_small(th.data, size, orient=False)   # xoay theo flip của RAW ở dưới
                if a is None:
                    im = Image.open(io.BytesIO(th.data))
                    im.draft('RGB', (size, size))
                    a = np.asarray(im.convert('RGB'), dtype=np.float32) / 255.0
            else:
                a = th.data.astype(np.float32) / 255.0
            a = {3: a[::-1, ::-1], 5: np.rot90(a, 1), 6: np.rot90(a, -1)}.get(flip, a)
            return _resize_max(np.ascontiguousarray(a), size)
        except Exception:
            try:
                return _resize_max(_embedded_jpeg(path, size), size)
            except Exception:
                pass
    a, _ = load(path, size, fast=True)
    return a


def _dng_convert(path):
    """Máy ảnh mới hơn LibRaw: nếu máy có Adobe DNG Converter (miễn phí, chạy offline) thì đổi sang DNG
    vào thư mục tạm của BeSe (không đụng file gốc), rồi đọc DNG. Có lưu đệm để lần sau mở nhanh."""
    exe = dng_converter()
    if not exe:
        return None
    import hashlib
    import subprocess
    import tempfile
    st = os.stat(path)
    h = hashlib.md5(f'{os.path.abspath(path)}|{st.st_size}|{st.st_mtime}'.encode()).hexdigest()[:16]
    d = os.path.join(tempfile.gettempdir(), 'BeSe_dng', h)
    out = os.path.join(d, os.path.splitext(os.path.basename(path))[0] + '.dng')
    with _DNG_LOCK:                                   # mỗi lần chuyển một file, không ghi trùng
        if os.path.exists(out):
            return out
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, 'dang_chuyen')
        os.makedirs(tmp, exist_ok=True)
        try:
            subprocess.run([exe, '-c', '-p0', '-d', tmp, path], timeout=180,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            t = os.path.join(tmp, os.path.basename(out))
            if os.path.exists(t):
                os.replace(t, out)
        except Exception:
            return None
    return out if os.path.exists(out) else None


def raw_exif(path):
    """Lấy thông tin chụp (hãng, máy, ống kính, tốc độ, khẩu, ISO, tiêu cự, ngày giờ) từ file RAW
    (cấu trúc TIFF) để ghi vào ảnh xuất."""
    import struct
    try:
        with open(path, 'rb') as f:
            d = f.read(4 * 1024 * 1024)
        if d[:2] not in (b'II', b'MM'):
            return None
        e = '<' if d[:2] == b'II' else '>'
        size = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}

        def read_ifd(off):
            n = struct.unpack(e + 'H', d[off:off + 2])[0]
            res = {}
            for i in range(n):
                t, ty, c, v = struct.unpack(e + 'HHI4s', d[off + 2 + i * 12: off + 14 + i * 12])
                sz = size.get(ty, 1) * c
                raw = v[:sz] if sz <= 4 else d[struct.unpack(e + 'I', v)[0]: struct.unpack(e + 'I', v)[0] + sz]
                if ty == 2:
                    val = raw.split(b'\0')[0].decode('latin-1').strip()
                elif ty == 3:
                    val = struct.unpack(e + '%dH' % c, raw)
                elif ty == 4:
                    val = struct.unpack(e + '%dI' % c, raw)
                elif ty in (5, 10):
                    q = struct.unpack(e + ('%dI' if ty == 5 else '%di') % (2 * c), raw)
                    val = tuple((q[2 * k], q[2 * k + 1]) for k in range(c))
                else:
                    continue
                res[t] = val[0] if isinstance(val, tuple) and len(val) == 1 else val
            return res
        from PIL import TiffImagePlugin
        ifd0 = read_ifd(struct.unpack(e + 'I', d[4:8])[0])
        ex = Image.Exif()
        for t in (0x010F, 0x0110, 0x0132, 0x013B, 0x8298):
            if t in ifd0:
                ex[t] = ifd0[t]
        ex[0x0131] = 'BeSe by Luu Thanh Dat'
        if 0x8769 in ifd0:
            sub = read_ifd(ifd0[0x8769])
            exif_ifd = {}
            for t in (0x829A, 0x829D, 0x8827, 0x9003, 0x9004, 0x920A, 0x9204, 0x9207, 0x9209, 0xA405,
                      0xA432, 0xA433, 0xA434, 0x8822, 0x9201, 0x9202):
                if t in sub:
                    v = sub[t]
                    if isinstance(v, tuple) and len(v) == 2 and all(isinstance(z, int) for z in v) and t in (
                            0x829A, 0x829D, 0x920A, 0x9204, 0x9201, 0x9202):
                        v = TiffImagePlugin.IFDRational(v[0], v[1] or 1)
                    elif isinstance(v, tuple) and v and isinstance(v[0], tuple):
                        v = tuple(TiffImagePlugin.IFDRational(a, b or 1) for a, b in v)
                    exif_ifd[t] = v
            ex[0x8769] = exif_ifd
        ex[0x0112] = 1
        return ex.tobytes()
    except Exception:
        return None


def _embedded_jpeg(path, max_side=None):
    data = open(path, 'rb').read()
    best, best_px = None, 0
    pos = data.find(b'\xff\xd8\xff')
    while pos >= 0:
        try:
            im = Image.open(io.BytesIO(data[pos:]))
            px = im.size[0] * im.size[1]
            if px > best_px:
                best, best_px = pos, px
        except Exception:
            pass
        pos = data.find(b'\xff\xd8\xff', pos + 3)
    if best is None:
        raise RuntimeError('Không đọc được file RAW này')
    im = Image.open(io.BytesIO(data[best:]))
    if max_side:
        im.draft('RGB', (max_side, max_side))
    # hướng xoay lấy từ EXIF của file RAW (IFD0, thẻ 0x0112)
    orient = 1
    try:
        import struct
        le = data[:2] == b'II'
        e = '<' if le else '>'
        off = struct.unpack(e + 'I', data[4:8])[0]
        n = struct.unpack(e + 'H', data[off:off + 2])[0]
        for i in range(n):
            t, typ, cnt, val = struct.unpack(e + 'HHI4s', data[off + 2 + i * 12: off + 14 + i * 12])
            if t == 0x0112:
                orient = struct.unpack(e + 'H', val[:2])[0]
    except Exception:
        pass
    rgb = np.asarray(im.convert('RGB'), dtype=np.float32) / 255.0
    return np.ascontiguousarray(_apply_orientation(rgb, orient))


def _apply_orientation(a, o):
    if o == 3:
        return a[::-1, ::-1]
    if o == 6:
        return np.rot90(a, -1)
    if o == 8:
        return np.rot90(a, 1)
    return a


def output_path(src, fmt='jpg', out_dir=None):
    """Nơi ghi ảnh xuất: mặc định thư mục con BeSe cạnh ảnh gốc, hoặc thư mục người dùng chọn.
    Không bao giờ trùng tên ảnh gốc (trùng thì thêm đuôi _BeSe)."""
    d = out_dir or os.path.join(os.path.dirname(src), OUT_DIR)
    os.makedirs(d, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    ext = 'tif' if fmt == 'tif' else 'jpg'
    path = os.path.join(d, f'{base}.{ext}')
    if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(src)) or \
            (out_dir and os.path.normcase(os.path.abspath(d)) == os.path.normcase(os.path.abspath(os.path.dirname(src)))):
        path = os.path.join(d, f'{base}_BeSe.{ext}')
    return path


def save(rgb, path, meta=None, fmt='jpg', quality=95, src=None):
    # an toàn: không bao giờ ghi đè ảnh gốc
    if src is not None and os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(src)):
        raise RuntimeError('Từ chối ghi đè ảnh gốc')
    if src is None and os.path.basename(os.path.dirname(os.path.abspath(path))) != OUT_DIR:
        raise RuntimeError('Từ chối ghi ngoài thư mục BeSe')
    rgb = np.clip(rgb, 0, 1)
    if fmt == 'tif':
        a = (rgb * 65535 + 0.5).astype(np.uint16)[..., ::-1]
        ok, buf = cv2.imencode('.tif', a)
        buf.tofile(path)
        return path
    im = Image.fromarray((rgb * 255 + 0.5).astype(np.uint8), 'RGB')
    kw = dict(quality=quality, subsampling=0, icc_profile=_SRGB_BYTES)
    if meta and meta.get('exif'):
        kw['exif'] = meta['exif']
    im.save(path, 'JPEG', **kw)
    return path


def shot_info(path):
    """Thông số chụp để hiện cho người dùng: máy, ống kính, ISO, tốc độ, khẩu, tiêu cự, ngày giờ.
    Trả về (chuỗi ngắn, dict). Không đọc được thì ('', {})."""
    ext = os.path.splitext(path)[1].lower()
    ex = None
    try:
        if ext in RAW_EXT:
            b = raw_exif(path)
            if b:
                ex = Image.Exif()
                ex.load(b)
            else:                                        # CR3 / RAW không theo cấu trúc TIFF: lấy EXIF ảnh JPEG nhúng
                data = open(path, 'rb').read(8 * 1024 * 1024)
                c1, c2 = data.find(b'CMT1'), data.find(b'CMT2')   # Canon CR3: hộp CMT1 (máy) + CMT2 (thông số chụp)
                if c1 > 0:
                    import struct
                    ex = Image.Exif()
                    n1 = struct.unpack('>I', data[c1 - 4:c1])[0]
                    ex.load(data[c1 + 4:c1 - 4 + n1])
                    if c2 > 0:
                        n2 = struct.unpack('>I', data[c2 - 4:c2])[0]
                        e2 = Image.Exif()
                        e2.load(data[c2 + 4:c2 - 4 + n2])
                        ex._cr3_sub = dict(e2)
                pos = data.find(b'\xff\xd8\xff') if ex is None else -1
                while pos >= 0 and ex is None:
                    try:
                        e2 = Image.open(io.BytesIO(data[pos:])).getexif()
                        if e2.get(0x0110) or e2.get_ifd(0x8769):
                            ex = e2
                    except Exception:
                        pass
                    pos = data.find(b'\xff\xd8\xff', pos + 3)
        else:
            with Image.open(path) as im:
                ex = im.getexif()
    except Exception:
        ex = None
    if not ex:
        return '', {}
    sub = getattr(ex, '_cr3_sub', None) or {}
    if not sub:
        try:
            sub = ex.get_ifd(0x8769) or {}
        except Exception:
            pass

    def g(t):
        v = sub.get(t, ex.get(t))
        if isinstance(v, (tuple, list)) and v and not isinstance(v, str):
            v = v[0]
        return v

    def num(v):
        try:
            if isinstance(v, tuple) and len(v) == 2:
                return v[0] / v[1] if v[1] else None
            return float(v)
        except Exception:
            return None
    make = str(ex.get(0x010F) or '').strip().strip('\0')
    model = str(ex.get(0x0110) or '').strip().strip('\0')
    if make and model.lower().startswith(make.split()[0].lower()):
        make = ''
    cam = ' '.join(x for x in (make.title() if make.isupper() and len(make) > 3 else make, model) if x)
    lens = str(sub.get(0xA434) or '').strip().strip('\0')
    iso = g(0x8827)
    t = num(g(0x829A))
    fn = num(g(0x829D))
    fl = num(g(0x920A))
    date = str(sub.get(0x9003) or ex.get(0x0132) or '').strip()
    d = {'camera': cam, 'lens': lens, 'iso': iso, 'shutter': t, 'aperture': fn, 'focal': fl, 'date': date}
    parts = [cam]
    if lens and lens not in cam:
        parts.append(lens)
    if fl:
        parts.append(f'{fl:g} mm')
    if fn:
        parts.append(f'f/{fn:.1f}'.replace('.0', ''))
    if t:
        parts.append(f'1/{round(1 / t)} s' if t < 0.5 else f'{t:g} s')
    if iso:
        parts.append(f'ISO {iso}')
    if len(date) >= 16:                              # 2026:12:24 07:04:44 -> 24/12/2026 07:04
        parts.append(f'{date[8:10]}/{date[5:7]}/{date[:4]} {date[11:16]}')
    return ' · '.join(p for p in parts if p), d
