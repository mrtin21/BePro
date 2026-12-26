"""Gói tăng tốc NVIDIA (tuỳ chọn, tải riêng): onnxruntime bản CUDA + thư viện CUDA/cuDNN của NVIDIA.

Đặt thư mục 'goi-nvidia' cạnh phần mềm BePro (hoặc biến môi trường BEPRO_NVIDIA_DIR). Khi có gói và máy có driver
NVIDIA, BePro nạp onnxruntime trong gói TRƯỚC bản DirectML đi kèm: nhận diện con vật (BeWe) nhanh gấp ~8 lần
(RTX 3070: 23 ms so với 145 ms/ảnh trên CPU), các mô hình khác chạy CUDA. Không có gói thì mọi thứ như cũ.
Gói chỉ dành cho Windows + card NVIDIA. Đóng gói: tools/tao_goi_nvidia.py."""
import glob
import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTIVE = False


def pack_dir():
    return os.environ.get('BEPRO_NVIDIA_DIR') or os.path.join(APP_DIR, 'goi-nvidia')


def present():
    return os.path.isdir(os.path.join(pack_dir(), 'onnxruntime'))


def has_nvidia_driver():
    """Máy có driver NVIDIA (thư viện nvcuda.dll của driver có trong System32)."""
    if os.name != 'nt':
        return False
    return os.path.exists(os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'System32', 'nvcuda.dll'))


MIN_DRIVER = 12000       # gói dùng CUDA 12: driver NVIDIA phải hỗ trợ CUDA 12 trở lên (driver 528+ / 2023)
MIN_CC = (5, 0)          # cuDNN 9: card từ đời Maxwell (GTX 900) trở lên
_CARD = None


def card():
    """Hỏi thẳng driver NVIDIA (nvcuda.dll), không cần onnxruntime: (tên card, (cc lớn, cc nhỏ), phiên bản CUDA của
    driver) của card mạnh nhất, hoặc None nếu không đọc được. Card nào, đời nào cũng hỏi được, chỉ đọc thông tin."""
    global _CARD
    if _CARD is not None:
        return _CARD or None
    _CARD = False
    if not has_nvidia_driver():
        return None
    try:
        import ctypes
        cu = ctypes.WinDLL('nvcuda.dll')
        if cu.cuInit(0) != 0:
            return None
        ver, n = ctypes.c_int(), ctypes.c_int()
        cu.cuDriverGetVersion(ctypes.byref(ver))
        cu.cuDeviceGetCount(ctypes.byref(n))
        best = None
        for i in range(n.value):
            dev, ma, mi = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
            if cu.cuDeviceGet(ctypes.byref(dev), i) != 0:
                continue
            cu.cuDeviceGetAttribute(ctypes.byref(ma), 75, dev)     # COMPUTE_CAPABILITY_MAJOR
            cu.cuDeviceGetAttribute(ctypes.byref(mi), 76, dev)     # COMPUTE_CAPABILITY_MINOR
            name = ctypes.create_string_buffer(128)
            cu.cuDeviceGetName(name, 128, dev)
            c = (name.value.decode(errors='ignore'), (ma.value, mi.value), ver.value)
            if best is None or c[1] > best[1]:
                best = c
        _CARD = best or False
    except Exception:
        return None
    return _CARD or None


def fits():
    """'ok' card hợp gói; 'driver' card được nhưng driver cũ (cập nhật driver là dùng được); 'old' card quá đời
    cũ hoặc không đọc được -> không dùng gói, phần mềm chạy bằng DirectML / CPU như bình thường."""
    c = card()
    if not c:
        return 'old'
    if c[1] < MIN_CC:
        return 'old'
    return 'ok' if c[2] >= MIN_DRIVER else 'driver'


def activate():
    """Gọi trước khi nạp onnxruntime. Trả True nếu đã dùng gói NVIDIA."""
    global ACTIVE
    if ACTIVE:
        return True
    if os.environ.get('BEPRO_CPU') or not present() or 'onnxruntime' in sys.modules:
        return False
    if fits() != 'ok':                   # card đời cũ / driver cũ: bỏ qua gói, giữ bản DirectML đi kèm
        return False
    d = pack_dir()
    sys.path.insert(0, d)
    for b in glob.glob(os.path.join(d, 'nvidia', '*', 'bin')):
        try:
            os.add_dll_directory(b)
        except Exception:
            pass
        os.environ['PATH'] = b + os.pathsep + os.environ.get('PATH', '')
    ACTIVE = True
    return True


def status():
    """'cuda' đang dùng gói; 'can' card NVIDIA hợp gói nhưng chưa cài (gợi ý tuỳ chọn); 'driver' đã có gói hoặc
    card hợp nhưng driver cũ; '' máy không có card NVIDIA hoặc card quá cũ (không gợi ý gì)."""
    if ACTIVE:
        return 'cuda'
    f = fits() if has_nvidia_driver() else ''
    if f == 'ok':
        return 'can'
    if f == 'driver' and present():
        return 'driver'
    return ''
