"""Lõi retouch. Mọi chỉnh sửa là tham số (không phá hủy), áp dụng được ở mọi độ phân giải.

Bán kính các bộ lọc tính theo bề rộng khuôn mặt, nên xem trước và xuất gốc cho kết quả giống nhau.
Da: tách tần số 3 dải, chỉ giảm dải giữa, giữ nguyên dải chi tiết cao (lỗ chân lông, vân da).
"""
import cv2
import numpy as np

from . import background, denoise_ai, develop, geometry, looks, openeyes, reshape, watermark
from .background import BG_MODES
from .ai import label_in
from .ai import (EYE_G, HAIR, HAT, L_BROW, L_EAR, L_EYE, L_LIP, MOUTH, NECK, NOSE, R_BROW, R_EAR,
                 R_EYE, SKIN, U_LIP, CLOTH)

# ---------------- tham số ----------------
GROUPS = [
    ('Tổng', [
        ('beauty', 'Mức làm đẹp (tổng, ±)', -100, 100, 0),
    ]),
    ('Da', [
        ('blemish', 'Xóa mụn / đốm', 0, 100, 0),
        ('smooth', 'Làm mịn da', 0, 100, 0),
        ('texture', 'Vân da (− mịn hơn, + rõ hơn)', -100, 50, 0),
        ('even', 'Đều màu da', 0, 100, 0),
        ('shine', 'Giảm bóng dầu', 0, 100, 0),
        ('dark_circle', 'Giảm quầng thâm', 0, 100, 0),
        ('dnb', 'Cân sáng da (dodge & burn)', 0, 100, 0),
        ('flyaway', 'Xóa tóc con (sợi vắt qua da)', 0, 100, 0),
        ('face_shadow', 'Giảm bóng trên mặt', 0, 100, 0),
        ('body_skin', 'Da toàn thân', 0, 100, 0),
    ]),
    ('Sáng da', [
        ('face_light', 'Sáng mặt', 0, 100, 0),
        ('skin_bright', 'Sáng da (trắng sáng)', 0, 100, 0),
        ('rosy', 'Hồng hào', 0, 100, 0),
    ]),
    ('Mắt · Miệng', [
        ('open_eyes', 'Mở mắt (ghép mắt từ ảnh khác)', 0, 100, 0),
        ('eyes', 'Mắt sáng / nét', 0, 100, 0),
        ('eye_white', 'Lòng trắng mắt (tơ máu)', 0, 100, 0),
        ('teeth', 'Trắng răng', 0, 100, 0),
        ('lips', 'Màu môi', -100, 100, 0),
    ]),
    ('Tóc', [
        ('hair_shine', 'Tóc bóng mượt', 0, 100, 0),
        ('hair_tone', 'Màu tóc (− đen sâu, + nâu sáng)', -100, 100, 0),
    ]),
    ('Nắn mặt', [
        ('face_slim', 'Thon mặt', 0, 100, 0),
        ('jaw', 'Gọn hàm (V-line)', 0, 100, 0),
        ('chin', 'Cằm ngắn ↔ dài', -100, 100, 0),
        ('eye_size', 'Mắt to', 0, 100, 0),
        ('nose', 'Mũi gọn', 0, 100, 0),
    ]),
    ('Nắn dáng', [
        ('waist', 'Eo thon', 0, 100, 0),
        ('belly', 'Bóp bụng', 0, 100, 0),
        ('body_slim', 'Thon người', 0, 100, 0),
        ('legs', 'Chân dài (ảnh toàn thân)', 0, 100, 0),
        ('height', 'Tăng chiều cao (ảnh toàn thân)', 0, 100, 0),
    ]),
    ('Nền', [
        ('bg_mode', 'Kiểu nền', 0, len(BG_MODES) - 1, 0),
        ('bg_even', 'Cân phông (đều sáng, sạch nếp)', 0, 100, 0),
        ('bg_blur', 'Làm mờ nền', 0, 100, 0),
        ('bg_light', 'Nền sáng ↔ tối', -100, 100, 0),
        ('bg_sat', 'Màu nền (bão hòa)', -100, 100, 0),
    ]),
    ('Áp màu', [
        ('look', 'Bộ màu', 0, len(looks.LOOKS) - 1, 0),
        ('look_amt', 'Độ đậm bộ màu', 0, 100, 0),
    ]),
    ('Ánh nắng', [
        ('sun', 'Ánh nắng', 0, 100, 0),
        ('sun_pos', 'Hướng nắng', 0, len(looks.SUN_POS) - 1, 0),
    ]),
    *develop.GROUPS,
    ('Cắt ảnh', [
        ('crop_ratio', 'Tỉ lệ khung', 0, len(geometry.RATIOS) - 1, 0),
        ('rotate', 'Xoay thẳng (đơn vị 0,1°)', -150, 150, 0),
        ('flip_h', 'Lật ngang', 0, 1, 0),
    ]),
    ('_khung', [                       # khung cắt: chỉnh bằng chuột trên ảnh, không hiện thanh trượt
        ('crop_x', '', 0, 1000, 0), ('crop_y', '', 0, 1000, 0),
        ('crop_w', '', 1, 1000, 1000), ('crop_h', '', 1, 1000, 1000),
    ]),
    ('Watermark', [
        ('wm_on', 'Bật watermark', 0, 1, 0),
        ('wm_pos', 'Vị trí', 0, len(watermark.POSITIONS) - 1, 0),
        ('wm_color', 'Màu chữ', 0, 1, 0),
        ('wm_size', 'Cỡ (% bề ngang ảnh)', 3, 60, 18),
        ('wm_opacity', 'Độ đậm', 5, 100, 70),
        ('wm_margin', 'Cách mép (%)', 0, 15, 3),
    ]),
]
SPECS = {k: (lo, hi, d) for _, items in GROUPS for k, _, lo, hi, d in items}
CHOICES = {'look': looks.LOOKS, 'sun_pos': looks.SUN_POS, 'bg_mode': BG_MODES, 'crop_ratio': geometry.RATIO_NAMES, 'wm_pos': watermark.POSITIONS,
           'wm_color': watermark.COLORS}      # tham số hiển thị dạng ô chọn thay vì thanh trượt
TEXT_KEYS = ('bg_file', 'wm_text', 'wm_logo', 'lut_file', 'eye_donor')             # tham số dạng chữ (đường dẫn ảnh nền)


PVER = 3          # 2: beauty/texture tính từ 0; 3: phơi sáng ±3 EV, cân trắng mới

# mức tự động của nút BeSe: da tự nhiên, giữ lỗ chân lông; màu tự cân theo ảnh
AUTO_BEME = dict(blemish=60, smooth=40, even=35, shine=30, dark_circle=30, dnb=30, eyes=25, eye_white=30,
                 face_light=30, skin_bright=25, rosy=10)


def default_params():
    d = {k: v[2] for k, v in SPECS.items()}
    d['pver'] = PVER
    d['bg_file'] = ''
    d['wm_text'] = ''
    d['wm_logo'] = ''
    d['lut_file'] = ''
    d['eye_donor'] = ''
    return d


def clean_params(p):
    d = default_params()
    p = dict(p or {})
    if p.get('pver', 1) < 2:                      # cài đặt/preset cũ: đổi thang beauty, texture
        for k in ('beauty', 'texture'):
            if k in p:
                p[k] = p[k] - 100
    if p.get('pver', 1) < 3:                      # thang phơi sáng cũ ±1,5 EV; cân trắng cũ mạnh hơn
        if 'exposure' in p:
            p['exposure'] = round(p['exposure'] / 2)
        for k in ('temp', 'tint'):
            if k in p:
                p[k] = round(p[k] * 0.4)
    for k, v in p.items():
        if k in SPECS:
            lo, hi, _ = SPECS[k]
            d[k] = int(max(lo, min(hi, v)))
        elif k in TEXT_KEYS and isinstance(v, str):
            d[k] = v
    return d


