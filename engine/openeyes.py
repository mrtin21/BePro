"""Mở mắt cho ảnh nhắm mắt: lấy đôi mắt đang mở từ một tấm khác của cùng người (thường là tấm kề bên trong loạt chụp).

Cách làm (không cần mô hình sinh ảnh, chạy offline, giữ đúng mắt thật của người đó):
1. Nhận mặt ở cả hai ảnh, ghép mặt theo vị trí/cỡ trong khung hình.
2. Căn ảnh cho mắt bằng phép đồng dạng (xoay, co giãn, dời) dựng từ 2 mắt + mũi, rồi chỉnh dời riêng từng mắt
   cho tâm mắt trùng khít.
3. Cân ánh sáng / màu: lấy trường sáng của vùng da quanh mắt ở hai ảnh, nhân bù để mắt ghép mang đúng
   ánh sáng của ảnh nhắm mắt.
4. Hòa vào ảnh bằng mask elip quanh mắt (gồm mí trên, mí dưới), viền mềm.
"""
import os

import cv2
import numpy as np

from .ai import L_BROW, L_EYE, NOSE, R_BROW, R_EYE, SKIN, label_in

OPEN_MIN = 0.006          # tỉ lệ vùng mắt / khung mặt: trên mức này coi là mắt đang mở rõ
CLOSED_MAX = 0.0055       # dưới mức này coi là nhắm hoặc híp

SIM_MAX = 0.17           # độ khác tư thế đầu + nét mặt tối đa để ghép (đo trên ảnh chụp liên tiếp của anh Đạt:
                         # tấm liền kề cùng loạt ~0.09-0.16; khác hướng nhìn / cười khác hẳn > 0.25)

_donor_cache = {}


def _geo(f):
    lm = np.asarray(f['lm'], np.float32)
    v = lm[1] - lm[0]
    L = max(1e-3, float(np.hypot(*v)))
    c, s_ = v / L
    R = np.array([[c, s_], [-s_, c]], np.float32)
    return (lm - lm[0]) @ R.T / L, float(np.degrees(np.arctan2(v[1], v[0]))), L


def similarity(an_t, ft, an_d, fd):
    """Độ khác giữa 2 khuôn mặt: tư thế đầu (vị trí mũi), nét mặt (miệng cười / mím), độ nghiêng, cỡ.
    0 = y hệt. Chỉ ghép mắt khi ≤ SIM_MAX: mắt ghép mới đúng hướng nhìn và hợp nét mặt."""
    qt, rt, Lt = _geo(ft)
    qd, rd, Ld = _geo(fd)
    nose = qt[2] - qd[2]
    mouth = (qt[3] + qt[4]) / 2 - (qd[3] + qd[4]) / 2
    mw = float(np.hypot(*(qt[3] - qt[4])) - np.hypot(*(qd[3] - qd[4])))
    scale = (Lt / an_t.size[1]) / max(1e-6, Ld / an_d.size[1])
    return float(np.hypot(nose[0] * 0.6, nose[1]) + abs(mouth[1]) * 0.5 + abs(mw) * 0.5
                 + abs(rt - rd) / 60 + abs(np.log(max(scale, 1e-3))))


def _brow_gap(an, f):
    """Khoảng từ tâm mỗi mắt lên mép dưới lông mày (chia cho khoảng cách 2 mắt)."""
    lab = an.labels
    lm = np.asarray(f['lm'], np.float32)
    e = max(1.0, float(np.hypot(*(lm[1] - lm[0]))))
    out = []
    for i in (0, 1):
        c = lm[i]
        x0, x1 = int(max(0, c[0] - e * 0.3)), int(max(1, c[0] + e * 0.3))
        y0, y1 = int(max(0, c[1] - e * 0.8)), int(max(1, c[1]))
        sub = lab[y0:y1, x0:x1] if lab is not None else np.zeros((0, 0))
        ys = np.nonzero(np.isin(sub, (L_BROW, R_BROW)))[0]
        out.append((y1 - y0 - int(ys.max())) / e if len(ys) else None)
    return out


