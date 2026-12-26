"""Bố cục tự động: xoay thẳng theo đường ngang / đường dọc trong ảnh, rồi đặt khung cắt theo khuôn mặt.

Code viết mới. Quy tắc (nhẹ tay, giống thợ ảnh sửa tay):
- Xoay thẳng chỉ khi trong ảnh có đủ nét thẳng dài (đường chân trời, khung cửa, cột, mép bàn) và lệch 0,3°–8°.
- Cắt giữ ít nhất 82% diện tích, không bao giờ cắt vào mặt, chừa khoảng trên đầu.
- Một người: mắt nằm quanh đường một phần ba trên; người đứng lệch thì đưa về đường một phần ba gần nhất.
- Nhóm người: cả nhóm vào giữa, hàng mắt ở khoảng 38% chiều cao.
- Không có mặt người: chỉ xoay thẳng, giữ khung toàn ảnh.
"""
import math

import cv2
import numpy as np

MIN_AREA = 0.82


def _gray_small(img, side=1024):
    h, w = img.shape[:2]
    s = min(1.0, side / max(h, w))
    g = cv2.cvtColor((np.clip(img, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
    if s < 1:
        g = cv2.resize(g, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    return g, s


def straighten_angle(img, faces_boxes=()):
    """Góc cần xoay (độ, dùng thẳng cho thanh Xoay thẳng) và độ tin cậy 0..1.
    Dò đoạn thẳng (LSD), nét càng dài càng có trọng lượng (bình phương độ dài): đường chân trời, mép bàn, khung cửa.
    Bỏ qua nét nằm trên người (tóc, da, áo là nét cong / nghiêng tự nhiên)."""
    g, s = _gray_small(img)
    h, w = g.shape
    side = max(h, w)
    lsd = cv2.createLineSegmentDetector(0)
    L = lsd.detect(g)[0]
    if L is None:
        return 0.0, 0.0
    L = L.reshape(-1, 4).astype(float)
    ok = np.ones(len(L), bool)
    for (x, y, bw, bh) in faces_boxes:
        x0, x1 = (x - bw * 0.9) * s, (x + bw * 1.9) * s
        y0, y1 = (y - bh * 0.7) * s, (y + bh * 2.6) * s
        cx, cy = (L[:, 0] + L[:, 2]) / 2, (L[:, 1] + L[:, 3]) / 2
        ok &= ~((cx > x0) & (cx < x1) & (cy > y0) & (cy < y1))
    L = L[ok]
    dx, dy = L[:, 2] - L[:, 0], L[:, 3] - L[:, 1]
    ln = np.hypot(dx, dy)
    a = (np.degrees(np.arctan2(dy, dx)) + 90) % 180 - 90          # -90..90
    hor = (np.abs(a) <= 8) & (ln >= 0.06 * side)
    ver = (np.abs(np.abs(a) - 90) <= 8) & (ln >= 0.08 * side)
    dev = np.where(hor, a, np.where(a > 0, a - 90, a + 90))
    wt = ln ** 2 * np.where(hor, 1.0, 0.6)                           # dọc dễ bị phối cảnh chụm, tin ít hơn
    use = hor | ver
    if use.sum() == 0:
        return 0.0, 0.0
    mx = ((L[:, 0] + L[:, 2]) / 2)[use]
    dev, wt, ln = dev[use], wt[use], ln[use]
    bins = np.arange(-8.05, 8.1, 0.1)
    hist, _ = np.histogram(dev, bins, weights=wt)
    hist = np.convolve(hist, np.ones(5) / 5, mode='same')
    mode = float((bins[:-1] + 0.05)[int(np.argmax(hist))])
    near = np.abs(dev - mode) <= 0.5
    isH = hor[use][near]
    long_h = float(ln[near][isH].max()) / side if isH.any() else 0.0
    # đủ bằng chứng: một nét ngang thật dài (chân trời, mép bàn) hoặc ít nhất 2 nét cùng hướng, tổng dài ≥ 0,4 cạnh ảnh
    if not (long_h >= 0.3 or (near.sum() >= 2 and ln[near].sum() >= 0.4 * side)):
        return 0.0, 0.0
    # chỉ có nét dọc: phải là nhiều vật thẳng đứng trải khắp khung (cột, khung cửa), không phải mép một thân người / vật
    if not isH.any() and np.ptp(mx[near]) < 0.2 * w:
        return 0.0, 0.0
    agree = float(wt[near].sum() / wt.sum())
    support = float(ln[near].max() + ln[near].sum() * 0.3) / side      # có ít nhất một nét thật dài
    conf = min(1.0, support / 0.6) * agree
    ang = float(np.average(dev[near], weights=wt[near]))
    return -ang, conf


def _rot_points(pts, deg, W, H):
    """Vị trí điểm sau geometry.rotate (xoay quanh tâm + phóng vừa khung)."""
    if abs(deg) < 1e-3:
        return pts
    a = math.radians(abs(deg))
    s = max((W * math.cos(a) + H * math.sin(a)) / W, (W * math.sin(a) + H * math.cos(a)) / H)
    M = cv2.getRotationMatrix2D((W / 2, H / 2), -deg, s)
    p = np.hstack([pts, np.ones((len(pts), 1))])
    return p @ M.T


def auto_layout(img, an, p, straighten=True):
    """Trả dict cập nhật: rotate (0,1°) + crop_x/y/w/h (phần nghìn), giữ tỉ lệ đang chọn (hoặc tỉ lệ gốc)."""
    from . import geometry
    H, W = img.shape[:2]
    faces = list(an.faces) if an is not None and an.faces else []
    sc = W / an.size[1] if faces else 1.0
    boxes = [tuple(v * sc for v in f['box']) for f in faces]
    upd = {}
    deg = 0.0
    if straighten:
        ang, conf = straighten_angle(img, boxes)
        lim = 5 if boxes else 8                  # ảnh có người: không xoay mạnh (dáng nghiêng thường là chủ ý)
        if conf >= (0.65 if boxes else 0.45) and 0.3 <= abs(ang) <= lim:
            deg = ang
    upd['rotate'] = int(round(deg * 10))
    rv = geometry.ratio_value(p) or (W / H)
    # khung lớn nhất đúng tỉ lệ
    full = geometry.fit_rect((0, 0, 1, 1), rv, W, H)
    # chỉ giữ mặt đáng kể (bỏ mặt người qua đường nhỏ xíu ở nền)
    if boxes:
        big = max(b[2] for b in boxes)
        boxes = [b for b in boxes if b[2] >= 0.45 * big]
        lms = [f['lm'] * sc for f in faces if f['box'][2] * sc >= 0.45 * big]
    if not boxes:
        upd.update(zip(geometry.CROP_KEYS, [int(round(v * 1000)) for v in full]))
        return upd
    # toạ độ mặt sau khi xoay, theo phần 0..1
    pts = []
    for (x, y, bw, bh) in boxes:
        pts += [(x, y), (x + bw, y + bh)]
    eyes = np.array([lm[:2].mean(0) for lm in lms])
    P = _rot_points(np.array(pts, float), deg, W, H) / [W, H]
    E = _rot_points(eyes, deg, W, H) / [W, H]
    fx0, fy0 = P[0::2, 0].min(), P[0::2, 1].min()
    fx1, fy1 = P[1::2, 0].max(), P[1::2, 1].max()
    fh = float(np.median(P[1::2, 1] - P[0::2, 1]))            # chiều cao mặt (phần ảnh)
    ex, ey = float(E[:, 0].mean()), float(E[:, 1].mean())
    group = len(boxes) >= 3
    # hướng nhìn (giáo trình ch.11: hướng nhìn quay vào khoảng không lớn hơn): mũi lệch so với giữa hai mắt
    look = 0.0
    if len(lms) == 1 and len(lms[0]) >= 3:
        le, re_, nose = lms[0][0][:2], lms[0][1][:2], lms[0][2][:2]
        ed = float(np.hypot(*(le - re_))) or 1.0
        look = float((nose[0] - (le[0] + re_[0]) / 2) / ed)
    tv = 0.38 if group else (1 / 3 if fh < 0.35 else 0.40)   # mặt rất to (cận mặt): mắt thấp hơn chút

    def score(x, y, cw, ch, k):
        u, v = (ex - x) / cw, (ey - y) / ch
        if group:
            gx = ((fx0 + fx1) / 2 - x) / cw
            err = (gx - 0.5) ** 2 * 4 + (v - tv) ** 2 * 3
        else:
            if look > 0.12:                                   # nhìn sang phải: đặt người ở 1/3 trái, chừa khoảng thở bên phải
                tu = 1 / 3
            elif look < -0.12:
                tu = 2 / 3
            else:
                tu = 0.5 if abs(u - 0.5) < 0.1 else (1 / 3 if u < 0.5 else 2 / 3)
            err = (u - tu) ** 2 * 3 + (v - tv) ** 2 * 4
        return err + (1 - k * k) * 0.2                       # cắt càng nhiều càng bị trừ điểm

    best, bsc = None, 1e9
    fw0, fh0 = full[2], full[3]
    for k in np.linspace(1.0, math.sqrt(MIN_AREA), 7):
        cw, ch = fw0 * k, fh0 * k
        for x in np.linspace(0, 1 - cw, 25):
            for y in np.linspace(0, 1 - ch, 25):
                # không cắt vào mặt; trên đầu chừa ít nhất 0,45 chiều cao mặt (hoặc tới mép ảnh)
                if fx0 < x + 0.25 * fh * (x > 0) or fx1 > x + cw - 0.25 * fh * (x + cw < 1):
                    continue
                top_room = fy0 - y
                if top_room < min(0.45 * fh, fy0) - 1e-6 or fy1 > y + ch:
                    continue
                err = score(x, y, cw, ch, k)
                if err < bsc:
                    bsc, best = err, (x, y, cw, ch)
    # cải thiện không đáng kể thì giữ toàn khung (tránh cắt vô cớ); khung gốc chấm cùng công thức
    if best is None or score(*full, 1.0) - bsc < 0.004:
        best = full
    upd.update(zip(geometry.CROP_KEYS, [int(round(v * 1000)) for v in best]))
    upd['crop_w'] = max(1, upd['crop_w']); upd['crop_h'] = max(1, upd['crop_h'])
    return upd
