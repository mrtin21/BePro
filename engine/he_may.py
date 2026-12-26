"""Những chỗ khác nhau giữa Windows và macOS, gom về một nơi cho cả bộ BePro.

- data_dir():   nơi lưu dữ liệu riêng của phần mềm (lịch sử, bộ nhớ chỉnh ảnh), không ghi vào thư mục ảnh.
                Windows: %LOCALAPPDATA%\\BePro   ·   macOS: ~/Library/Application Support/BePro
- open_path():  mở file / thư mục bằng ứng dụng mặc định (Explorer / Finder).
- reveal():     mở thư mục và chọn sẵn file.
- play_sound(): phát file .wav không chặn giao diện (winsound / afplay).
- providers():  bộ chạy ONNX: Windows dùng DirectML (GPU), Mac dùng CoreML (Apple Silicon), lùi về CPU.
- NOWIN:        cờ không bật cửa sổ đen khi gọi ffmpeg trên Windows (Mac = 0).
"""
import os
import shutil
import subprocess
import sys

IS_WIN = os.name == 'nt'
IS_MAC = sys.platform == 'darwin'
NOWIN = 0x08000000 if IS_WIN else 0
EXE = '.exe' if IS_WIN else ''


def data_dir(*parts):
    if IS_WIN:
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    elif IS_MAC:
        base = os.path.expanduser('~/Library/Application Support')
    else:
        base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    return os.path.join(base, 'BePro', *parts)


def user_dir(app_dir):
    """Nơi ghi cài đặt / preset riêng / nhật ký lỗi.
    Windows (bản giải nén chạy ngay): cạnh phần mềm như cũ.
    Mac: ứng dụng .app nằm trong /Applications không nên bị ghi vào -> ~/Library/Application Support/BePro."""
    if IS_WIN or not (getattr(sys, 'frozen', False) or '.app/Contents/' in app_dir):
        return app_dir
    d = data_dir()
    os.makedirs(d, exist_ok=True)
    return d


def open_path(p):
    p = os.path.normpath(p)
    try:
        if IS_WIN:
            os.startfile(p)
        elif IS_MAC:
            subprocess.Popen(['open', p])
        else:
            subprocess.Popen(['xdg-open', p])
    except Exception:
        pass


def reveal(p):
    p = os.path.normpath(p)
    try:
        if IS_WIN:
            subprocess.Popen(['explorer', '/select,', p])
        elif IS_MAC:
            subprocess.Popen(['open', '-R', p])
        else:
            open_path(os.path.dirname(p))
    except Exception:
        pass


def play_sound(wav):
    try:
        if IS_WIN:
            import winsound
            winsound.PlaySound(wav, winsound.SND_FILENAME | winsound.SND_ASYNC)
        elif IS_MAC:
            subprocess.Popen(['afplay', wav])
        elif shutil.which('aplay'):
            subprocess.Popen(['aplay', '-q', wav])
    except Exception:
        pass


def stop_sound():
    if IS_WIN:
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:
            pass


def on_file_open(qa, fn):
    """macOS: thả ảnh / thư mục lên biểu tượng ở Dock hay "Mở bằng" trong Finder gửi tới app một sự kiện
    FileOpen (không qua sys.argv như Windows). Gom các đường dẫn tới cùng lúc rồi gọi fn(list_đường_dẫn).
    Trên Windows không làm gì."""
    if not IS_MAC:
        return
    from PySide6.QtCore import QEvent, QObject, QTimer

    class _F(QObject):
        def __init__(self):
            super().__init__(qa)
            self.paths = []
            self.t = QTimer(self)
            self.t.setSingleShot(True)
            self.t.timeout.connect(self.flush)

        def flush(self):
            p, self.paths = self.paths, []
            if p:
                fn(p)

        def eventFilter(self, obj, e):
            if e.type() == QEvent.FileOpen and e.file():
                self.paths.append(e.file())
                self.t.start(150)
                return True
            return False
    f = _F()
    qa.installEventFilter(f)
    qa._bepro_file_open = f        # giữ tham chiếu


GPU_EP = 'DmlExecutionProvider' if IS_WIN else 'CoreMLExecutionProvider'
GPU_NAME = 'DirectML' if IS_WIN else 'CoreML'