def fits(an_t, ft, an_d, fd):
    """Mắt ảnh lấy về có khớp chỗ của từng mắt ở ảnh đích không (mắt phía xa khi quay mặt rất nhạy)."""
    if similarity(an_t, ft, an_d, fd) > SIM_MAX:
        return False
    pt = np.asarray(ft['lm'], np.float32)
    pd = np.asarray(fd['lm'], np.float32)
    ed = max(1.0, float(np.hypot(*(pt[1] - pt[0]))))
    A, _ = cv2.estimateAffinePartial2D(pd[:3].reshape(-1, 1, 2), pt[:3].reshape(-1, 1, 2), method=cv2.LMEDS)
    if A is None:
        return False
    res = max(float(np.hypot(*(A[:, :2] @ pd[i] + A[:, 2] - pt[i]))) / ed for i in range(3))
    if res > 0.10:
        return False
    for a, b in zip(_brow_gap(an_t, ft), _brow_gap(an_d, fd)):
        if a is not None and b is not None and abs(a - b) > 0.15:
            return False
    return True


def eye_ratio(an, face):
    """Tỉ lệ điểm ảnh 'mắt' trong khung mặt (ở độ phân giải phân tích)."""
    if an.labels is None:
        return 0.0
    x, y, w, h = [int(v) for v in face['box']]
    H, W = an.labels.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    sub = an.labels[y0:y1, x0:x1]
    return float(np.isin(sub, (L_EYE, R_EYE)).sum()) / float(max(1, w * h))


def _norm(an, f):
    x, y, w, h = f['box']
    H, W = an.size
    return np.array([(x + w / 2) / W, (y + h / 2) / H, w / W])


def match_face(an_t, ft, an_d):
    """Mặt trong ảnh lấy mắt ứng với mặt ft của ảnh đích (gần nhất về vị trí và cỡ trong khung hình)."""
    if not an_d.faces:
        return None
    a = _norm(an_t, ft)
    best, bd = None, 1e9
    for fd in an_d.faces:
        b = _norm(an_d, fd)
        d = np.hypot(a[0] - b[0], a[1] - b[1]) + 2.0 * abs(np.log(max(a[2], 1e-3) / max(b[2], 1e-3))) * 0.1
        if d < bd:
            best, bd = fd, d
    return best if bd < 0.2 else None


def _load_donor(path, side):
    from . import imageio
    from .ai import Analysis
    k = (os.path.normcase(os.path.abspath(path)), int(side))
    if k not in _donor_cache:
        if len(_donor_cache) >= 3:
            _donor_cache.pop(next(iter(_donor_cache)))
        img, _ = imageio.load(path, int(side))
        ka = (k[0], 'an')
        an = _donor_cache.get(ka)
        if an is None:
            small, _ = imageio.load(path, 1600)
            an = Analysis(small)
        _donor_cache[k] = (img, an)
        _donor_cache[ka] = an
    return _donor_cache[k]


def _pts(f, sc):
    lm = np.asarray(f['lm'], np.float32) * sc
    return lm


def _ellipse(shape, c, ax, ay, ang):
    m = np.zeros(shape, np.float32)
    cv2.ellipse(m, (int(round(c[0])), int(round(c[1]))), (int(max(2, ax)), int(max(2, ay))),
                float(np.degrees(ang)), 0, 360, 1.0, -1, cv2.LINE_AA)
    return m