def needs_person(p):
    return (bool(p.get('body_skin')) or bool(p.get('hair_shine')) or bool(p.get('hair_tone'))
            or background.needs_person(p) or reshape.needs_pose(p))


# ---------------- tiện ích ----------------
def P(fn, *arrs):
    """Phép theo từng điểm ảnh, chạy nhiều luồng trên các dải mỏng (ảnh lớn). Kết quả y hệt chạy thẳng."""
    return develop.par(fn, *arrs)


def blur(x, sigma):
    """Gaussian blur nhanh: sigma lớn thì làm ở ảnh thu nhỏ."""
    if sigma < 0.3:
        return x
    if sigma <= 6:
        return cv2.GaussianBlur(x, (0, 0), sigma)
    h, w = x.shape[:2]
    f = sigma / 3.0
    sw, sh = max(4, int(w / f)), max(4, int(h / f))
    small = cv2.resize(x, (sw, sh), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 3.0)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def mblur(x, m, sigma):
    """Blur chỉ lấy điểm trong mask m (không lem màu tóc/nền vào da)."""
    if x.ndim == 3:
        num = blur(P(lambda a, b: a * b[..., None], x, m), sigma)
        den = blur(m, sigma)
        return P(lambda n, d: n / np.maximum(d, 1e-4)[..., None], num, den)
    num = blur(P(lambda a, b: a * b, x, m), sigma)
    den = blur(m, sigma)
    return P(lambda n, d: n / np.maximum(d, 1e-4), num, den)


def blend(img, out, a):
    """img*(1-a) + out*a, a là mask 2 chiều; chạy nhiều luồng."""
    return P(lambda x, o, w: x + (o - x) * w[..., None], img, out, a)


def guided(I, p, r, eps):
    """Guided filter (He et al.) với ảnh dẫn xám I: làm mịn nhưng giữ cạnh mạnh (sợi tóc, kẻ mắt, ranh sáng tối)."""
    r = max(1, int(r))
    k = (2 * r + 1, 2 * r + 1)
    bf = lambda x: cv2.boxFilter(x, -1, k, borderType=cv2.BORDER_REFLECT)
    mI = bf(I)
    vI = bf(I * I) - mI * mI
    if p.ndim == 3:
        I3, mI3, vI3 = I[..., None], mI[..., None], vI[..., None]
        mp = bf(p)
        cov = bf(p * I3) - mI3 * mp
        a = cov / (vI3 + eps)
        b = mp - a * mI3
        return bf(a) * I3 + bf(b)
    mp = bf(p)
    a = (bf(p * I) - mI * mp) / (vI + eps)
    b = mp - a * mI
    return bf(a) * I + bf(b)


def _luma1(rgb):
    return rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114


def luma(rgb):
    return P(_luma1, rgb)


def smoothstep(a, b, x):
    def f(v):
        t = np.clip((v - a) / (b - a), 0, 1)
        return t * t * (3 - 2 * t)
    if isinstance(x, np.ndarray) and x.ndim >= 2:
        return P(f, x)
    return f(x)


def _resize_labels(lab, shape):
    if lab.shape == shape:
        return lab
    return cv2.resize(lab, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST)


def _resize_f(m, shape):
    if m.shape == shape:
        return m
    return cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


def _morph_roi(m, op, ker):
    """morphologyEx chỉ trên khung bao quanh vùng có giá trị (+ lề bằng cỡ nhân): mặt nhỏ trong ảnh lớn thì
    không phải quét cả ảnh 33MP. Kết quả y hệt quét cả ảnh với mask nhị phân (ngoài khung toàn 0)."""
    bx, by, bw, bh = cv2.boundingRect(m)
    if bw == 0 or bh == 0:
        return np.zeros_like(m)
    h, w = m.shape[:2]
    pad = max(ker.shape) + 8
    y0, y1 = max(0, by - pad), min(h, by + bh + pad)
    x0, x1 = max(0, bx - pad), min(w, bx + bw + pad)
    out = np.zeros_like(m)
    out[y0:y1, x0:x1] = cv2.morphologyEx(np.ascontiguousarray(m[y0:y1, x0:x1]), op, ker)
    return out


