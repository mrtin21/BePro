"""Nút ✦ tự động cho từng mục. Code viết mới.

Mức sáng / màu học từ các cặp ảnh gốc ↔ ảnh đã sửa của anh Đạt (engine/auto_model.json, tạo bằng tools/hoc_auto.py).
Các mục da / mắt / nắn đo trực tiếp trên mặt người (độ sần da, bóng dầu, độ sáng da) rồi chọn mức vừa phải.
Mỗi hàm trả về (dict thông số cần đổi, câu báo cho người dùng). Chỉ đổi thông số của đúng mục đó.
"""
import json
import os

import cv2
import numpy as np

from . import develop
from .ai import HAIR, MOUTH, SKIN, label_in

MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'auto_model.json')
_MODEL = None


def model():
    global _MODEL
    if _MODEL is None:
        try:
            with open(MODEL_FILE, encoding='utf-8') as f:
                _MODEL = json.load(f)
        except Exception:
            _MODEL = {}
    return _MODEL


# ---------------- đo ảnh ----------------
def _small(img, side=640):
    h, w = img.shape[:2]
    s = min(1.0, side / max(h, w))
    if s >= 1:
        return img, 1.0
    return cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA), s


def _luma(x):
    return x[..., 0] * 0.2126 + x[..., 1] * 0.7152 + x[..., 2] * 0.0722