def _transplant(img, pt, dimg, pd, amt, labels=None, dlabels=None):
    """pt, pd: 5 điểm mốc (2 mắt, mũi, 2 khóe miệng) ở toạ độ ảnh img / dimg."""
    H, W = img.shape[:2]
    ed = float(np.hypot(*(pt[1] - pt[0])))
    if ed < 8:
        return img
    # phép đồng dạng từ ảnh lấy mắt sang ảnh đích, dựng từ 2 mắt + mũi
    A, _ = cv2.estimateAffinePartial2D(pd[:3].reshape(-1, 1, 2), pt[:3].reshape(-1, 1, 2), method=cv2.LMEDS)
    if A is None:
        return img
    ang = np.arctan2(pt[1][1] - pt[0][1], pt[1][0] - pt[0][0])
    out = img.copy()
    for i in (0, 1):
        c = pt[i]
        dc = A[:, :2] @ pd[i] + A[:, 2]
        Ai = A.copy()
        Ai[:, 2] += c - dc                               # tâm mắt trùng khít
        r = int(ed * 0.75)
        x0, x1 = int(max(0, c[0] - r)), int(min(W, c[0] + r))
        y0, y1 = int(max(0, c[1] - r)), int(min(H, c[1] + r))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        T = Ai.copy()
        T[:, 2] -= (x0, y0)
        warped = cv2.warpAffine(dimg, T, (x1 - x0, y1 - y0), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        tgt = out[y0:y1, x0:x1]
        cc = (c[0] - x0, c[1] - y0)
        shp = tgt.shape[:2]
        eye = None
        if dlabels is not None:
            # chỉ thay đúng khe mắt + mí + hàng mi của ảnh lấy mắt; da quanh mắt giữ nguyên của ảnh gốc
            k = dimg.shape[1] / dlabels.shape[1]
            TL = T.copy()
            TL[:, :2] *= k
            dm = label_in(dlabels, (L_EYE, R_EYE)).astype(np.float32)
            em = cv2.warpAffine(dm, TL, (shp[1], shp[0]), flags=cv2.INTER_LINEAR, borderValue=0)
            em *= _ellipse(shp, cc, ed * 0.45, ed * 0.3, ang)          # chỉ mắt này, không lấy mắt kia
            if em.sum() > (ed * 0.08) ** 2:
                kx, ky = int(ed * 0.09) | 1, int(ed * 0.16) | 1
                em = cv2.dilate((em > 0.3).astype(np.float32), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kx, ky)))
                eye = em
        if eye is None:
            eye = _ellipse(shp, cc, ed * 0.37, ed * 0.23, ang)
        # vệt mi của mắt nhắm (dài, chĩa xuống / ra ngoài) có thể nằm ngoài elip: tìm nét tối mảnh quanh mắt
        gt = tgt[..., 0] * 0.3 + tgt[..., 1] * 0.59 + tgt[..., 2] * 0.11
        # (mi mắt nhắm rủ xuống / chĩa ra ngoài: chỉ tìm từ ngang tâm mắt trở xuống)
        zone = _ellipse(shp, (cc[0], cc[1] + ed * 0.08), ed * 0.48, ed * 0.24, ang)
        bg = cv2.GaussianBlur(gt, (0, 0), max(1.5, ed * 0.05))
        lash = ((bg - gt) > 0.035).astype(np.float32) * zone
        lash = cv2.dilate(lash, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(ed * 0.05) | 1,) * 2))
        eye = np.maximum(eye, lash * 0.9)
        brow = None
        if labels is not None:                       # không bao giờ đụng lông mày
            lh, lw = labels.shape
            sy, sx = lh / H, lw / W
            lc = labels[int(y0 * sy):max(int(y0 * sy) + 1, int(y1 * sy)), int(x0 * sx):max(int(x0 * sx) + 1, int(x1 * sx))]
            brow = label_in(lc, (L_BROW, R_BROW)).astype(np.uint8)
            brow = cv2.resize(brow, (shp[1], shp[0]), interpolation=cv2.INTER_NEAREST).astype(np.float32)
            brow = cv2.dilate(brow, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(ed * 0.06) | 1,) * 2))
            brow = cv2.GaussianBlur(brow, (0, 0), max(1.0, ed * 0.03))
            eye = eye * (1 - brow)
        ring = _ellipse(shp, cc, ed * 0.62, ed * 0.42, ang) * (1 - _ellipse(shp, cc, ed * 0.38, ed * 0.25, ang))
        if brow is not None:
            ring = ring * (1 - np.clip(brow * 2, 0, 1))
        if labels is not None:
            sk = label_in(lc, (SKIN, NOSE)).astype(np.uint8)
            sk = cv2.resize(sk, (shp[1], shp[0]), interpolation=cv2.INTER_NEAREST).astype(np.float32)
            sk = cv2.erode(sk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(ed * 0.04) | 1,) * 2))
            ring = ring * sk
            # mắt sát mép mặt: không ghép ra ngoài mặt (nền, tóc)
            face = cv2.dilate(label_in(lc, (SKIN, NOSE, L_EYE, R_EYE, L_BROW, R_BROW)).astype(np.uint8),
                              cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
            face = cv2.resize(face, (shp[1], shp[0]), interpolation=cv2.INTER_NEAREST).astype(np.float32)
            eye = eye * cv2.GaussianBlur(face, (0, 0), max(1.0, ed * 0.02))
        # trường sáng quanh mắt ở hai ảnh -> nhân bù cho mắt ghép đúng ánh sáng, đúng màu da ảnh đích
        s = max(2.0, ed * 0.22)
        den = cv2.GaussianBlur(ring, (0, 0), s)[..., None] + 1e-4
        lt = cv2.GaussianBlur(tgt * ring[..., None], (0, 0), s) / den
        ld = cv2.GaussianBlur(warped * ring[..., None], (0, 0), s) / den
        cover = cv2.GaussianBlur(ring, (0, 0), s)
        # độ sáng bù theo từng chỗ (một hệ số cho cả 3 kênh, không gây loang màu), màu bù một hệ số chung
        Y = lambda x: x[..., 0] * 0.3 + x[..., 1] * 0.59 + x[..., 2] * 0.11
        gy = np.clip((Y(lt) + 1e-3) / (Y(ld) + 1e-3), 0.7, 1.4)
        ok = ring > 0.5
        if ok.any():
            cm = np.array([np.median(((lt[..., k] + 1e-3) / (ld[..., k] + 1e-3))[ok]) for k in range(3)], np.float32)
            cm = np.clip(cm / max(1e-3, float(np.median(gy[ok]))), 0.85, 1.18)
            gy_mean = float(np.median(gy[ok]))
        else:
            cm, gy_mean = np.ones(3, np.float32), 1.0
        wv = np.clip(cover / max(1e-4, float(cover.max())) * 3, 0, 1)
        gy = gy * wv + gy_mean * (1 - wv)                 # giữa mắt ít điểm đo: dùng mức trung bình của vành
        gain = gy[..., None] * cm
        fixed = np.clip(warped * gain, 0, 1)
        # khớp độ nét: ảnh nhắm mắt mềm hơn thì làm mềm mắt ghép tương ứng (không để mắt "sắc" lạc tông)
        def _lap(x):
            g = x[..., 1]
            return float(np.abs(cv2.Laplacian(g, cv2.CV_32F))[ring > 0.5].mean()) if (ring > 0.5).any() else 0.0
        st, sd = _lap(tgt), _lap(fixed)
        if sd > 1e-5 and st < sd * 0.85:
            lo, hi = 0.0, max(1.0, ed * 0.06)
            for _ in range(7):                       # tìm độ mờ để độ nét vành mắt bằng ảnh đích
                mid = (lo + hi) / 2
                if _lap(cv2.GaussianBlur(fixed, (0, 0), mid)) > st:
                    lo = mid
                else:
                    hi = mid
            if hi > 0.3:
                fixed = cv2.GaussianBlur(fixed, (0, 0), hi)
        m = cv2.GaussianBlur(eye, (0, 0), max(1.0, ed * 0.035))
        m = np.clip(m * 1.1, 0, 1)[..., None] * amt
        out[y0:y1, x0:x1] = tgt * (1 - m) + fixed * m
    return out


def apply(img, an, p):
    amt = p.get('open_eyes', 0) / 100
    path = p.get('eye_donor') or ''
    if amt <= 0 or not path or an is None or not an.faces or not os.path.isfile(path):
        return img
    try:
        dimg, dan = _load_donor(path, max(img.shape[:2]))
    except Exception:
        return img
    if not dan.faces:
        return img
    sc_t = img.shape[1] / an.size[1]
    sc_d = dimg.shape[1] / dan.size[1]
    faces = list(an.faces)
    closed = [f for f in faces if eye_ratio(an, f) < CLOSED_MAX]
    if not closed:                                   # không mặt nào nhắm rõ: làm cho mặt lớn nhất (người dùng đã chọn)
        closed = [max(faces, key=lambda f: f['box'][2])]
    out = img
    for ft in closed:
        fd = match_face(an, ft, dan)
        if fd is None or eye_ratio(dan, fd) < OPEN_MIN or not fits(an, ft, dan, fd):
            continue
        out = _transplant(out, _pts(ft, sc_t), dimg, _pts(fd, sc_d), amt, an.labels, dan.labels)
    return out


def find_donor(target_path, target_an, candidates, load_small):
    """Chọn ảnh lấy mắt tốt nhất trong candidates (đã xếp theo độ gần thời gian chụp).
    load_small(path) -> Analysis. Trả về (path, số mặt mở được) hoặc (None, 0)."""
    closed = [f for f in target_an.faces if eye_ratio(target_an, f) < CLOSED_MAX]
    if not closed and target_an.faces:
        closed = [max(target_an.faces, key=lambda f: f['box'][2])]
    if not closed:
        return None, 0
    best, bkey = None, (0, -1e9)
    for path in candidates:
        try:
            dan = load_small(path)
        except Exception:
            continue
        n, pd_sum = 0, 0.0
        for ft in closed:
            fd = match_face(target_an, ft, dan)
            if fd is not None and eye_ratio(dan, fd) >= OPEN_MIN:
                d = similarity(target_an, ft, dan, fd)
                if fits(target_an, ft, dan, fd):
                    n += 1
                    pd_sum += d
        key = (n, -pd_sum)
        if n and key > bkey:
            best, bkey = path, key
    return best, bkey[0]