def restart_args():
    """Lệnh mở lại chính phần mềm: chạy từ mã nguồn thì python + script; bản đóng gói (.app / PyInstaller)
    thì chỉ chạy lại file chương trình, không truyền đường dẫn chương trình vào như một file ảnh."""
    if getattr(sys, 'frozen', False):
        return sys.executable, sys.argv[1:]
    return sys.executable, sys.argv


def providers(gpu=True):
    """Danh sách bộ chạy ONNX theo máy; chỉ lấy cái có thật trong onnxruntime đã cài.
    Đặt biến môi trường BEPRO_CPU=1 để ép chạy CPU (khi GPU / CoreML cho kết quả lạ)."""
    if os.environ.get('BEPRO_CPU'):
        gpu = False
    try:
        import onnxruntime as ort
        have = ort.get_available_providers()
    except Exception:
        have = []
    out = [GPU_EP] if gpu and GPU_EP in have else []
    if gpu and not out and 'CUDAExecutionProvider' in have:     # đang dùng gói tăng tốc NVIDIA (bản CUDA)
        out = ['CUDAExecutionProvider']
    return out + ['CPUExecutionProvider']


def has_gpu_ep():
    try:
        import onnxruntime as ort
        have = ort.get_available_providers()
        return GPU_EP in have or 'CUDAExecutionProvider' in have
    except Exception:
        return False


def ram_gb():
    try:
        if IS_WIN:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total', ctypes.c_ulonglong),
                            ('avail', ctypes.c_ulonglong), ('tp', ctypes.c_ulonglong), ('ap', ctypes.c_ulonglong),
                            ('tv', ctypes.c_ulonglong), ('av', ctypes.c_ulonglong), ('ext', ctypes.c_ulonglong)]
            m = MS()
            m.len = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / 1024 ** 3
        if IS_MAC:
            out = subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True, text=True, timeout=5).stdout
            return int(out.strip()) / 1024 ** 3
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 1024 ** 3
    except Exception:
        return 8.0


def gpu_name():
    try:
        if IS_WIN:
            out = subprocess.run(['powershell', '-NoProfile', '-Command',
                                  '(Get-CimInstance Win32_VideoController | Select -Expand Name) -join ", "'],
                                 capture_output=True, text=True, timeout=8, creationflags=NOWIN).stdout.strip()
            return out or '?'
        if IS_MAC:
            out = subprocess.run(['sysctl', '-n', 'machdep.cpu.brand_string'],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
            return out or 'Apple'
    except Exception:
        pass
    return '?'


def font_files():
    """Font hệ thống để in chữ lên ảnh (watermark, thông số máy) — có dấu tiếng Việt."""
    if IS_WIN:
        w = os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts')
        return [os.path.join(w, f) for f in ('segoeuisl.ttf', 'segoeui.ttf', 'arial.ttf')]
    if IS_MAC:
        return ['/System/Library/Fonts/Supplemental/Arial.ttf', '/Library/Fonts/Arial.ttf',
                '/System/Library/Fonts/Helvetica.ttc', '/System/Library/Fonts/SFNS.ttf']
    return ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']


def ffmpeg_candidates(app_dir, name):
    """Nơi tìm ffmpeg / ffprobe: thư mục ffmpeg đi kèm -> PATH -> chỗ cài phổ biến."""
    c = [os.path.join(app_dir, 'ffmpeg', name + EXE), shutil.which(name)]
    if IS_WIN:
        c.append(f'C:/ffmpeg/bin/{name}.exe')
    else:
        c += [f'/opt/homebrew/bin/{name}', f'/usr/local/bin/{name}', f'/usr/bin/{name}']
    return c


def dng_converter_paths():
    if IS_WIN:
        return [r'C:\Program Files\Adobe\Adobe DNG Converter\Adobe DNG Converter.exe',
                r'C:\Program Files (x86)\Adobe\Adobe DNG Converter\Adobe DNG Converter.exe']
    if IS_MAC:
        return ['/Applications/Adobe DNG Converter.app/Contents/MacOS/Adobe DNG Converter']
    return []