# ---------------- mask ----------------
class Masks:
    def __init__(self, an, shape, p, img=None):
        self.shape = shape
        self.ox = self.oy = 0
        sc = shape[1] / an.size[1]
        self.scale = sc
        self.fw = an.face_width(sc)
        self.faces = an.faces
        lab = _resize_labels(an.labels, shape) if an.faces else None
        self.lab = lab
        fw = max(self.fw, 1)
        feather = max(1.0, fw * 0.012)
        if lab is None:
            self.skin = None
            return
        isin = lambda *ids: label_in(lab, ids)
        hard = isin(SKIN, NOSE, NECK, L_EAR, R_EAR).astype(np.float32)
        # bỏ viền sát mắt/lông mày/môi để không làm nhòe đường nét
        feat = isin(L_BROW, R_BROW, L_EYE, R_EYE, EYE_G, U_LIP, L_LIP, MOUTH, HAIR, HAT).astype(np.uint8)
        k = max(3, int(fw * 0.02) | 1)
        feat_d = cv2.dilate(feat, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        hard *= (1 - feat_d)
        # giữ hàng mi: mắt nhắm / nhìn xuống thì AI tách mặt hay coi mi là da
        self.lash = self._lash_guard(an, shape, img, fw) if img is not None else None
        if self.lash is not None:
            hard *= (1 - self.lash)
        if p['body_skin'] > 0:
            body = self._body_skin(an, shape, hard, feat_d)
            # độ mạnh trên người chuyển dần từ mức của mặt sang mức "Da toàn thân" (không còn vệt ở cổ)
            wgt = p['body_skin'] / 100.0
            far = cv2.distanceTransform((hard < 0.5).astype(np.uint8), cv2.DIST_L2, 5)
            ramp = wgt + (1 - wgt) * np.exp(-far / max(4.0, fw * 0.6))
            hard = np.maximum(hard, body * ramp)
        self.skin_hard = (hard > 0.5).astype(np.float32)
        self.skin = np.clip(blur(hard, feather), 0, 1)
        self.eyes = np.clip(blur(isin(L_EYE, R_EYE).astype(np.float32), feather * 0.7), 0, 1)
        self.lips = np.clip(blur(isin(U_LIP, L_LIP).astype(np.float32), feather), 0, 1)
        self.mouth = isin(MOUTH).astype(np.float32)
        # tai và mép tai giáp má: nhiều nếp gấp, bóng sâu, tóc mai -> KHÔNG làm mịn / vá mụn / san sáng tối ở đây
        # (trước đây tai tính chung là da nên bị là phẳng thành một cục bệt)
        ear = isin(L_EAR, R_EAR).astype(np.uint8)
        if ear.any():
            ke = max(3, int(fw * 0.05) | 1)
            ear = _morph_roi(ear, cv2.MORPH_DILATE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ke, ke)))
            self.ear = np.clip(blur(ear.astype(np.float32), max(1.5, fw * 0.02)), 0, 1)
        else:
            self.ear = np.zeros(shape, np.float32)
        self.skin_tex = self.skin * (1 - self.ear)          # mask cho các phép làm phẳng vân / gồ ghề
        # cả gương mặt (da + nét mặt), viền mềm: dùng cho Sáng mặt
        fa = isin(SKIN, NOSE, L_EYE, R_EYE, L_BROW, R_BROW, U_LIP, L_LIP, MOUTH, EYE_G).astype(np.uint8)
        kc = max(5, int(fw / 10) | 1)
        fa = _morph_roi(fa, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc, kc)))
        self.face_all = np.clip(blur(fa.astype(np.float32), max(2.0, fw / 30)), 0, 1)
        self.fly_region = self.fly_hair = None
        if p.get('flyaway', 0) > 0:
            # vùng da "liền" của mặt/cổ: đóng các lỗ hẹp do sợi tóc cắt ngang (khối tóc chính không bị lấp)
            core = isin(SKIN, NOSE, NECK).astype(np.uint8)
            k = max(5, int(fw / 16) | 1)
            closed = _morph_roi(core, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
            kf = max(3, int(fw * 0.035) | 1)
            feat2 = cv2.dilate(isin(L_BROW, R_BROW, L_EYE, R_EYE, EYE_G, U_LIP, L_LIP, MOUTH).astype(np.uint8),
                               cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kf, kf)))
            reg = closed * (1 - feat2)
            # chỉ sợi MẢNH: phần tóc dày (lọn, mái) bị loại bằng phép mở hình thái
            hairm = isin(HAIR, HAT).astype(np.uint8)
            kt = max(5, int(fw * 0.022) | 1)
            thick = _morph_roi(hairm, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kt, kt)))
            thick = cv2.dilate(thick, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kf, kf)))
            reg = reg * (1 - thick)
            self.fly_region = reg.astype(np.float32)
            self.fly_hair = (reg * hairm).astype(np.float32)

    def _lash_guard(self, an, shape, img, fw):
        """Vùng quanh mỗi mắt (theo điểm mốc): tìm nét tối mảnh (mi, viền mí) và loại khỏi mask da."""
        h, w = shape
        sc = self.scale
        zone = np.zeros((h, w), np.float32)
        for f in an.faces:
            lm = f['lm'] * sc
            bw = f['box'][2] * sc
            (x1, y1), (x2, y2) = lm[0], lm[1]
            ang = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            for ex, ey in lm[:2]:
                cv2.ellipse(zone, (int(ex), int(ey + bw * 0.03)), (int(bw * 0.17), int(bw * 0.10)), ang, 0, 360, 1.0, -1)
        if zone.max() == 0:
            return None
        ys, xs = np.nonzero(zone)
        y0, y1_, x0, x1_ = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        Y = blur(luma(img[y0:y1_, x0:x1_]).astype(np.float32), max(0.6, fw * 0.003))   # bớt nhiễu hạt
        k = max(5, int(fw * 0.05) | 1)
        bh = cv2.morphologyEx(Y, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        lash = smoothstep(0.02, 0.06, bh / max(0.05, float(np.percentile(Y, 70))) * 0.5)
        kd = max(3, int(fw * 0.012) | 1)
        lash = cv2.dilate(lash, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kd, kd)))
        out = np.zeros((h, w), np.float32)
        zf = blur(zone[y0:y1_, x0:x1_], max(1.5, fw * 0.02))
        out[y0:y1_, x0:x1_] = blur(lash, max(1.0, fw * 0.006)) * zf
        return np.clip(out, 0, 1)

    def bbox(self, margin):
        ys, xs = np.nonzero(self.skin > 0.01)
        if len(ys) == 0:
            return None
        h, w = self.shape
        m = int(margin)
        return max(0, ys.min() - m), min(h, ys.max() + m + 1), max(0, xs.min() - m), min(w, xs.max() + m + 1)

    def crop(self, y0, y1, x0, x1):
        import copy
        c = copy.copy(self)
        for k in ('skin', 'skin_hard', 'skin_tex', 'ear', 'eyes', 'lips', 'mouth', 'fly_region', 'fly_hair', 'face_all'):
            v = getattr(self, k, None)
            if v is not None:
                setattr(c, k, v[y0:y1, x0:x1])
        c.shape = (y1 - y0, x1 - x0)
        c.ox, c.oy = x0, y0
        return c

    def _body_skin(self, an, shape, face_skin, feat):
        """Da toàn thân: lấy màu da mặt làm mẫu, tìm vùng giống trong mask người."""
        rgb = an._rgb8
        lab_small = cv2.resize(face_skin, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST) > 0.5
        if lab_small.sum() < 200:
            return np.zeros(shape, np.float32)
        ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb).astype(np.float32)
        s = ycc[lab_small][:, 1:]
        mu = s.mean(0)
        cov = np.cov(s.T) + np.eye(2) * 4
        inv = np.linalg.inv(cov)
        d = ycc[..., 1:] - mu
        md = np.einsum('...i,ij,...j->...', d, inv, d)
        # nới ngưỡng màu: vùng da hơi đỏ / hơi tối vẫn được nhận (trước đây mask loang lổ nên da sửa không đều)
        prob = np.exp(-0.5 * md / 6.0)
        person = an.person()
        prob = prob * smoothstep(0.3, 0.7, person)
        lab = an.labels
        bad = label_in(lab, (HAIR, HAT, CLOTH, L_EYE, R_EYE, L_BROW, R_BROW, U_LIP, L_LIP, MOUTH, EYE_G))
        prob[bad] = 0
        fws = max(8.0, an.face_width(rgb.shape[1] / an.size[1]))
        # lấp lỗ: mảng da liền một khối, mép mềm
        core = (prob > 0.25).astype(np.uint8)
        kc = max(5, int(fws / 6) | 1)
        core = cv2.morphologyEx(core, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc, kc)))
        core = cv2.morphologyEx(core, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        # chỉ giữ mảng da nối liền với cổ/mặt, hoặc mảng rất giống màu da (tay, chân tách rời)
        n, cc = cv2.connectedComponents(core)
        face_d = cv2.dilate((lab_small > 0).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc, kc)))
        keep = np.zeros(n, bool)
        touch = np.unique(cc[(face_d > 0) & (core > 0)])
        keep[touch] = True
        if n > 1:
            sums = np.bincount(cc.ravel(), weights=prob.ravel(), minlength=n)
            cnt = np.maximum(np.bincount(cc.ravel(), minlength=n), 1)
            keep |= (sums / cnt) > 0.6
        keep[0] = False
        core = keep[cc].astype(np.uint8)
        solid = core.astype(np.float32) * smoothstep(0.3, 0.7, person)
        # bỏ vải trắng / xám (ít sắc độ) mà phép lấp lỗ lỡ nối vào
        crs = blur(ycc[..., 1] - 128, max(2.0, fws / 5))    # đo theo mảng lớn, không theo từng điểm
        mu_cr = max(4.0, mu[0] - 128)
        solid *= smoothstep(0.1, 0.4, crs / mu_cr)
        # bỏ vải tối màu gần màu da (áo đỏ đậm, nhung…): sáng kém hẳn da mặt
        mu_y = max(20.0, float(ycc[..., 0][lab_small].mean()))
        yb = blur(ycc[..., 0], max(2.0, fws / 8))
        solid *= smoothstep(0.28, 0.5, yb / mu_y)
        solid[bad] = 0
        solid = np.clip(blur(solid, max(1.5, fws / 30)), 0, 1)
        return _resize_f(solid.astype(np.float32), shape)


