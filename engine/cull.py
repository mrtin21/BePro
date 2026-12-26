"""Lọc ảnh AI (culling) cho thợ ảnh: chấm từng ảnh và gợi ý Đạt / Cân nhắc / Loại.

Chạy hoàn toàn trên máy, chỉ ĐỌC ảnh (không đổi, không xóa file nào). Mỗi ảnh:
- Nét hay mờ: đo độ nét ở vùng mắt/mặt (ảnh có người) hoặc ở vùng nét nhất (ảnh không người).
- Nhắm mắt: tỉ lệ vùng mắt (face parsing) so với cỡ mặt; nháy mắt thì vùng mắt gần như mất.
- Phơi sáng: quá tối, cháy sáng.
- Ảnh trùng (chụp liên tiếp): gom nhóm theo dấu vân ảnh + giờ chụp, giữ ảnh điểm cao nhất của nhóm.
"""
import os

import cv2
import numpy as np
from PIL import Image

from . import imageio
from .ai import AI, EYE_G, L_EYE, R_EYE

SIDE = 2048           # đọc ảnh ở cạnh dài này để đo nét (đủ chi tiết, vẫn nhanh)

PASS, MAYBE, REJECT = 'pass', 'maybe', 'reject'


def _gray(x):
    return cv2.cvtColor((np.clip(x, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)


def _sharp(g):
    """Độ nét: phương sai Laplacian chuẩn hóa theo độ tương phản vùng (không phụ thuộc ảnh sáng/tối)."""
    if g.size < 64:
        return 0.0
    g = g.astype(np.float32)
    lap = cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 0.6), cv2.CV_32F, ksize=3)
    c = float(np.std(g)) + 8.0
    return float(np.var(lap)) / c


def _time(path):
    try:
        with Image.open(path) as im:
            ex = im.getexif()
            t = ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132)
            sub = ex.get_ifd(0x8769).get(0x9291)
        if t:
            import datetime
            dt = datetime.datetime.strptime(str(t).strip()[:19], '%Y:%m:%d %H:%M:%S')
            return dt.timestamp() + (float('0.' + str(sub).strip()) if sub and str(sub).strip().isdigit() else 0)
    except Exception:
        pass
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def _dhash(g):
    s = cv2.resize(g, (17, 16), interpolation=cv2.INTER_AREA).astype(np.int16)
    return (s[:, 1:] > s[:, :-1]).flatten()


