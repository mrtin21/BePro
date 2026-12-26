# Gói tăng tốc NVIDIA (nếu có) phải được nạp trước onnxruntime: làm ngay khi nạp engine.
try:
    from . import goi_nvidia as _gn
    _gn.activate()
except Exception:
    pass
