"""Gọi ffmpeg / ffprobe chạy trên máy (BeVe xử lý video, BeWe ghép loạt ảnh thành video).

Tìm theo thứ tự: thư mục ffmpeg đi kèm phần mềm (ffmpeg/ffmpeg.exe trên Windows, ffmpeg/ffmpeg trên Mac) -> PATH
-> C:/ffmpeg/bin (Windows) hoặc /opt/homebrew/bin, /usr/local/bin (Mac).
Lưu ý giấy phép: bản ffmpeg dựng với --enable-gpl (có x264/x265/vidstab) là GPL; đi kèm như một chương trình
riêng (không nhúng vào code) thì phải kèm giấy phép GPL và nơi lấy mã nguồn trong thư mục licenses.
"""
import json
import os
import shutil
import subprocess

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from .he_may import NOWIN, ffmpeg_candidates           # NOWIN: không bật cửa sổ đen (Windows)


def _find(name):
    for p in ffmpeg_candidates(APP_DIR, name):
        if p and os.path.exists(p):
            return p
    return None


def ffmpeg():
    return _find('ffmpeg')


def ffprobe():
    return _find('ffprobe')


def available():
    return ffmpeg() is not None


def has_filter(name):
    try:
        out = subprocess.run([ffmpeg(), '-hide_banner', '-filters'], capture_output=True, text=True,
                             creationflags=NOWIN, timeout=20).stdout
        return f' {name} ' in out
    except Exception:
        return False


def probe(path):
    """dict(duration, width, height, fps, vcodec, audio, rotate) hoặc None."""
    try:
        r = subprocess.run([ffprobe(), '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', path],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=NOWIN, timeout=60)
        j = json.loads(r.stdout)
    except Exception:
        return None
    v = next((s for s in j.get('streams', []) if s.get('codec_type') == 'video'), None)
    a = next((s for s in j.get('streams', []) if s.get('codec_type') == 'audio'), None)
    if v is None:
        return None
    fr = v.get('avg_frame_rate') or v.get('r_frame_rate') or '0/1'
    try:
        n, d = fr.split('/')
        fps = float(n) / float(d) if float(d) else 0
    except Exception:
        fps = 0
    rot = 0
    for sd in v.get('side_data_list', []) or []:
        if 'rotation' in sd:
            rot = int(sd['rotation'])
    rot = int((v.get('tags') or {}).get('rotate', rot) or 0)
    w, h = int(v.get('width', 0)), int(v.get('height', 0))
    if abs(rot) % 180 == 90:
        w, h = h, w
    return {'duration': float(j.get('format', {}).get('duration') or v.get('duration') or 0), 'width': w, 'height': h,
            'fps': fps, 'vcodec': v.get('codec_name', ''), 'audio': a is not None, 'rotate': rot,
            'size': int(j.get('format', {}).get('size') or 0)}


def frame(path, t, vf=None, width=1280):
    """Một khung hình (RGB uint8) tại giây t, có thể kèm bộ lọc vf."""
    import numpy as np
    chain = ([vf] if vf else []) + [f'scale={width}:-2']
    cmd = [ffmpeg(), '-v', 'error', '-ss', f'{max(0, t):.3f}', '-i', path, '-frames:v', '1', '-vf', ','.join(chain),
           '-f', 'image2pipe', '-vcodec', 'png', '-']
    r = subprocess.run(cmd, capture_output=True, creationflags=NOWIN, timeout=120)
    if not r.stdout:
        raise RuntimeError(r.stderr.decode('utf-8', 'replace')[-400:])
    import cv2
    a = cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
    return np.ascontiguousarray(a[..., ::-1])


def run(cmd, duration=0, progress=None, cancel=None, cwd=None):
    """Chạy ffmpeg, báo tiến độ 0..1 theo out_time. Trả về (mã thoát, đuôi log lỗi)."""
    cmd = [cmd[0], '-hide_banner', '-nostdin', '-progress', 'pipe:1', '-nostats'] + cmd[1:]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                         errors='replace', creationflags=NOWIN, cwd=cwd)
    import threading
    err = []
    th = threading.Thread(target=lambda: err.extend(p.stderr.readlines()), daemon=True)
    th.start()
    for line in p.stdout:
        if cancel is not None and cancel():
            p.kill()
            break
        if line.startswith('out_time_us=') or line.startswith('out_time_ms='):
            try:
                us = int(line.split('=')[1])
                if duration > 0 and progress:
                    progress(min(1.0, us / 1e6 / duration))
            except ValueError:
                pass
    p.wait()
    th.join(2)
    return p.returncode, ''.join(err[-15:])


# ---------------- tận dụng máy: ưu tiên thấp + bộ mã hoá video trên card ----------------
def low_priority():
    """Tham số Popen để ffmpeg chạy mức ưu tiên dưới bình thường: dùng hết CPU khi máy rảnh, nhường khi người dùng
    làm việc khác (máy không lag)."""
    if os.name == 'nt':
        return {'creationflags': NOWIN | 0x4000}                     # BELOW_NORMAL_PRIORITY_CLASS
    return {'preexec_fn': lambda: os.nice(10)}


_ENC = {}
# bộ mã hoá H.264 trên card theo hãng: NVIDIA (NVENC), Intel (Quick Sync), AMD (AMF), Mac (VideoToolbox)
HW_H264 = {
    'h264_nvenc': ['-preset', 'p5', '-tune', 'hq', '-rc', 'vbr', '-cq', '17', '-b:v', '0', '-spatial-aq', '1'],
    'h264_qsv': ['-preset', 'slower', '-global_quality', '18'],
    'h264_amf': ['-quality', 'quality', '-rc', 'cqp', '-qp_i', '17', '-qp_p', '19'],
    'h264_videotoolbox': ['-q:v', '70'],
}
X264 = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '16']


def _try_encoder(name):
    """Mã hoá thử 1 giây hình 640x360: máy có card + driver hỗ trợ thì chạy được."""
    cmd = [ffmpeg(), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=24', '-frames:v', '24',
           '-c:v', name] + HW_H264[name] + ['-pix_fmt', 'yuv420p', '-f', 'null', '-']
    try:
        return subprocess.run(cmd, capture_output=True, creationflags=NOWIN, timeout=30).returncode == 0
    except Exception:
        return False


def hw_encoders():
    """Các bộ mã hoá trên card chạy được ở máy này (dò một lần)."""
    if 'hw' not in _ENC:
        try:
            have = subprocess.run([ffmpeg(), '-hide_banner', '-encoders'], capture_output=True, text=True,
                                  creationflags=NOWIN, timeout=20).stdout
        except Exception:
            have = ''
        _ENC['hw'] = [n for n in HW_H264 if f' {n} ' in have and _try_encoder(n)]
    return _ENC['hw']


def video_args(prefer_hw=None):
    """Tham số mã hoá video. prefer_hw None = tự chọn: máy ít nhân CPU (< 12) mà có card thì mã hoá trên card để
    CPU dành cho khử nhiễu; máy nhiều nhân dùng x264 (nén đẹp hơn ở cùng dung lượng). Đặt BEPRO_ENC=gpu|cpu để ép."""
    env = os.environ.get('BEPRO_ENC', '').lower()
    if env in ('gpu', 'cpu'):
        prefer_hw = env == 'gpu'
    if prefer_hw is None:
        prefer_hw = (os.cpu_count() or 4) < 12
    if prefer_hw:
        hw = hw_encoders()
        if hw:
            return ['-c:v', hw[0]] + HW_H264[hw[0]]
    return list(X264)