def features(path):
    """Đo một ảnh. Trả về dict (không có ảnh nào bị ghi)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in imageio.RAW_EXT:
        img = imageio.load_thumb(path, SIDE)          # RAW: ảnh JPEG nhúng, đủ để đo nét và mắt
    else:
        img, _ = imageio.load(path, SIDE)
    H, W = img.shape[:2]
    g = _gray(img)
    Y = g.astype(np.float32) / 255
    f = dict(path=path, time=_time(path), hash=_dhash(g), size=(W, H))
    f['dark'] = float(np.median(Y))
    f['clip_hi'] = float((Y > 0.985).mean())
    f['clip_lo'] = float((Y < 0.015).mean())
    # độ nét toàn ảnh: vùng nét nhất (chủ thể) trong lưới 6x6
    tiles = []
    for ty in range(6):
        for tx in range(6):
            t = g[ty * H // 6:(ty + 1) * H // 6, tx * W // 6:(tx + 1) * W // 6]
            if t.std() > 6:
                tiles.append(_sharp(t))
    f['sharp_global'] = float(np.percentile(tiles, 90)) if tiles else 0.0

    ai = AI.get()
    s = min(1.0, 1280 / max(H, W))
    rgb8 = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
    faces = ai.faces(rgb8)
    big = [fc for fc in faces if fc['box'][2] >= max(36, 0.035 * max(H, W))]
    f['faces'] = []
    if big:
        lab = ai.parse(rgb8, big)
        for fc in big:
            x, y, bw, bh = [int(v) for v in fc['box']]
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(W, x + bw), min(H, y + bh)
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            sub = lab[y0:y1, x0:x1]
            eye = float(np.isin(sub, (L_EYE, R_EYE)).sum()) / float(bw * bh)
            glasses = float((sub == EYE_G).sum()) / float(bw * bh)
            # độ nét vùng mắt: dải ngang qua hai mắt, đưa về cùng cỡ để so giữa các ảnh
            le, re_ = fc['lm'][0], fc['lm'][1]
            ey = int((le[1] + re_[1]) / 2)
            band = g[max(0, ey - bh // 6):min(H, ey + bh // 6), x0:x1]
            face = g[y0:y1, x0:x1]
            k = 256 / max(1, x1 - x0)
            band = cv2.resize(band, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR) if band.size else band
            face = cv2.resize(face, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
            f['faces'].append(dict(w=bw, eye=eye, glasses=glasses, sharp=_sharp(band) if band.size else 0.0,
                                   sharp_face=_sharp(face), upscaled=k > 1.0, score=float(fc.get('score', 1))))
    return f


# ngưỡng (đo trên ảnh chân dung, gia đình, kỷ yếu của anh Đạt)
EYE_CLOSED = 0.0035          # tỉ lệ vùng mắt / khung mặt dưới mức này: nhắm mắt
SHARP_BLUR = 4.0             # vùng mắt mờ hẳn
SHARP_SOFT = 8.0             # hơi mềm
GLOBAL_BLUR = 6.0
GLOBAL_SOFT = 11.0
FACE_MIN = 140        # px ở ảnh đo (cạnh dài 2048)


def judge(f):
    """Chấm điểm 0..100 và lý do. Trả về (verdict, score, reasons)."""
    reasons = []
    score = 100.0
    verdict = PASS
    # chỉ tin số đo mắt/nét trên mặt đủ lớn (≥ ~7% cạnh dài); ảnh đông người mặt nhỏ thì xét nét cả ảnh
    faces = [x for x in f['faces'] if x['w'] >= FACE_MIN]
    if faces:
        main = max(faces, key=lambda x: x['w'])
        # đeo kính: AI hay tô cả mắt thành "kính", không đo được mắt nhắm hay mở -> không kết luận nhắm
        closed = [x for x in faces if x['eye'] < EYE_CLOSED and x.get('glasses', 0) < 0.01]
        # mắt nhắm thì vùng mắt không có nét để đo: đo cả gương mặt (ngưỡng hạ theo tỉ lệ mặt/mắt)
        raw = main['sharp'] if main not in closed else main['sharp_face'] * 1.5
        sh = raw * (1.6 if main['upscaled'] else 1.0)
        if sh < SHARP_BLUR:
            reasons.append('mờ / trượt nét')
            verdict = REJECT
            score -= 55
        elif sh < SHARP_SOFT:
            reasons.append('hơi mềm nét')
            verdict = MAYBE
            score -= 25
        else:
            score += min(10, (sh - SHARP_SOFT) * 0.3)
        if main in closed:
            reasons.append('nhắm / híp mắt')
            verdict = REJECT
            score -= 50
        elif closed:
            reasons.append(f'nhắm mắt ({len(closed)}/{len(faces)} người)')
            if verdict == PASS:
                verdict = MAYBE
            score -= 20 * len(closed)
    else:
        if f['sharp_global'] < GLOBAL_BLUR:
            reasons.append('mờ / rung máy')
            verdict = REJECT
            score -= 50
        elif f['sharp_global'] < GLOBAL_SOFT:
            reasons.append('hơi mềm nét')
            verdict = MAYBE
            score -= 25
    if f['dark'] < 0.06 and f['clip_lo'] > 0.35:
        reasons.append('quá tối')
        verdict = REJECT if verdict != REJECT else verdict
        score -= 40
    elif f['clip_hi'] > 0.25:
        reasons.append('cháy sáng')
        if verdict == PASS:
            verdict = MAYBE
        score -= 25
    return verdict, float(np.clip(score, 0, 100)), reasons


def group_duplicates(items, max_bits=18, max_gap=4.0):
    """items: list (index, features, score). Gom ảnh chụp liên tiếp gần giống nhau.
    Trả về list nhóm (list index); nhóm 1 ảnh cũng có."""
    order = sorted(items, key=lambda t: t[1]['time'])
    groups, cur = [], []
    for it in order:
        if cur:
            prev = cur[-1][1]
            close_t = abs(it[1]['time'] - prev['time']) <= max_gap
            close_h = int(np.count_nonzero(it[1]['hash'] != prev['hash'])) <= max_bits
            if close_t and close_h:
                cur.append(it)
                continue
            groups.append(cur)
        cur = [it]
    if cur:
        groups.append(cur)
    return [[t[0] for t in g] for g in groups]