def _skin_mask(img, an):
    """Mặt nạ da mặt (bool) ở cỡ ảnh img, None nếu không có mặt."""
    if an is None or not an.faces or an.labels is None:
        return None
    lab = an.labels
    m = label_in(lab, (SKIN,))
    if m.sum() < 200:
        return None
    if m.shape != img.shape[:2]:
        m = cv2.resize(m.astype(np.uint8), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    m = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    return m if m.sum() >= 200 else None


def _gab(lab, Y, C):
    """Màu trung bình vùng trung tông ít màu (C < 30): bắt được ám màu cả khi ảnh lệch mạnh."""
    m = (Y > 0.15) & (Y < 0.92) & (C < 30)
    if m.sum() < 100:
        m = (Y > 0.05) & (Y < 0.97)
    return [float(np.median(lab[..., 1][m])), float(np.median(lab[..., 2][m]))]


def measure_arr(sm, skin=None):
    """Thống kê của ảnh nhỏ sm (float 0..1) + mặt nạ da (hoặc None). Dùng chung cho lúc học và lúc tự động."""
    Y = _luma(sm)
    lab = cv2.cvtColor(np.ascontiguousarray(sm, dtype=np.float32), cv2.COLOR_RGB2Lab)
    C = np.hypot(lab[..., 1], lab[..., 2])
    d = {'q': np.percentile(Y, [1, 5, 10, 25, 50, 75, 90, 95, 99]).tolist(),
         'C50': float(np.median(C)), 'C90': float(np.percentile(C, 90)), 'L50': float(np.median(lab[..., 0]))}
    neu = (C < 8) & (Y > 0.25) & (Y < 0.9)
    d['neu_frac'] = float(neu.mean())
    d['neu_ab'] = [float(lab[..., 1][neu].mean()), float(lab[..., 2][neu].mean())] if neu.sum() > 300 else None
    d['gab'] = _gab(lab, Y, C)
    ok = skin is not None and skin.sum() >= 150
    d['skin'] = ([float(np.median(lab[..., i][skin])) for i in range(3)] + [float(np.median(Y[skin]))]) if ok else None
    return d


def measure(img, an=None):
    sm, s = _small(img, 512)
    return measure_arr(np.ascontiguousarray(sm, dtype=np.float32), _skin_mask(sm, an))


# ---------------- sáng / màu (theo mô hình học) ----------------
def _feat(d):
    q = d['q']
    f = [1.0, q[1], q[4], q[7], q[8] - q[0], d['C50'] / 40, q[4] ** 2, (q[7] - q[1]) ** 2, q[4] * d['C50'] / 40]
    sk = d['skin']
    f += [sk[3], sk[1] / 30, sk[2] / 30, 1.0, sk[3] ** 2, sk[3] * q[4]] if sk else [0.0] * 6
    na = d['neu_ab']
    f += [na[0] / 10, na[1] / 10, 1.0, min(d['neu_frac'] * 5, 1.0)] if na else [0.0] * 4
    ga = d.get('gab') or [0.0, 0.0]
    f += [ga[0] / 10, ga[1] / 10, ga[0] * ga[1] / 100, (ga[1] / 10) ** 2]
    return np.array(f, np.float32)


def predict_target(d, raw=False):
    """Dự đoán thống kê của ảnh sau khi sửa theo gu đã học: các mức sáng, độ đậm màu, màu da, ám màu trung tính.
    raw=True: mô hình riêng cho file RAW (học từ cặp RAW ↔ JPG máy ảnh mà anh Đạt vẫn giao)."""
    M = model().get('reg_raw' if raw and model().get('reg_raw') else 'reg')
    x = _feat(d)
    t = {}
    if M:
        for k, W in M.items():
            t[k] = float(x @ np.array(W, np.float32))
    return t


def _cur_targets(d):
    q = d['q']
    t = {'q5': q[1], 'q50': q[4], 'q95': q[7], 'C50': d['C50']}
    if d['skin']:
        t['skinY'], t['skin_a'], t['skin_b'] = d['skin'][3], d['skin'][1], d['skin'][2]
    if d['neu_ab']:
        t['na'], t['nb'] = d['neu_ab']
    if d.get('gab'):
        t['ga'], t['gb'] = d['gab']
    return t


def _proxy(img):
    sm, _ = _small(img, 360)
    return np.ascontiguousarray(sm, dtype=np.float32)


def _dev(px, p):
    q = {k: 0 for k in develop.KEYS}
    q.update(p)
    return develop.apply(px, q)


def _stats_fast(x, skin=None):
    Y = _luma(x)
    q = np.percentile(Y, [5, 50, 95])
    lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
    C = np.hypot(lab[..., 1], lab[..., 2])
    out = {'q5': q[0], 'q50': q[1], 'q95': q[2], 'C50': float(np.median(C))}
    if skin is not None:
        out['skinY'] = float(np.median(Y[skin]))
        out['skin_a'] = float(np.median(lab[..., 1][skin]))
        out['skin_b'] = float(np.median(lab[..., 2][skin]))
    out['ga'], out['gb'] = _gab(lab, Y, C)
    neu = (C < 8) & (Y > 0.25) & (Y < 0.9)
    if neu.sum() > 200:
        out['na'] = float(lab[..., 1][neu].mean()); out['nb'] = float(lab[..., 2][neu].mean())
    return out


def _solve(px, skin, tgt, keys, p0):
    """Dò thông số (từng thanh, vài vòng) để ảnh nhỏ đạt đúng thống kê đích."""
    p = dict(p0)

    def loss(pp):
        s = _stats_fast(_dev(px, pp), skin)
        e = 0.0
        if 'skinY' in tgt and 'skinY' in s:
            e += 6 * (s['skinY'] - tgt['skinY']) ** 2
            e += 2 * (s['q50'] - tgt.get('q50', s['q50'])) ** 2
        elif 'q50' in tgt:
            e += 6 * (s['q50'] - tgt['q50']) ** 2
        for k, w in (('q5', 3), ('q95', 3)):
            if k in tgt:
                e += w * (s[k] - tgt[k]) ** 2
        if 'C50' in tgt:
            e += 0.0004 * (s['C50'] - tgt['C50']) ** 2
        if 'skin_a' in tgt and 'skin_a' in s:
            e += 0.0006 * ((s['skin_a'] - tgt['skin_a']) ** 2 + (s['skin_b'] - tgt['skin_b']) ** 2)
        if 'ga' in tgt:
            e += 0.0012 * ((s['ga'] - tgt['ga']) ** 2 + (s['gb'] - tgt['gb']) ** 2)
        if 'na' in tgt and 'na' in s:
            e += 0.0008 * ((s['na'] - tgt['na']) ** 2 + (s['nb'] - tgt['nb']) ** 2)
        for k in keys:                     # ưu tiên thay đổi nhỏ (giữ chất ảnh gốc)
            e += 1e-6 * p[k] ** 2
        return e

    best = loss(p)
    for step in (16, 8, 4, 2):
        for _ in range(2):
            moved = False
            for k in keys:
                lo, hi = LIMITS.get(k, (-100, 100))
                for sgn in (1, -1):
                    v = int(np.clip(p[k] + sgn * step, lo, hi))
                    if v == p[k]:
                        continue
                    old = p[k]; p[k] = v
                    e = loss(p)
                    if e < best - 1e-7:
                        best, moved = e, True
                        break
                    p[k] = old
            if not moved:
                break
    return {k: int(p[k]) for k in keys}


LIMITS = {'exposure': (-40, 40), 'contrast': (-20, 25), 'highlights': (-60, 10), 'shadows': (-10, 45),
          'whites': (-30, 30), 'blacks': (-30, 15), 'temp': (-35, 35), 'tint': (-25, 25),
          'vibrance': (-15, 25), 'saturation': (-25, 25)}
LIGHT_KEYS = ('exposure', 'contrast', 'highlights', 'shadows', 'whites', 'blacks')
WB_KEYS = ('temp', 'tint')


def learned_tone(img, p, an, keys):
    d = measure(img, an)
    t = predict_target(d, raw=bool(p.get('_raw')))
    px = _proxy(img)
    skin = _skin_mask(px, an)
    tgt = {}
    if t:
        cur = _cur_targets(d)
        for k in cur:                                   # chỉ số mô hình chọn "giữ nguyên": đích = hiện tại
            t.setdefault(k, cur[k])
        for k in ('q5', 'q50', 'q95', 'C50'):
            if k in t:
                tgt[k] = t[k]
        if skin is not None and 'skinY' in t:
            tgt['skinY'] = t['skinY']
            if any(k in WB_KEYS for k in keys):
                tgt['skin_a'], tgt['skin_b'] = t.get('skin_a'), t.get('skin_b')
        if any(k in WB_KEYS for k in keys):
            if d['neu_ab'] is not None and 'na' in t:
                tgt['na'], tgt['nb'] = t['na'], t['nb']
            if 'ga' in t:
                tgt['ga'], tgt['gb'] = t['ga'], t['gb']
        tgt = {k: v for k, v in tgt.items() if v is not None}
    if not tgt:                                         # chưa có mô hình: quy tắc cơ bản
        tgt = {'q50': 0.45, 'q5': 0.05, 'q95': 0.9}
        if skin is not None:
            tgt['skinY'] = 0.55
    base = {k: p.get(k, 0) for k in develop.KEYS}
    for k in keys:
        base[k] = 0                                     # tính lại từ đầu cho đúng mục này
    out = _solve(px, skin, tgt, keys, base)
    # vùng chết: ảnh lệch nhẹ thì giữ nguyên (gu anh Đạt: giữ màu / sáng của máy ảnh nếu ảnh đã ổn)
    for k, v in out.items():
        dz = DEADZONE.get(k, 0)
        out[k] = int(np.sign(v) * max(0, abs(v) - dz))
    return out


DEADZONE = {'temp': 8, 'tint': 6, 'exposure': 5, 'contrast': 6, 'highlights': 6, 'shadows': 6,
            'whites': 6, 'blacks': 5, 'vibrance': 6, 'saturation': 6}


# ---------------- các mục ----------------
def _wb(img, p, an):
    upd = learned_tone(img, p, an, WB_KEYS)
    d = measure(img, an)
    if d['neu_ab'] is None or d['neu_frac'] < 0.04 or d['skin'] is None:   # ít vùng xám làm chuẩn, hoặc ảnh phong cảnh (dữ liệu học chủ yếu là ảnh người): nhẹ tay một nửa
        upd = {k: int(v / 2) for k, v in upd.items()}
    # giáo trình ch.9: ảnh hoàng hôn, ánh lửa, giờ vàng giữ lại chút ấm; da hơi ấm khoẻ hơn da trung tính
    warm_scene = d['skin'] is None and d['gab'][1] > 8
    if warm_scene and upd.get('temp', 0) < -5:
        upd['temp'] = -5
    if d['skin'] is not None and upd.get('temp', 0) < 0 and d['skin'][2] < 14:   # da chưa vàng quá thì không làm lạnh da đi
        upd['temp'] = int(upd['temp'] / 2)
    return upd, f'Đã cân trắng tự động theo gu ảnh đã sửa: nhiệt độ {upd["temp"]}, sắc {upd["tint"]}.'


def _light_learned(img, p, an):
    """Kiểu nhẹ cho nút BeSe: chỉ sửa khi ảnh lệch rõ so với gu ảnh đã giao."""
    return learned_tone(img, p, an, LIGHT_KEYS)


NAMES = {'exposure': 'phơi sáng', 'contrast': 'tương phản', 'highlights': 'vùng sáng', 'shadows': 'vùng tối',
         'whites': 'điểm trắng', 'blacks': 'điểm đen'}


def _light(img, p, an):
    """Nút Ánh sáng tự động: cân sáng rõ ràng như thợ chỉnh tay.
    - Có người: da mặt sáng tới mức ảnh anh Đạt giao (Y ≈ 0,68, đã sáng hơn thì giữ, tối đa 0,75).
    - Không người: trung tông về ~0,45.
    - Điểm trắng ~0,94 (cháy thì kéo xuống), điểm đen ~0,035 cho ảnh đủ dải, có chiều sâu.
    - Ảnh low-key (nền tối chủ ý): giữ nền tối, chỉ nâng chủ thể."""
    px = _proxy(img)
    skin = _skin_mask(px, an)
    base = {k: p.get(k, 0) for k in develop.KEYS}
    for k in LIGHT_KEYS:
        base[k] = 0
    s0 = _stats_fast(_dev(px, base), skin)
    lowkey = s0['q50'] < 0.16 and s0['q5'] < 0.03
    # phông trắng / high-key: giữ trắng (không kéo vùng sáng xuống xám); ảnh tối: kéo điểm trắng lên 0,94
    q95 = s0['q95'] if s0['q95'] >= 0.94 else s0['q95'] + (0.94 - s0['q95']) * 0.6   # ảnh tối (đêm): kéo lên một phần
    tgt = {'q95': float(min(q95, 0.97)),
           'q5': min(s0['q5'], 0.02) if lowkey else s0['q5'] + (0.045 - s0['q5']) * (0.5 if s0['q5'] > 0.15 else 0.8)}
    if skin is not None and 'skinY' in s0:
        tgt['skinY'] = float(np.clip(max(s0['skinY'], 0.68), 0.6, 0.8))   # mặt đã sáng (đèn studio) thì giữ
        if not lowkey:
            tgt['q50'] = float(np.clip(s0['q50'], 0.3, 0.6))
    else:
        # đi 60% quãng tới 0,45 (giữ không khí ảnh chiều tối, ảnh sáng chủ ý)
        tgt['q50'] = (s0['q50'] * 1.25 if lowkey else
                      s0['q50'] if s0['q50'] >= 0.45 else          # ảnh sáng chủ ý (phông trắng, high-key): không kéo xuống
                      s0['q50'] + (0.45 - s0['q50']) * (0.3 if s0['q50'] < 0.2 else 0.5))
    global LIMITS
    old = LIMITS
    if lowkey:                                     # low-key: không nâng nền tối
        LIMITS = dict(old, shadows=(-10, 10), blacks=(-30, 0))
    try:
        out = _solve(px, skin, tgt, LIGHT_KEYS, base)
    finally:
        LIMITS = old
    out = {k: int(np.sign(v) * max(0, abs(v) - 2)) for k, v in out.items()}
    ch = [f'{NAMES[k]} {v:+d}' for k, v in out.items() if v]
    if not ch:
        return out, 'Ánh sáng ảnh này đã chuẩn, BeSe giữ nguyên.'
    return out, 'Đã cân sáng: ' + ', '.join(ch) + '.'


def _presence(img, p, an):
    upd = learned_tone(img, p, an, ('vibrance',))
    upd['saturation'] = 0
    d = measure(img, an)
    q = d['q']
    haze = q[0] > 0.12 and (q[8] - q[0]) < 0.7 and d['skin'] is None
    upd['dehaze'] = 15 if haze else 0
    upd['clarity'] = 0 if d['skin'] is not None else 8      # chân dung không tăng clarity (lộ da sần)
    upd['texture_g'] = 0
    return upd, 'Đã chỉnh độ rực, độ trong, khử ám mờ tự động.'


def _curve(img, p, an):
    d = measure(img, an)
    flat = d['q'][7] - d['q'][1]
    k = int(np.clip((0.75 - flat) * 40, 0, 15))
    return ({'curve_hl': k // 2, 'curve_lt': k // 3, 'curve_dk': -(k // 3), 'curve_sh': -(k // 2)},
            'Đã đặt đường cong chữ S nhẹ cho ảnh có chiều sâu.' if k else 'Ảnh đã đủ tương phản, đường cong để phẳng.')


def _hsl(img, p, an, part):
    keys = [k for k in develop.HSL_KEYS if k.startswith(f'hsl_{part}_')]
    upd = {k: 0 for k in keys}
    px = _proxy(img)
    skin = _skin_mask(px, an)
    m = model().get('skin_target')
    if skin is not None and m:
        x = _dev(px, p)
        lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
        a, b, L = (float(np.median(lab[..., i][skin])) for i in (1, 2, 0))
        hue = float(np.degrees(np.arctan2(b, a)))
        chroma = float(np.hypot(a, b))
        if part == 'h':                                  # da ngả hồng/đỏ quá → kéo về cam; ngả vàng quá → kéo về đỏ
            dh = m['hue'] - hue
            v = int(np.clip(dh * 1.2, -12, 12))
            upd['hsl_h_orange'] = v; upd['hsl_h_red'] = v // 2
        elif part == 's':
            r = m['chroma'] / max(chroma, 1)
            v = int(np.clip((r - 1) * 60, -15, 12))
            upd['hsl_s_orange'] = v; upd['hsl_s_red'] = v // 2
        else:
            v = int(np.clip((m['L'] - L) * 0.8, -10, 15))
            upd['hsl_l_orange'] = v
        return upd, 'Đã chỉnh HSL cho màu da theo gu ảnh đã sửa (Cam, Đỏ).'
    if part == 's':                                      # ảnh không người: trời xanh, cây lá vừa đậm
        upd['hsl_s_blue'] = 10; upd['hsl_s_aqua'] = 5
        return upd, 'Ảnh không có người: tăng nhẹ màu trời xanh.'
    return upd, 'Không có da người để chỉnh HSL, giữ nguyên.'


def _grade(img, p, an):
    g = model().get('grade')
    if not g:
        return {}, 'Ảnh anh giao không dùng chỉnh màu 3 vùng nên BeSe giữ nguyên.'
    return {k: int(v) for k, v in g.items()}, 'Đã chỉnh màu 3 vùng theo gu ảnh đã sửa (vùng sáng / tối).'


def _detail(img, p, an):
    sm, _ = _small(img, 1200)
    g = _luma(sm)
    noise = float(np.median(np.abs(g - cv2.medianBlur((g * 255).astype(np.uint8), 3) / 255))) * 255
    nr = int(np.clip((noise - 1.2) * 12, 0, 40))
    try:                                            # ISO cao (đọc từ thông số chụp): khử nhiễu ít nhất theo mức ISO
        iso = int(p.get('_iso') or 0)
    except (TypeError, ValueError):
        iso = 0
    if iso >= 1600:
        nr = max(nr, 12 if iso < 3200 else 22 if iso < 6400 else 32 if iso < 12800 else 42)
    portrait = an is not None and bool(an.faces)
    # giáo trình ch.8: chân dung chỉ làm nét mắt, tóc, viền (mặt nạ cao), giữ da mềm; ISO cao làm nét nhẹ hơn cho đỡ lộ hạt
    sh = (30 if portrait else 45) - (10 if iso >= 3200 else 0)
    upd = {'sharpen': sh, 'sharpen_mask': 60 if portrait else 40,
           'nr_luma': nr, 'nr_color': int(np.clip(nr + 10, 10, 60))}
    from . import denoise_ai
    if (iso >= 3200 or noise >= 3.0) and denoise_ai.available():
        # ISO cao / ảnh nhiễu rõ: dùng khử nhiễu AI (giữ chi tiết hơn khử nhiễu thường), khử nhiễu thường chỉ nhẹ
        upd.update(ai_nr=55 if iso < 6400 and noise < 4 else 70 if iso < 12800 else 85, ai_detail=30,
                   nr_luma=0, nr_color=10, sharpen=sh - 10)
        return (upd, f'Ảnh nhiễu (ISO {iso}): bật khử nhiễu AI mức {upd["ai_nr"]} và tái tạo chi tiết. '
                     'Ảnh gốc cỡ lớn cần khoảng 1–2 phút để khử nhiễu khi phóng to hoặc xuất.' if iso else
                f'Ảnh nhiễu rõ: bật khử nhiễu AI mức {upd["ai_nr"]} và tái tạo chi tiết.')
    return (upd,
            f'Đã làm nét và khử nhiễu theo độ nhiễu của ảnh (nhiễu {noise:.1f}'
            + (f', ISO {iso}' if iso else '') + ').')


def _lens(img, p, an):
    sm, _ = _small(img, 400)
    Y = _luma(sm)
    h, w = Y.shape
    c = float(np.median(Y[h // 3:2 * h // 3, w // 3:2 * w // 3]))
    k = max(4, h // 8)
    corners = np.median([np.median(Y[:k, :k]), np.median(Y[:k, -k:]), np.median(Y[-k:, :k]), np.median(Y[-k:, -k:])])
    drop = (c - corners) / max(c, 0.05)
    v = int(np.clip(drop * 60, 0, 35)) if 0.15 < drop < 0.8 else 0
    return {'lens_vig': v, 'defringe': 25}, 'Đã bù tối góc ống kính và khử viền tím.'


def _effects(img, p, an):
    portrait = an is not None and bool(an.faces)
    return ({'vignette': -12 if portrait else 0, 'grain': 0, 'bw': 0},
            'Đã thêm viền tối nhẹ để hướng mắt vào người.' if portrait else 'Ảnh không có người: không thêm hiệu ứng.')


def _need_face(an):
    return an is not None and bool(an.faces)


def _skin_measure(img, an):
    """Độ sần, bóng dầu, đỏ, sáng của da mặt lớn nhất."""
    sm, s = _small(img, 1400)
    skin = _skin_mask(sm, an)
    if skin is None:
        return None
    Y = _luma(sm)
    fw = an.face_width(sm.shape[1] / an.size[1]) if hasattr(an, 'face_width') else 200
    sig = max(1.0, fw / 60)
    hp = Y - cv2.GaussianBlur(Y, (0, 0), sig)
    rough = float(np.std(hp[skin])) * 100
    spot = float(np.mean((-hp[skin]) > 0.035))          # đốm tối nhỏ (mụn, tàn nhang)
    yy = Y[skin]
    shine = float(np.mean(yy > np.percentile(yy, 50) + 0.18))
    return {'rough': rough, 'spot': spot, 'shine': shine, 'Y': float(np.median(yy)), 'fw': fw}


def _skin(img, p, an):
    """Học từ ảnh anh Đạt đã sửa: mịn da NHẸ (trung vị ≈ 14, ít khi quá 30), da càng sần (người lớn tuổi, nam)
    càng làm ít để giữ thật; mụn / đốm giảm vừa phải; vân da luôn giữ."""
    m = _skin_measure(img, an)
    if m is None:
        return {}, 'Không thấy da mặt người trong ảnh.'
    r = model().get('skin_rule', {})
    base = 34.6 - 6.7 * m['rough']                               # hồi quy từ ảnh đã sửa
    hi = r.get('smooth_p75', 31.5)
    sm = int(np.clip(base, 8, hi))
    bl = int(np.clip(sm * 1.3 + 12 + m['spot'] * 300, 20, 60))
    sh = int(np.clip(m['shine'] * 500, 5, 40))
    upd = {'blemish': bl, 'smooth': sm, 'texture': 0, 'even': 25, 'shine': sh, 'dark_circle': 25, 'dnb': 20,
           'face_shadow': 10, 'beauty': 0}
    return upd, (f'Đã đo da (độ sần {m["rough"]:.1f}, đốm {m["spot"] * 100:.1f}%, bóng {m["shine"] * 100:.0f}%) và chọn mức '
                 f'xóa mụn {bl}, mịn da {sm}, giảm bóng {sh}. Vân da vẫn giữ.')


def _skin_light(img, p, an):
    """Ảnh anh Đạt giao: da sáng (Y ≈ 0,71). Da đã đủ sáng thì chỉ nâng rất nhẹ; da tối thì nâng nhiều hơn."""
    m = _skin_measure(img, an)
    if m is None:
        return {}, 'Không thấy da mặt người trong ảnh.'
    tY = model().get('skin_target', {}).get('Y', 0.71)
    gap = tY - m['Y']
    fl = int(np.clip(8 + gap * 160, 5, 50))
    sb = int(np.clip(5 + gap * 110, 0, 35))
    return ({'face_light': fl, 'skin_bright': sb, 'rosy': 8},
            f'Đã làm sáng mặt (mức {fl}) theo độ sáng da trong ảnh đã sửa.')


def _eyes(img, p, an):
    if not _need_face(an):
        return {}, 'Không thấy mặt người trong ảnh.'
    teeth = 0
    if an.labels is not None and label_in(an.labels, (MOUTH,)).sum() > 0.0004 * an.labels.size:
        teeth = 30                                       # thấy khoang miệng (cười hở răng)
    return {'eyes': 25, 'eye_white': 30, 'teeth': teeth, 'lips': 0}, 'Đã làm mắt sáng, lòng trắng sạch' + (', răng trắng.' if teeth else '.')


def _hair(img, p, an):
    if not _need_face(an) or an.labels is None or label_in(an.labels, (HAIR,)).sum() < 0.002 * an.labels.size:
        return {}, 'Không thấy tóc rõ trong ảnh.'
    return {'hair_shine': 25, 'hair_tone': 0}, 'Đã làm tóc bóng mượt nhẹ.'


def _face_shape(img, p, an):
    if not _need_face(an):
        return {}, 'Không thấy mặt người trong ảnh.'
    big = an.face_width(img.shape[1] / an.size[1]) / img.shape[1] > 0.06
    if not big:
        return {}, 'Mặt quá nhỏ trong khung, không nắn mặt (dễ méo).'
    return {'face_slim': 15, 'jaw': 10, 'chin': 0, 'eye_size': 5, 'nose': 10}, 'Đã thon mặt, gọn hàm, mũi gọn ở mức tự nhiên.'


def _body(img, p, an):
    if not _need_face(an):
        return {}, 'Không thấy người trong ảnh.'
    fw = an.face_width(img.shape[1] / an.size[1]) / img.shape[1]
    if fw > 0.12:
        return {}, 'Ảnh cận mặt, không có dáng người để nắn.'
    return {'waist': 15, 'belly': 15, 'body_slim': 10, 'legs': 0, 'height': 0}, 'Đã thon eo, bóp bụng, thon người nhẹ.'


def _layout(img, p, an):
    from . import composition
    upd = composition.auto_layout(img, an, p)
    msg = 'Đã tự bố cục'
    if upd.get('rotate'):
        msg += f': xoay thẳng {upd["rotate"] / 10:+.1f}°'
    full = (upd.get('crop_x'), upd.get('crop_y')) == (0, 0) and upd.get('crop_w', 1000) >= 999 and upd.get('crop_h', 1000) >= 999
    msg += ('' if full else (', cắt theo quy tắc một phần ba' if an is not None and an.faces else ''))
    if full and not upd.get('rotate'):
        msg = 'Bố cục ảnh này đã ổn, BeSe giữ nguyên khung.'
    return upd, msg if msg.endswith('.') else msg + '.'


AUTO = {
    'Cân bằng trắng': _wb, 'Ánh sáng': _light, 'Hiện diện': _presence, 'Đường cong': _curve,
    'HSL · Sắc độ': lambda i, p, a: _hsl(i, p, a, 'h'), 'HSL · Bão hòa': lambda i, p, a: _hsl(i, p, a, 's'),
    'HSL · Độ sáng': lambda i, p, a: _hsl(i, p, a, 'l'), 'Chỉnh màu 3 vùng': _grade, 'Chi tiết': _detail,
    'Ống kính': _lens, 'Hiệu ứng': _effects, 'Da': _skin, 'Sáng da': _skin_light, 'Mắt · Miệng': _eyes,
    'Tóc': _hair, 'Nắn mặt': _face_shape, 'Nắn dáng': _body, 'Cắt ảnh': _layout, 'Bố cục': _layout,
}
AUTO_GROUPS = set(AUTO) | {'Nền'}


def group_auto(title, img, p, an):
    fn = AUTO.get(title)
    if fn is None:
        return {}, ''
    return fn(img, p, an)
