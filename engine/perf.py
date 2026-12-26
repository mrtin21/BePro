"""Nhận biết cấu hình máy và chọn mức hiệu năng (máy mạnh / máy yếu)."""
import os

from . import he_may
from .i18n import load_config


def ram_gb():
    return he_may.ram_gb()


def has_gpu():
    return he_may.has_gpu_ep()


def gpu_name():
    return he_may.gpu_name()


def detect():
    cores = os.cpu_count() or 4
    ram = ram_gb()
    gpu = has_gpu()
    weak = ram < 12 or cores <= 4
    return {'cores': cores, 'ram': ram, 'gpu': gpu, 'weak': weak}


def profile():
    """'high' hoặc 'low' theo cài đặt (tự động thì theo máy)."""
    c = load_config().get('perf', 'auto')
    if c in ('high', 'low'):
        return c
    return 'low' if detect()['weak'] else 'high'


PROFILE = profile()
LOW = PROFILE == 'low'
PREVIEW = 1200 if LOW else 1600          # cạnh dài ảnh xem trước
FAST = 560 if LOW else 800               # cạnh dài ảnh xem nhanh khi đang kéo
MAP_SIDE = 1024 if LOW else 1600         # lớp bản đồ vùng sáng/tối, độ mờ
HIRES = 3600 if LOW else None    # ảnh nét khi phóng to: máy yếu giới hạn cạnh dài 3600px
THREADS = max(2, min(4 if LOW else 16, os.cpu_count() or 4))
# số ảnh xuất cùng lúc: máy mạnh, RAM >= 24 GB thì 2 ảnh song song (mỗi ảnh 33MP cần ~3-4 GB lúc tính)
EXPORT_JOBS = 1 if LOW or ram_gb() < 24 else 2
