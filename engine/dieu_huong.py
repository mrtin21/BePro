"""BePro tự biết phải làm gì: nhận một thư mục (hoặc ảnh, video) rồi chọn phần mềm con phù hợp.

Cách đoán (chạy trên máy, chỉ đọc file, không sửa gì):
  - nhiều video hơn ảnh                      -> BeVe
  - phần lớn ảnh có mặt người đủ to           -> BeSe (sửa chân dung)
  - 2–12 ảnh, tên thư mục có "dự thi / bộ ảnh" -> BeMe (maket dự thi)
  - ống kính tele dài hoặc chụp liên tục       -> BeWe (động vật hoang dã)
  - còn lại                                   -> BeLe (phong cảnh)
Trả về lý do bằng lời để người dùng biết vì sao, và đổi được sang app khác nếu đoán sai.
"""
import os
import re
import unicodedata
from datetime import datetime

import numpy as np

from engine import imageio

VID_EXT = {'.mp4', '.mov', '.m4v', '.mkv', '.avi', '.mts', '.m2ts', '.wmv', '.webm', '.mpg', '.mpeg', '.3gp', '.mxf'}
SAMPLE = 12


def _plain(s):
    s = unicodedata.normalize('NFD', s.lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd')


def expand(paths):
    """Gom file ảnh / video từ các đường dẫn thả vào. Thư mục: lấy file ở ngay trong nó;
    không có gì thì xuống thêm một tầng thư mục con."""
    imgs, vids = [], []

    def take(f):
        e = os.path.splitext(f)[1].lower()
        if e in imageio.IMG_EXT:
            imgs.append(f)
        elif e in VID_EXT:
            vids.append(f)

    for p in paths:
        if os.path.isdir(p):
            try:
                names = sorted(os.listdir(p), key=str.lower)
            except OSError:
                continue
            files = [os.path.join(p, n) for n in names if os.path.isfile(os.path.join(p, n))]
            before = len(imgs) + len(vids)
            for f in files:
                take(f)
            if len(imgs) + len(vids) == before:
                for n in names:
                    d = os.path.join(p, n)
                    if os.path.isdir(d) and n not in ('BeSe', 'BeMe', 'BeWe', 'BeLe', 'BeVe'):
                        try:
                            for m in sorted(os.listdir(d), key=str.lower):
                                if os.path.isfile(os.path.join(d, m)):
                                    take(os.path.join(d, m))
                        except OSError:
                            pass
        elif os.path.isfile(p):
            take(p)
    return list(dict.fromkeys(imgs)), list(dict.fromkeys(vids))


def _date(d):
    try:
        return datetime.strptime(d[:19], '%Y:%m:%d %H:%M:%S')
    except Exception:
        return None


def decide(paths, progress=None):
    """Trả về dict(app, reason, images, videos)."""
    imgs, vids = expand(paths)
    if not imgs and not vids:
        return {'app': None, 'reason': 'Không thấy ảnh hay video nào BePro đọc được ở đây.', 'images': [], 'videos': []}
    if len(vids) > len(imgs):
        return {'app': 'BeVe', 'reason': f'Có {len(vids)} video', 'images': imgs, 'videos': vids}

    names = ' '.join(_plain(os.path.basename(os.path.dirname(f))) for f in imgs[:1]) + ' ' + \
        ' '.join(_plain(os.path.basename(p.rstrip('\\/'))) for p in paths)
    if 2 <= len(imgs) <= 12 and re.search(r'du ?thi|bo ?anh|contest|series|maket', names):
        return {'app': 'BeMe', 'reason': f'{len(imgs)} ảnh trong thư mục bộ ảnh dự thi', 'images': imgs, 'videos': vids}

    from engine.ai import AI
    idx = np.unique(np.linspace(0, len(imgs) - 1, min(SAMPLE, len(imgs))).round().astype(int))
    people, focal, times, n = 0, [], [], 0
    for k, i in enumerate(idx):
        p = imgs[i]
        try:
            rgb = imageio.load_thumb(p, 800)
            rgb8 = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
            fs = AI.get().faces(rgb8)
            side = max(rgb8.shape[:2])
            if any(f['box'][2] >= side * 0.035 and f['score'] > 0.8 for f in fs):
                people += 1
            n += 1
        except Exception:
            pass
        try:
            _, d = imageio.shot_info(p)
            if d.get('focal'):
                focal.append(float(d['focal']))
        except Exception:
            pass
        if progress:
            progress(k + 1, len(idx))
    for p in imgs[:60]:                      # chụp liên tục: nhiều ảnh cách nhau ≤ 1 giây
        try:
            _, d = imageio.shot_info(p)
            t = _date(d.get('date') or '')
            if t:
                times.append(t)
        except Exception:
            pass
    burst = 0
    if len(times) >= 5:
        ts = sorted(times)
        burst = sum(1 for a, b in zip(ts, ts[1:]) if (b - a).total_seconds() <= 1)
    n = max(n, 1)
    if people / n >= 0.4:
        return {'app': 'BeSe', 'reason': f'{people}/{n} ảnh xem thử có người', 'images': imgs, 'videos': vids}
    fmed = float(np.median(focal)) if focal else 0
    if fmed >= 250 or burst >= max(4, len(times) // 4):
        why = f'ống kính {fmed:.0f} mm' if fmed >= 250 else f'{burst + 1} ảnh chụp liên tục'
        return {'app': 'BeWe', 'reason': f'Không có người, {why}', 'images': imgs, 'videos': vids}
    return {'app': 'BeLe', 'reason': 'Không có người, ống kính thường' + (f' ({fmed:.0f} mm)' if fmed else ''),
            'images': imgs, 'videos': vids}