# ---------------- các bước da ----------------
def _blemish(img, M, amt):
    fw = M.fw
    s1 = max(0.8, fw / 400)
    s2 = max(2.0, fw / 45)
    Y = luma(img)
    core = cv2.erode(M.skin_hard, np.ones((3, 3), np.uint8)) * (M.ear < 0.05)
    d = blur(Y, s2) - blur(Y, s1 * 1.2)          # đốm tối hơn xung quanh
    thr = 0.012 + (1 - amt) * 0.05
    # vùng cấm: cánh mũi/lỗ mũi và khóe miệng (tối tự nhiên, không phải mụn)
    guard = np.zeros(core.shape, np.uint8)
    for f in M.faces:
        lm = f['lm'] * M.scale - np.array([M.ox, M.oy], np.float32)
        bw = f['box'][2] * M.scale
        nx, ny = lm[2]
        cv2.ellipse(guard, (int(nx), int(ny + bw * 0.04)), (int(bw * 0.2), int(bw * 0.12)), 0, 0, 360, 1, -1)
        for mx_, my_ in lm[3:5]:
            cv2.circle(guard, (int(mx_), int(my_)), int(bw * 0.06), 1, -1)
    # sợi tóc vắt qua da không phải mụn: loại trước khi tìm đốm
    line = _lines(Y, s1, s2)
    hairy = cv2.dilate((line > 0.25).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(s2) | 1),) * 2))
    spot = ((d > thr) & (core > 0) & (guard == 0) & (hairy == 0)).astype(np.uint8)
    # bỏ các mảng lớn (bóng đổ, nếp cằm...) chỉ giữ đốm nhỏ
    n, cc, stats, _ = cv2.connectedComponentsWithStats(spot, connectivity=8)
    max_area = (fw / 14) ** 2
    keep = np.zeros(n, np.uint8)
    area = stats[1:, cv2.CC_STAT_AREA].astype(np.float32)
    bw_, bh_ = stats[1:, cv2.CC_STAT_WIDTH], stats[1:, cv2.CC_STAT_HEIGHT]
    fill = area / np.maximum(bw_ * bh_, 1)
    elong = np.maximum(bw_, bh_) / np.maximum(np.minimum(bw_, bh_), 1)
    keep[1:] = (area <= max_area) & (np.maximum(bw_, bh_) <= fw / 10) & (elong < 2.6) & (fill > 0.35)
    spot = keep[cc]
    k = max(3, int(s2 * 0.8) | 1)
    spot = cv2.dilate(spot, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(np.float32)
    spot *= M.skin_hard * (1 - M.ear)
    if spot.max() == 0:
        return img
    clean = M.skin_hard * (1 - spot)
    low = mblur(img, clean, s2 * 1.2)
    bl = blur(img, s1)
    a = np.clip(blur(spot, s1 * 1.5), 0, 1)
    # healed = low + (img - blur): giữ hạt/vân da
    return P(lambda x, lo, b, w: x + (lo + x - b - x) * w[..., None], img, low, bl, a)


def _soft_keep(v, lo, hi):
    """Hệ số giữ lại theo biên độ: lệch nhỏ (gồ ghề da) -> 0, lệch lớn (sợi tóc, đường nét) -> 1."""
    return smoothstep(lo, hi, np.abs(v))


def _lines(Y, s1, s2, keep_short=False):
    """Nhận nét dài mảnh (sợi tóc, lông mi lạc) bằng tensor cấu trúc: hướng đồng nhất + đủ tương phản.
    Lỗ chân lông, hạt nhũ, mụn là chấm tròn -> không có hướng -> không bị bảo vệ."""
    best = None
    for k in (1.0, 2.0):                          # hai cỡ: sợi tơ mảnh và lọn tóc nhỏ
        sg = max(0.8, s1 * 1.3 * k)
        g = blur(Y, sg)
        hxx = cv2.Sobel(g, cv2.CV_32F, 2, 0, ksize=3)
        hyy = cv2.Sobel(g, cv2.CV_32F, 0, 2, ksize=3)
        hxy = cv2.Sobel(g, cv2.CV_32F, 1, 1, ksize=3)

        def rg(a, b, c, prev, sg=sg):
            tmp = np.sqrt((a - b) ** 2 + 4 * c * c)
            l1 = 0.5 * (a + b + tmp)
            l2 = 0.5 * (a + b - tmp)
            # sợi tóc tối trên da: trị riêng lớn DƯƠNG (rãnh), trị riêng kia nhỏ (dạng dải, không phải chấm)
            r = np.maximum(l1 - 2.0 * np.abs(l2), 0) * (sg * sg)
            return r if prev is None else np.maximum(prev, r)
        best = P(rg, hxx, hyy, hxy, best)
    ref = blur(P(lambda b: b * b, best), max(4.0, s2 * 1.5))

    def mk(b, r):
        r = np.sqrt(r) + 1e-5
        t1 = np.clip((b / r - 1.3) / 1.1, 0, 1)
        t2 = np.clip((b - 0.003) / 0.006, 0, 1)
        return (t1 * t1 * (3 - 2 * t1)) * (t2 * t2 * (3 - 2 * t2))
    m = P(mk, best, ref)
    # chỉ giữ nét đủ DÀI (sợi tóc); các vệt ngắn của vân da bỏ đi
    if keep_short:
        return np.clip(m, 0, 1).astype(np.float32)
    b = (m > 0.3).astype(np.uint8)
    b = cv2.dilate(b, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    n, cc, st, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
    if n > 1:
        span = np.maximum(st[1:, cv2.CC_STAT_WIDTH], st[1:, cv2.CC_STAT_HEIGHT])
        ok = np.zeros(n, np.float32)
        ok[1:] = span >= max(12, s2 * 1.6)
        m = m * ok[cc]
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    return np.clip(blur(m, max(0.8, s1)) * 1.3, 0, 1).astype(np.float32)


def _flyaway(img, M, amt):
    """Xóa tóc con: sợi tóc mảnh vắt qua trán/má/cổ -> vá bằng màu da xung quanh + vân da mượn từ cạnh bên."""
    if M.fly_region is None or M.fly_region.max() == 0:
        return img
    fw = M.fw
    s1 = max(0.7, fw / 520)
    s2 = max(2.5, fw / 55)
    Y = luma(img)
    line = _lines(Y, s1, s2, keep_short=True) * M.fly_region
    # ngưỡng kép: hạt giống rõ + phần mờ nối liền (lấy trọn đuôi sợi, không để sót khúc)
    hi_t = 0.6 - 0.3 * amt
    weak = ((line > 0.08) | (M.fly_hair > 0)).astype(np.uint8)
    n, cc = cv2.connectedComponents(weak, connectivity=8)
    if n <= 1:
        return img
    seed = np.zeros(n, np.float32)
    np.maximum.at(seed, cc.ravel(), np.maximum(line, M.fly_hair).ravel())
    ok = (seed > hi_t).astype(np.float32); ok[0] = 0
    st = ok[cc]
    if st.max() == 0:
        return img
    kd = max(3, int(s1 * 3) | 1)                  # nở thêm viền mềm của sợi
    st = cv2.dilate(st, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kd, kd)))
    clean = np.clip(M.fly_region - st, 0, 1).astype(np.float32)
    # chỉ vá trong khung bao quanh các sợi (+ lề đủ cho các phép làm mờ / mượn vân): nhanh hơn nhiều với ảnh lớn
    bx, by, bw_, bh_ = cv2.boundingRect((st > 0).astype(np.uint8))
    pad = int(max(s2 * 1.5, s1 * 7) * 4 + max(5, int(s1 * 11)) * 2 + 16)
    H0, W0 = st.shape
    y0, y1 = max(0, by - pad), min(H0, by + bh_ + pad)
    x0, x1 = max(0, bx - pad), min(W0, bx + bw_ + pad)
    full_img = img
    img, st, clean = img[y0:y1, x0:x1], st[y0:y1, x0:x1], clean[y0:y1, x0:x1]
    # màu nền da: vá nhiều cỡ, cỡ nhỏ ưu tiên (giữ chuyển sáng tối), cỡ lớn lấp sợi to
    fill = None
    wsum = None
    for sg in (s1 * 3, s1 * 7, s2 * 1.5):
        sg = max(1.5, sg)
        den = blur(clean, sg)
        num = blur(img * clean[..., None], sg)
        est = num / np.maximum(den, 1e-4)[..., None]
        w = np.clip(den * 4, 0, 1)
        if fill is None:
            fill, wsum = est * w[..., None], w
        else:
            r = (1 - wsum)[..., None]
            fill = fill + est * r * w[..., None]
            wsum = wsum + (1 - wsum) * w
    fill = fill / np.maximum(wsum, 1e-4)[..., None]
    # vân da: mượn dải mịn từ 4 hướng lệch vài lần bề rộng sợi, chỉ lấy chỗ da sạch
    hi = P(lambda x, b: x - b, img, blur(img, s1))
    Hh = img.shape[0]
    ds = (max(3, int(s1 * 6)), max(5, int(s1 * 11)))
    a = np.clip(blur(st, max(0.8, s1 * 0.8)), 0, 1) * min(1.0, 0.6 + amt)
    rows = np.arange(Hh)

    def heal(x, r0, fl, aa):
        # r0: chỉ số dòng của dải (mảng 1 chiều); mượn vân từ 4 hướng, đúng như np.roll trên cả ảnh
        y0_, y1_ = int(r0[0]), int(r0[-1]) + 1
        acc = np.zeros(x.shape, np.float32)
        wt = np.zeros(x.shape[:2], np.float32)
        for d in ds:
            for ax, sgn in ((0, 1), (0, -1), (1, 1), (1, -1)):
                if ax == 0:
                    idx = (np.arange(y0_, y1_) - sgn * d) % Hh
                    c_, h_ = clean[idx], hi[idx]
                else:
                    c_ = np.roll(clean[y0_:y1_], sgn * d, axis=1)
                    h_ = np.roll(hi[y0_:y1_], sgn * d, axis=1)
                acc += h_ * c_[..., None]
                wt += c_
        tex = acc / np.maximum(wt, 1e-4)[..., None] * np.sqrt(np.clip(wt, 0, 8) / 8)[..., None] * 1.6
        healed = fl + tex
        return (x + (healed - x) * aa[..., None]).astype(np.float32)
    out = full_img.copy()
    out[y0:y1, x0:x1] = P(heal, img, rows, fill, a)
    return out


def _smooth(img, M, smooth, texture):
    """Làm mịn da kiểu "chạy mịn" (24/12/2026, thay bản tách dải có ngưỡng gây loang lổ):
    - nền da = lọc giữ cạnh (guided filter) 2 cỡ: cỡ nhỏ san mảng sần / loang nhỏ, cỡ lớn san mảng loang to.
      Lọc giữ cạnh nên viền mắt, môi, cánh mũi, chân tóc không nhoè, và mịn ĐỀU cả mảng (không chỗ mịn chỗ sần);
    - vân da / lỗ chân lông (dải mịn) trả lại theo thanh Vân da, các chấm quá gắt (hạt chói, chấm đen li ti) được nén;
    - sợi tóc vắt qua mặt giữ nguyên; khối sáng tối lớn của khuôn mặt giữ nguyên (lọc chỉ san chỗ chênh nhỏ).
    """
    fw = M.fw
    s1 = max(0.7, fw / 750)                       # ranh dải mịn: lỗ chân lông
    Y = luma(img)
    k = float(np.sqrt(max(smooth, 0)) * 1.7)       # 18 (mức nút ✦) -> 0.72; 35 -> 1.0; 100 -> 1.7 (mịn sâu)
    amt = min(1.0, k)
    deep = max(0.0, k - 1.0) / 0.7                # phần vượt: san cả mảng loang lớn
    r1, r2 = max(2, int(fw / 45)), max(4, int(fw / 16))
    e1 = (0.025 + 0.06 * amt + 0.03 * deep) ** 2  # chênh sáng dưới ngưỡng này bị san phẳng
    e2 = (0.012 + 0.025 * amt + 0.02 * deep) ** 2
    base = guided(Y, img, r1, e1)
    base = guided(luma(base), base, r2, e2)
    g1 = blur(img, s1)
    line = _lines(Y, s1, max(2.5, fw / 55))       # sợi tóc / nét dài mảnh: không được mờ
    hY = P(lambda x, a: _luma1(x - a), img, g1)
    vv = blur(P(lambda h: h * h, hY), max(3.0, fw / 90))

    def comb(x, a1, bs, ln, h, v, sk):
        high = x - a1
        c = (np.sqrt(v) + 1e-4) * (2.6 - 1.2 * amt)
        nz = np.abs(h) > 1e-5
        gain = np.where(nz, c * np.tanh(h / c) / np.where(nz, h, 1), 1.0)
        tex = gain * texture * (1 - 0.75 * amt - 0.1 * deep)   # vân còn lại nhẹ, không thành da nhựa
        smooth_px = bs + high * tex[..., None]
        out = x + (smooth_px - x) * amt
        w = sk * (1 - ln)
        return (x + (out - x) * w[..., None]).astype(np.float32)
    return P(comb, img, g1, base, line, hY, vv, M.skin_tex)


def _even(img, M, amt):
    fw = M.fw
    m = np.maximum(M.skin_hard, 1e-3)
    t1 = mblur(img, m, max(3.0, fw / 22))
    t2 = mblur(img, m, max(6.0, fw / 7))
    ycc1 = cv2.cvtColor(t1, cv2.COLOR_RGB2YCrCb)
    ycc2 = cv2.cvtColor(t2, cv2.COLOR_RGB2YCrCb)
    kk = np.array([0.08, 1.0, 1.0], np.float32) * np.float32(amt * 0.8)   # giữ khối sáng tối của mặt, chỉ đều MÀU

    def f(x, a1, a2, sk):
        ycc = cv2.cvtColor(x, cv2.COLOR_RGB2YCrCb) + (a2 - a1) * kk * sk[..., None]
        return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB)
    return P(f, img, ycc1, ycc2, M.skin)


def _shine(img, M, amt):
    fw = M.fw
    Y = luma(img)
    loc = mblur(Y, np.maximum(M.skin_hard, 1e-3), max(4.0, fw / 10))
    hi = P(lambda y, l: np.maximum(0, y - l - 0.02) * smoothstep(0.45, 0.85, y), Y, loc)
    hi = blur(hi, max(1.0, fw / 120))
    return P(lambda x, y, h, sk: x * np.clip(1 - amt * 0.9 * h * sk / np.maximum(y, 1e-3), 0.5, 1)[..., None],
             img, Y, hi, M.skin)


def _dark_circle(img, M, amt):
    fw = M.fw
    sc = M.scale
    h, w = M.shape
    zone = np.zeros((h, w), np.float32)
    for f in M.faces:
        lm = f['lm'] * sc
        bw = f['box'][2] * sc
        for ex, ey in lm[:2]:
            cv2.ellipse(zone, (int(ex - M.ox), int(ey - M.oy + bw * 0.10)), (int(bw * 0.15), int(bw * 0.065)), 0, 0, 360, 1.0, -1)
    if zone.max() == 0:
        return img
    zone = blur(zone, max(1.5, fw / 30)) * M.skin
    m = np.maximum(M.skin_hard, 1e-3)
    s = max(2.0, fw / 40)
    low = mblur(img, m, s)
    ref = mblur(img, m, max(5.0, fw / 12))        # màu má ngay dưới
    def f(x, lo, rf, z):
        lift = np.maximum(0, _luma1(rf) - _luma1(lo))[..., None]
        corr = np.clip(rf - lo, -0.06, 0.06) * np.clip(lift * 12, 0, 1)
        return x + corr * (amt * z)[..., None]
    return P(f, img, low, ref, zone)


def _dnb(img, M, amt):
    """Dodge & burn tự động: làm phẳng các mảng sáng/tối loang cỡ vừa trên da, giữ khối lớn của mặt."""
    fw = M.fw
    Y = luma(img)
    m = np.maximum(M.skin_hard, 1e-3)
    a = mblur(Y, m, max(2.0, fw / 40))
    b = mblur(Y, m, max(5.0, fw / 9))
    def f(x, y, aa, bb, sk):
        dev = np.clip(aa - bb, -0.08, 0.08)
        dev = np.where(dev < 0, dev, dev * 0.5)    # nâng mảng tối mạnh hơn hạ mảng sáng
        Yn = y - dev * amt * 0.85 * sk
        return x * (np.clip(Yn, 0, 1.5) / np.maximum(y, 1e-3))[..., None]
    return P(f, img, Y, a, b, M.skin_tex)


def _face_shadow(img, M, amt):
    """Giảm bóng đổ trên mặt: nâng vùng da tối về gần mức sáng chung của da (giữ một phần khối)."""
    fw = M.fw
    Y = luma(img)
    m = np.maximum(M.skin_hard, 1e-3)
    low = mblur(Y, m, max(4.0, fw / 10))
    sk = M.skin_hard > 0.5
    if sk.sum() < 50:
        return img
    tgt = float(np.percentile(low[sk], 75))
    lift = np.clip(tgt - low, 0, 0.35) * amt * 0.6 * M.skin
    Yn = Y + lift * (1 - Y * 0.3)
    return img * (Yn / np.maximum(Y, 1e-3))[..., None]


def _lift(img, m, s):
    """Nâng sáng kiểu phơi sáng mềm: trung tông sáng lên nhiều, vùng sáng được giữ (không cháy)."""
    return P(lambda x, mm: 1 - np.power(np.clip(1 - x, 0, 1), 1 + s * mm[..., None]), img, m)


def _face_light(img, M, amt):
    """Sáng mặt: như rọi thêm một đèn mềm vào gương mặt (cả mắt, môi), giữ khối sáng tối."""
    m = getattr(M, 'face_all', None)
    if m is None or m.max() == 0:
        return img
    return _lift(img, m, amt * 0.9)


def _skin_bright(img, M, amt):
    """Sáng da: da sáng và trong hơn, bớt vàng xỉn; giữ vân da (chỉ đổi sáng/màu, không làm mờ)."""
    m = M.skin
    def f(x, mm):
        out = 1 - np.power(np.clip(1 - x, 0, 1), 1 + amt * 0.6 * mm[..., None])
        lab = cv2.cvtColor(out, cv2.COLOR_RGB2Lab)
        lab[..., 2] -= np.maximum(lab[..., 2], 0) * (0.22 * amt) * mm          # bớt ngả vàng
        lab[..., 1] -= np.maximum(lab[..., 1] - 12, 0) * (0.10 * amt) * mm     # bớt đỏ ửng quá mức
        return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)
    return P(f, img, m)


def _rosy(img, M, amt):
    """Hồng hào: da có sắc hồng tươi, khỏe (thêm a*, bớt chút b*)."""
    def f(x, m):
        lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
        lab[..., 1] += 6.0 * amt * m
        lab[..., 2] -= 2.0 * amt * m
        return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)
    return P(f, img, M.skin)


def _eye_white(img, M, amt):
    a = M.eyes
    if a.max() == 0:
        return img
    def f(x, aa):
        lab = cv2.cvtColor(x, cv2.COLOR_RGB2Lab)
        t = np.clip((lab[..., 0] - 35) / 25, 0, 1)
        # lòng trắng: sáng hơn tròng đen; tơ máu: a* dương
        w = aa * (t * t * (3 - 2 * t))
        lab[..., 1] -= np.maximum(lab[..., 1], 0) * 0.85 * amt * w
        lab[..., 2] -= np.maximum(lab[..., 2], 0) * 0.4 * amt * w
        lab[..., 0] += 4 * amt * w
        return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)
    return P(f, img, a)


# ---------------- mắt, răng, môi ----------------
def _eyes(img, M, amt):
    a = M.eyes
    if a.max() == 0:
        return img
    fw = M.fw
    s = max(0.8, fw / 250)
    def f(x, b, w):
        sharp = x + (x - b) * 1.5 * amt
        t = np.clip((_luma1(x) - 0.1) / 0.5, 0, 1)
        bright = sharp * (1 + 0.18 * amt * (t * t * (3 - 2 * t)))[..., None]
        return x + (bright - x) * w[..., None]
    return P(f, img, blur(img, s), a)


def _teeth(img, M, amt):
    Y = luma(img)
    mx, mn = img.max(2), img.min(2)
    sat = (mx - mn) / np.maximum(mx, 1e-3)
    m = M.mouth * smoothstep(0.25, 0.45, Y) * (1 - smoothstep(0.25, 0.5, sat))
    m = blur(m, max(1.0, M.fw / 150))
    if m.max() == 0:
        return img
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2Lab)
    lab[..., 2] -= np.maximum(lab[..., 2], 0) * 0.7 * amt * m
    lab[..., 1] -= np.maximum(lab[..., 1], 0) * 0.3 * amt * m
    lab[..., 0] += 6 * amt * m
    return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)


def _lips(img, M, amt):
    a = M.lips
    if a.max() == 0:
        return img
    lab = cv2.cvtColor(img, cv2.COLOR_RGB2Lab)
    g = 1 + 0.6 * amt * a
    lab[..., 1] *= g
    lab[..., 2] *= 1 + 0.3 * amt * a
    return cv2.cvtColor(lab, cv2.COLOR_Lab2RGB)


# ---------------- tóc ----------------
def _hair_mask(img, M, an=None):
    """Mask tóc: vùng tóc AI tách quanh mặt, nối dài theo màu tóc (tóc dài xuống vai, lưng).
    Trả về (mask, (y0, y1, x0, x1)): mask chỉ trong khung bao quanh tóc, để mọi phép tính sau chỉ chạy ở đó."""
    lab = M.lab
    if lab is None:
        return None
    seed = (lab == HAIR)
    fw = max(M.fw, 20)
    H, W = img.shape[:2]
    s = min(1.0, 900 / max(H, W))
    sw, sh = max(8, round(W * s)), max(8, round(H * s))
    sd = cv2.resize(seed.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_NEAREST) > 0
    if sd.sum() < 12:
        return None
    sm = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)
    Lab = cv2.cvtColor(sm, cv2.COLOR_RGB2Lab).reshape(-1, 3)
    pts = Lab[sd.reshape(-1)]
    if len(pts) < 30:
        return None
    mu = pts.mean(0)
    cov = np.cov(pts.T) + np.diag([16.0, 4.0, 4.0])
    ic = np.linalg.inv(cov)
    dlt = Lab - mu
    md = np.einsum('ij,jk,ik->i', dlt, ic, dlt).reshape(sm.shape[:2])
    dist = cv2.distanceTransform((~sd).astype(np.uint8), cv2.DIST_L2, 3)
    grow = (md < 6.0) & (dist < fw * s * 4)              # trong tầm 4 bề rộng mặt quanh tóc trên đầu
    # (1) chỉ trong vùng NGƯỜI: không lan ra ghế, tường, bóng bay... cùng tông màu tóc
    if an is not None:
        try:
            pm = cv2.resize(an.person().astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA)
            kp = max(3, int(fw * s * 0.06) | 1)                      # chừa sợi tóc bay ở mép
            grow &= cv2.dilate((pm > 0.4).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kp, kp))) > 0
        except Exception:
            pass
    # (2) giống DA hơn giống tóc thì không phải tóc (ngực, vai, cổ trong bóng tối)
    labs = cv2.resize(lab.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_NEAREST)
    grow &= ~np.isin(labs, (SKIN, NECK, CLOTH, L_EAR, R_EAR, NOSE))
    skp = Lab[(np.isin(labs, (SKIN, NECK))).reshape(-1)]
    if len(skp) > 30:
        smu = skp.mean(0)
        sic = np.linalg.inv(np.cov(skp.T) + np.diag([16.0, 4.0, 4.0]))
        ds = Lab - smu
        mds = np.einsum('ij,jk,ik->i', ds, sic, ds).reshape(sm.shape[:2])
        grow &= md * 1.5 < mds
    # (3) xa chân tóc thì phải có vân sợi (mảng trơn láng không phải tóc)
    Ys = sm.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
    en = blur(np.abs(Ys - blur(Ys, 1.2)), 3.0)
    ref = float(np.median(en[sd])) if sd.any() else 0.01
    tex = en > max(0.004, ref * 0.35)
    grow &= tex | (dist < fw * s * 0.5)
    cand = (grow | sd).astype(np.uint8)
    n, cc = cv2.connectedComponents(cand)
    keep = np.unique(cc[sd & (cc > 0)])
    msm = np.isin(cc, keep[keep > 0]).astype(np.float32)
    ys, xs = np.nonzero(msm > 0)
    if not len(ys):
        return None
    pad = int(fw * 0.15) + 4
    y0 = max(0, int(ys.min() / s) - pad)
    y1 = min(H, int((ys.max() + 1) / s) + pad)
    x0 = max(0, int(xs.min() / s) - pad)
    x1 = min(W, int((xs.max() + 1) / s) + pad)
    # phóng mask nhỏ lên đúng khung bao (toạ độ ảnh gốc)
    A = np.array([[s, 0, x0 * s - 0.5 * (1 - s)], [0, s, y0 * s - 0.5 * (1 - s)]], np.float32)
    m = cv2.warpAffine(msm, A, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                       borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    np.maximum(m, seed[y0:y1, x0:x1].astype(np.float32), out=m)
    Y = luma(img[y0:y1, x0:x1]).astype(np.float32)
    m = np.clip(guided(Y, m, max(2, fw / 60), 1e-3), 0, 1)                 # mép theo sợi tóc
    # không đụng vào da mặt, cổ, người (bóng tóc trên má, vai)
    if M.skin is not None:
        sk = M.skin[y0:y1, x0:x1]
        if getattr(M, 'face_all', None) is not None:
            sk = np.maximum(sk, M.face_all[y0:y1, x0:x1])
        m *= 1 - np.clip(sk * 1.5, 0, 1)
    return m, (y0, y1, x0, x1)


def _hair(img, M, shine, tone, an=None):
    if M is None:
        return img
    r = _hair_mask(img, M, an)
    if r is None:
        return img
    m, (y0, y1, x0, x1) = r
    full = img
    img = full[y0:y1, x0:x1]
    fw = max(M.fw, 20)
    Y = luma(img).astype(np.float32)
    Yn = Y.copy()
    if shine:
        det = Y - blur(Y, max(1.5, fw / 45))
        Yn = Yn + det * 1.1 * shine
        hy = Y[m > 0.5]
        if hy.size > 100:
            lo, hi = np.percentile(hy[:: max(1, hy.size // 200000)], [55, 97])
            Yn = Yn * (1 + 0.28 * shine * smoothstep(lo, hi + 1e-3, Y))
    out = develop.apply_luma(img, np.maximum(Y, 1e-4), np.clip(Yn, 0, 1))
    if tone < 0:                     # đen sâu: tối hơn, bớt ám nâu đỏ nhưng vẫn giữ chút ấm (không thành xám tro)
        t = -tone
        yy = luma(out)[..., None]
        g = 1 - 0.45 * t * (1 - smoothstep(0.6, 0.95, yy))
        out = (yy + (out - yy) * (1 - 0.35 * t)) * g
    elif tone > 0:                   # nâu sáng: sáng lên giữ màu gốc, ấm nhẹ (không cam gắt)
        yy = luma(out)[..., None]
        lift = 1 + 0.45 * tone * (1 - smoothstep(0.45, 0.9, yy))
        o2 = out * lift
        y2 = luma(o2)[..., None]
        out = y2 + (o2 - y2) * (1 - 0.25 * tone) + tone * 0.035 * y2 * np.array([1.0, 0.45, -0.5], np.float32)
    out = np.clip(out, 0, 1)
    full[y0:y1, x0:x1] = img + (out - img) * m[..., None]       # ghi thẳng (ảnh của bước da là bản sao riêng)
    return full


# ---------------- màu toàn ảnh ----------------
def _global(img, p, skin):
    return develop.apply(img, p, skin)


def _grain(img, p):
    h, w = img.shape[:2]
    big = max(h, w)
    g = p['grain'] / 100
    if g:
        rng = np.random.default_rng(1234)
        f = max(1.0, big / 2400)
        nh, nw = int(h / f), int(w / f)
        n = rng.standard_normal((nh, nw)).astype(np.float32)
        n = cv2.GaussianBlur(n, (0, 0), 0.6)
        n = cv2.resize(n, (w, h), interpolation=cv2.INTER_LINEAR)
        Y = luma(np.clip(img, 0, 1))
        img = img + (n * g * 0.05 * (1 - np.abs(2 * Y - 1) ** 2))[..., None]
    return img


def beme_auto(img, p, an=None):
    """Nút BeSe: một chạm = các nút ✦ đã học từ ảnh anh Đạt giao: cân trắng, cân sáng, da (mịn nhẹ, giữ vân),
    sáng da, mắt · miệng. Giữ nguyên nắn, nền, cắt, logo. p['_raw'] = True nếu là file RAW."""
    from . import autoedit
    q = dict(p)
    q['beauty'] = 0
    for t in ('Cân bằng trắng', 'Ánh sáng', 'Da', 'Sáng da', 'Mắt · Miệng'):
        if t == 'Ánh sáng':
            upd = autoedit._light_learned(img, q, an)      # BeSe giữ sáng của máy ảnh nếu ảnh đã ổn
        else:
            upd, _ = autoedit.group_auto(t, img, q, an)
        q.update(upd)
    q.pop('_raw', None)
    q.pop('_iso', None)
    return q


def auto_params(img, p):
    """Tự động: phơi sáng, tương phản, nhiệt độ/sắc màu từ thống kê ảnh (giữ nguyên các mục khác)."""
    q = dict(p)
    sm = cv2.resize(img, (max(8, img.shape[1] // 4), max(8, img.shape[0] // 4)), interpolation=cv2.INTER_AREA)
    Y = luma(sm)
    med = float(np.median(Y))
    ev = np.log2(0.42 / max(med, 0.02)) / 2.2
    q['exposure'] = int(np.clip(ev / develop.EV_RANGE * 100, -40, 40))
    lo, hi = np.percentile(Y, [2, 98])
    spread = float(hi - lo)
    q['contrast'] = int(np.clip((0.82 - spread) * 120, -20, 35))
    mid = (Y > 0.2) & (Y < 0.85)
    if mid.sum() > 100:
        # chỉ đo các điểm gần trung tính (tường, áo trắng/xám)
        sat = sm.max(2) - sm.min(2)
        neu = mid & (sat < 0.12 * np.maximum(Y, 0.1) + 0.03)
        if neu.sum() >= 0.02 * mid.size:          # ảnh không có vùng trung tính (vd phông đỏ): giữ nguyên màu
            c = [float(np.median(sm[..., i][neu])) for i in range(3)]
            t, ti = develop.wb_from_color(c)
            q['temp'], q['tint'] = int(np.clip(t * 0.8, -30, 30)), int(np.clip(ti * 0.8, -20, 20))
    q['highlights'] = int(np.clip(-(float(np.mean(Y > 0.92)) * 400), -50, 0))
    q['shadows'] = int(np.clip(float(np.mean(Y < 0.08)) * 400, 0, 40))
    return q


def _skin_stage(img, an, p):
    """Các bước da / mắt / miệng trên vùng quanh mặt."""
    out = img.copy()
    if p.get('open_eyes') and p.get('eye_donor'):
        out = openeyes.apply(out, an, p)                # mở mắt trước, rồi mới làm da / mắt trên ảnh đã ghép
    M = Masks(an, img.shape[:2], p, out) if an is not None and an.faces else None
    if M is not None and M.skin is not None and M.fw >= 20:
        bb = M.bbox(M.fw * 0.6)
        if bb is not None:
            y0, y1, x0, x1 = bb
            C = M.crop(y0, y1, x0, x1)
            c = out[y0:y1, x0:x1].copy()
            k = 1 + p['beauty'] / 100             # thanh tổng: −100 tắt hết, 0 giữ nguyên, +100 gấp đôi
            if p['flyaway']:
                c = _flyaway(c, C, p['flyaway'] / 100)
            if p['blemish'] and k:
                c = _blemish(c, C, min(1.0, p['blemish'] / 100 * k))
            if (p['smooth'] and k) or p['texture'] != 0:
                c = _smooth(c, C, min(1.0, p['smooth'] / 100 * k), 1 + p['texture'] / 100)
            if p['even']:
                c = _even(c, C, min(1.2, p['even'] / 100 * k))
            if p['shine']:
                c = _shine(c, C, min(1.0, p['shine'] / 100 * k))
            if p['dark_circle']:
                c = _dark_circle(c, C, p['dark_circle'] / 100 * k)
            if p['dnb']:
                c = _dnb(c, C, min(1.5, p['dnb'] / 100 * k))
            if p['face_shadow']:
                c = _face_shadow(c, C, p['face_shadow'] / 100)
            if p['face_light']:
                c = _face_light(c, C, p['face_light'] / 100)
            if p['skin_bright']:
                c = _skin_bright(c, C, min(1.5, p['skin_bright'] / 100 * k))
            if p['rosy']:
                c = _rosy(c, C, p['rosy'] / 100)
            if p['eyes']:
                c = _eyes(c, C, p['eyes'] / 100)
            if p['eye_white']:
                c = _eye_white(c, C, p['eye_white'] / 100)
            if p['teeth']:
                c = _teeth(c, C, p['teeth'] / 100)
            if p['lips']:
                c = _lips(c, C, p['lips'] / 100)
            out[y0:y1, x0:x1] = c
        if p['hair_shine'] or p['hair_tone']:
            out = _hair(out, M, p['hair_shine'] / 100, p['hair_tone'] / 100, an)
    return out, M


SKIN_GROUPS = ('Tổng', 'Da', 'Sáng da', 'Mắt · Miệng', 'Tóc')
SKIN_KEYS = tuple(k for g, items in GROUPS if g in SKIN_GROUPS for k, *_ in items)


_BG_KEYS = ('bg_mode', 'bg_blur', 'bg_light', 'bg_sat', 'bg_even', 'bg_file')
AI_NR_KEYS = ('ai_nr', 'ai_detail')    # khử nhiễu AI chạy trước mọi bước (nhiễu làm sai cả bước da)
_DEV_KEYS = tuple(k for k in develop.KEYS if k not in ('vignette', 'grain') + AI_NR_KEYS)   # 2 thứ đầu làm sau cùng
STAGE_PX = 4_000_000       # chỉ nhớ từng chặng cho ảnh xem trước; ảnh nét cỡ lớn chỉ nhớ bước da (đỡ tốn RAM)


def _hashable(v):
    return tuple(v) if isinstance(v, list) else v


def render(img, an, p, geom=True, cache=None, progress=None):
    """img: RGB float32 0..1 ở bất kỳ độ phân giải nào; an: Analysis; p: tham số.
    geom=False: bỏ qua cắt/xoay/watermark (màn hình chỉnh khung cắt tự vẽ khung lên ảnh).
    cache: dict của từng ảnh; nhớ kết quả bước da để kéo màu/ánh sáng/nền/nắn không phải tính lại da.
    progress(k, n): báo tiến độ khử nhiễu AI (chạy lâu ở ảnh cỡ gốc)."""
    p = clean_params(p)
    img = denoise_ai.apply(img, p, progress, keep=cache is not None)
    skey = (img.shape, id(img), id(an), tuple(p[k] for k in SKIN_KEYS + AI_NR_KEYS), p.get('eye_donor') or '')
    if cache is not None and cache.get('key') == skey:
        out, M = cache['out'], cache['M']
    else:
        out, M = _skin_stage(img, an, p)
        if cache is not None:
            cache.clear()
            cache.update(key=skey, out=out, M=M)
    # các bước sau bước da cũng được nhớ theo từng chặng: kéo thanh nào thì chỉ tính lại từ chặng đó trở đi
    # (kéo Nắn dáng không phải tính lại nền + màu; kéo Ánh nắng không phải tính lại nền + sáng màu...).
    # Không bước nào sửa thẳng vào ảnh đầu vào, nên dùng chung ảnh đã nhớ được.
    skin = M.skin if M is not None else None
    stages = (
        ('bg', _BG_KEYS, lambda o: background.apply(o, an, p)),
        ('dev', _DEV_KEYS, lambda o: _global(o, p, skin)),
        ('look', ('look', 'look_amt', 'lut_file'), lambda o: looks.apply(o, p)),
        ('sun', ('sun', 'sun_pos'), lambda o: looks.sun(o, p)),
        ('shape', reshape.FACE_KEYS + reshape.BODY_KEYS, lambda o: reshape.apply(np.clip(o, 0, 1).astype(np.float32), an, p)),
    )
    key = skey
    keep = cache is not None and img.shape[0] * img.shape[1] <= STAGE_PX
    for name, keys, fn in stages:
        key = (key, tuple(_hashable(p.get(k)) for k in keys))
        if keep and cache.get(name + '#') == key:
            out = cache[name]
            continue
        out = fn(out)
        if keep:
            cache[name + '#'] = key
            cache[name] = out
    out = _grain(out, p)
    if geom:
        out = geometry.apply(out, p)
        out = develop.vignette(out, p)
        out = watermark.apply(np.clip(out, 0, 1), p)
    return np.clip(out, 0, 1).astype(np.float32)
