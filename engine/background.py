"""Nền: làm mờ kiểu ống kính, chỉnh sáng/màu nền, thay nền (màu studio hoặc ảnh tự chọn).

Mask người lấy từ ISNet (ảnh phân tích), tinh mép lại bằng guided filter ở độ phân giải cao hơn.
Khi thay nền: tách màu tiền cảnh ở mép tóc (khử màu nền cũ lem vào) rồi mới ghép.
"""
import os

import cv2
import numpy as np

BG_MODES = ['Giữ nền gốc', 'Nền trắng', 'Nền xám studio', 'Nền đen', 'Ảnh nền tự chọn…']
_bg_cache = {}
_mem = {}                  # nhớ tạm cho ảnh xem trước


def needs_person(p):
    return bool(p.get('bg_mode') or p.get('bg_blur') or p.get('bg_light') or p.get('bg_sat') or p.get('bg_even'))


def _guided(I, p, r, eps):
    r = max(1, int(r))
    k = (2 * r + 1, 2 * r + 1)
    bf = lambda x: cv2.boxFilter(x, -1, k, borderType=cv2.BORDER_REFLECT)
    mI, mp = bf(I), bf(p)
    a = (bf(I * p) - mI * mp) / (bf(I * I) - mI * mI + eps)
    b = mp - a * mI
    return bf(a) * I + bf(b)


def _luma(x):
    return x[..., 0] * 0.299 + x[..., 1] * 0.587 + x[..., 2] * 0.114


def alpha_full(img, an):
    """Mask người ở độ phân giải của img, mép được tinh theo ảnh."""
    H, W = img.shape[:2]
    m = an.person().astype(np.float32)
    s = min(1.0, 2400 / max(H, W))
    wh, ww = max(8, round(H * s)), max(8, round(W * s))
    small = cv2.resize(img, (ww, wh), interpolation=cv2.INTER_AREA) if s < 1 else img
    a = cv2.resize(m, (ww, wh), interpolation=cv2.INTER_LINEAR)
    a = _guided(_luma(small), a, max(2, max(wh, ww) / 300), 2e-3)
    a = np.clip((a - 0.08) / 0.84, 0, 1)
    if (wh, ww) != (H, W):
        a = cv2.resize(a, (W, H), interpolation=cv2.INTER_LINEAR)
    return a.astype(np.float32)


def _blur_s(x, sigma):
    """Gaussian nhanh cho sigma lớn (làm ở ảnh nhỏ)."""
    if sigma < 0.5:
        return x
    H, W = x.shape[:2]
    f = max(1.0, sigma / 4)
    sw, sh = max(4, int(W / f)), max(4, int(H / f))
    sm = cv2.resize(x, (sw, sh), interpolation=cv2.INTER_AREA)
    sm = cv2.GaussianBlur(sm, (0, 0), sigma / f)
    return cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)


def _fill_subject(img, a, sigma):
    """Lấp chỗ người đứng bằng màu nền xung quanh (để làm mờ nền không bị quầng màu người)."""
    from .develop import par
    bgm = (a < 0.35).astype(np.float32)
    num = _blur_s(par(lambda x, m: x * m[..., None], img, bgm), sigma)
    den = _blur_s(bgm, sigma)
    fill = par(lambda n, d: n / np.maximum(d, 1e-4)[..., None], num, den)
    out = par(lambda x, f, aa: x + (f - x) * np.clip((aa - 0.1) / 0.3, 0, 1)[..., None], img, fill, a)
    return out, fill


def _normconv(x, w, sigma):
    """Làm mờ chỉ lấy điểm có trọng số w (bỏ qua người): màu phông lấp cả chỗ người đứng, không quầng."""
    from .develop import par
    xw = par(lambda a, b: a * b[..., None], x, w)
    if sigma < 6:
        num = cv2.GaussianBlur(xw, (0, 0), sigma)
        den = cv2.GaussianBlur(w, (0, 0), sigma)
    else:
        num = _blur_s(xw, sigma)
        den = _blur_s(w, sigma)
    return par(lambda n, d: n / np.maximum(d, 1e-3)[..., None], num, den)


def _rs(x, W, H, interp=cv2.INTER_AREA):
    return cv2.resize(x, (W, H), interpolation=interp) if x.shape[1] != W or x.shape[0] != H else x


def even_backdrop(img, a, k):
    """Cân phông studio: đều sáng (hết tối góc, hết loang đèn), đều màu, mờ nếp nhăn và vết bẩn của phông.
    Giữ hạt mịn của phông để không bị bệt như tô màu. a: mask người (1 = người); k: 0..1.
    Các lớp mượt (trường sáng, phông sạch) tính ở ảnh nhỏ; ảnh lớn chỉ còn các phép theo điểm ảnh, chạy nhiều luồng."""
    from .develop import par
    H, W = img.shape[:2]
    big = max(H, W)
    w = np.clip((0.45 - a) / 0.35, 0, 1).astype(np.float32)      # chỉ học từ vùng chắc chắn là phông
    if float(w[::4, ::4].mean()) < 0.05:
        return img
    # ảnh làm việc cho các lớp mượt: cạnh dài ~1600 (sigma nhỏ nhất ở đây là big/45, vẫn mượt sau khi phóng)
    s1 = min(1.0, 1600 / big)
    W1, H1 = max(8, round(W * s1)), max(8, round(H * s1))
    i1, w1 = _rs(img, W1, H1), _rs(w, W1, H1)
    b1 = max(W1, H1)
    # 1) trường sáng/màu mượt của phông (độ loang đèn, tối góc, ám màu)
    field = _normconv(i1, w1, b1 / 14)
    sm = cv2.resize(img, (max(8, W // 8), max(8, H // 8)), interpolation=cv2.INTER_AREA)
    ws = cv2.resize(w, (sm.shape[1], sm.shape[0]), interpolation=cv2.INTER_AREA) > 0.9
    if ws.sum() < 50:
        return img
    # màu phông chuẩn: lấy phần sáng của phông (cân về phía sạch, sáng; không kéo phông trắng thành xám)
    pix = sm[ws]
    ly = _luma(pix)
    lo, hi = np.percentile(ly, [55, 90])
    sel = (ly >= lo) & (ly <= hi)
    target = (pix[sel] if sel.sum() > 20 else pix).mean(axis=0).astype(np.float32)
    gain1 = np.clip(target / np.maximum(field, 0.01), 0.4, 2.5).astype(np.float32)
    mid1 = _normconv(i1 * gain1, w1, b1 / 45).astype(np.float32)
    # 3) vết bẩn, băng dính, chấm nhỏ: lệch hẳn khỏi phông (vượt xa độ nhiễu) thì thay bằng phông sạch.
    #    Vật lớn trong nền (ghế, chân đèn, mép phông) thì giữ nguyên chi tiết, chỉ cân sáng màu. Dò ở ảnh nửa cỡ.
    f2 = 0.5 if big > 3000 else 1.0
    W2, H2 = max(8, round(W * f2)), max(8, round(H * f2))
    i2 = _rs(img, W2, H2)
    w2 = _rs(w, W2, H2)
    g2 = _rs(gain1, W2, H2, cv2.INTER_LINEAR)
    m2 = _rs(mid1, W2, H2, cv2.INTER_LINEAR)
    dev = _luma(i2 * g2 - m2)
    dw = dev[w2 > 0.9]
    if dw.size > 2_000_000:
        dw = dw[:: dw.size // 1_000_000]
    mad = float(np.median(np.abs(dw))) + 1e-4 if dw.size else 1e-3
    odd = np.clip((np.abs(dev) - 6 * mad) / (6 * mad), 0, 1).astype(np.float32)
    n, lab, st, _ = cv2.connectedComponentsWithStats((odd > 0.25).astype(np.uint8), connectivity=8)
    lim = (big * f2 / 35) ** 2                                       # vết nhỏ hơn khoảng 3% cạnh ảnh
    keep = np.zeros(n, np.float32)
    keep[1:] = (st[1:, cv2.CC_STAT_AREA] <= lim) & (np.maximum(st[1:, cv2.CC_STAT_WIDTH], st[1:, cv2.CC_STAT_HEIGHT]) <= big * f2 / 20)
    small = keep[lab]
    large = ((lab > 0) & (small == 0)).astype(np.float32)
    r = max(2, int(big / 800))
    rr = max(1, int(round(r * f2)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rr + 1, 2 * rr + 1))
    stain = np.clip(cv2.GaussianBlur(cv2.dilate(small, ker, iterations=2), (0, 0), r * f2) * 1.6, 0, 1) * w2
    rp = max(4, int(big / 150))
    rq = max(2, int(round(rp * f2)))
    protect = cv2.GaussianBlur(cv2.dilate(large, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rq + 1, 2 * rq + 1))), (0, 0), rp * f2)
    protect = np.clip(protect * 1.5, 0, 1)
    # phóng các lớp mượt về cỡ thật
    gain = _rs(gain1, W, H, cv2.INTER_LINEAR)
    mid = _rs(mid1, W, H, cv2.INTER_LINEAR)
    stain = _rs(stain.astype(np.float32), W, H, cv2.INTER_LINEAR)
    protect = _rs(protect.astype(np.float32), W, H, cv2.INTER_LINEAR)
    # 2) nếp nhăn = dải tần giữa; giữ dải rất mịn (hạt giấy) để phông còn thật
    flat = par(lambda x, g: x * g, img, gain)
    fine = _normconv(flat, w, max(1.2, big / 2500))
    ks = min(1.0, k * 2.5)

    def fuse(x, fl, fi, md, g, pr, sn):
        clean = fl - (fi - md)
        pr = pr[..., None]
        clean = clean * (1 - pr) + fl * pr
        out = x + (clean - x) * k
        # vết bẩn: xóa hẳn ngay cả khi kéo nhẹ; màu lấp khớp với mức cân sáng đang dùng
        fill = md * k + (md / g) * (1 - k)
        sn = (sn * ks)[..., None]
        out = out * (1 - sn) + fill * sn
        return np.clip(out, 0, 1).astype(np.float32)
    return par(fuse, img, flat, fine, mid, gain, protect, stain)


def studio_score(an):
    """0..1: phông có phải phông studio trơn (giấy, vải, tường trơn) không. Dựa vào độ chi tiết của vùng nền."""
    if an is None:
        return 0.0
    m = an.person().astype(np.float32)
    rgb = an._rgb8.astype(np.float32) / 255
    H, W = m.shape
    s = 512 / max(H, W)
    if s < 1:
        rgb = cv2.resize(rgb, (round(W * s), round(H * s)), interpolation=cv2.INTER_AREA)
        m = cv2.resize(m, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_AREA)
    bg = cv2.erode((m < 0.2).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    if bg.mean() < 0.08:
        return 0.0
    Y = _luma(rgb)
    gx = cv2.Sobel(Y, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(Y, cv2.CV_32F, 0, 1, ksize=3)
    edge = float(np.median(np.sqrt(gx * gx + gy * gy)[bg]))         # phông trơn: rất ít cạnh (trung vị: bỏ qua mép phông, đèn)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2Lab)
    hue_spread = float(np.std(lab[..., 1][bg]) + np.std(lab[..., 2][bg]))  # phông một màu: màu ít đổi
    sc = np.clip((0.045 - edge) / 0.025, 0, 1) * np.clip((14 - hue_spread) / 6, 0, 1)
    return float(sc)


def _lens_blur(x, R):
    """Mờ kiểu ống kính (đĩa tròn), làm trong không gian tuyến tính để điểm sáng nở ra tự nhiên."""
    H, W = x.shape[:2]
    f = max(1.0, R / 9)
    sw, sh = max(8, int(W / f)), max(8, int(H / f))
    from .develop import par
    lin = par(lambda v: np.power(np.clip(v, 0, 1), np.float32(2.2)), x)
    sm = cv2.resize(lin, (sw, sh), interpolation=cv2.INTER_AREA)
    r = max(1, int(round(R / f)))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)).astype(np.float32)
    k /= k.sum()
    sm = cv2.filter2D(sm, -1, k, borderType=cv2.BORDER_REFLECT)
    sm = np.power(np.clip(sm, 0, None), 1 / 2.2).astype(np.float32)
    return cv2.resize(sm, (W, H), interpolation=cv2.INTER_LINEAR)


def _studio(H, W, mode):
    if mode == 1:
        return np.full((H, W, 3), 0.96, np.float32)
    if mode == 3:
        return np.full((H, W, 3), 0.035, np.float32)
    # xám studio: sáng ở giữa sau lưng người, tối dần ra mép
    yy, xx = np.mgrid[0:H:max(1, H // 400), 0:W:max(1, W // 400)].astype(np.float32)
    d = np.sqrt(((xx / W - 0.5) / 0.75) ** 2 + ((yy / H - 0.42) / 0.85) ** 2)
    v = 0.50 - 0.20 * np.clip(d, 0, 1.3)
    v = cv2.resize(v, (W, H), interpolation=cv2.INTER_CUBIC)
    return np.stack([v * 1.0, v * 0.99, v * 0.97], 2).astype(np.float32)


def _image_bg(path, H, W):
    key = (path, H, W)
    if key in _bg_cache:
        return _bg_cache[key]
    from . import imageio
    im, _ = imageio.load(path, max(H, W) * 2)
    h, w = im.shape[:2]
    s = max(H / h, W / w)
    im = cv2.resize(im, (max(W, round(w * s)), max(H, round(h * s))),
                    interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
    im = np.ascontiguousarray(im[y0:y0 + H, x0:x0 + W])
    _bg_cache.clear()
    _bg_cache[key] = im
    return im


def apply(img, an, p):
    if an is None or not needs_person(p):
        return img
    H, W = img.shape[:2]
    mode = int(p.get('bg_mode', 0))
    path = p.get('bg_file') or ''
    if mode == 4 and not (path and os.path.isfile(path)):
        mode = 0
    small_img = H * W <= 4_000_000            # ảnh xem trước: nhớ mask người và phông đã cân (kéo sáng/màu nền khỏi tính lại)
    ka = (id(img), id(an), H, W)            # mask tinh mép theo chính ảnh này
    ea = _mem.get(('a', H, W))                     # một bộ (khóa, giá trị) gán một lần: an toàn khi 2 luồng cùng vẽ
    if small_img and ea is not None and ea[0] == ka:
        a = ea[1]
    else:
        a = alpha_full(img, an)
        if small_img:
            _mem[('a', H, W)] = (ka, a, an, img)
    big = max(H, W)
    R = p.get('bg_blur', 0) / 100 * big * 0.018

    if mode == 0:
        bg = img
        if p.get('bg_even'):
            ke = (id(img), id(an), H, W, p['bg_even'])
            ee = _mem.get(('e', H, W))
            if small_img and ee is not None and ee[0] == ke:
                bg = ee[1]
            else:
                bg = even_backdrop(img, a, p['bg_even'] / 100)
                if small_img:
                    _mem[('e', H, W)] = (ke, bg, img, an)        # giữ tham chiếu img, an để id không bị dùng lại
        if R > 0.5:
            filled, _ = _fill_subject(bg, a, max(4.0, R * 1.5))
            bg = _lens_blur(filled, R)
        fg = img
    else:
        bg = _studio(H, W, mode) if mode != 4 else _image_bg(path, H, W)
        if R > 0.5:
            bg = _lens_blur(bg, R)
        # khử màu nền cũ ở mép tóc: F = (I - (1-a)·B_cũ) / a
        _, old = _fill_subject(img, a, big / 60)
        from .develop import par

        def defg(x, o, av):
            aa = np.clip(av, 0.05, 1)[..., None]
            dec = np.clip((x - (1 - aa) * o) / aa, 0, 1)
            ac = np.clip(av, 0, 1)
            edge = (ac * (1 - ac) * 4)[..., None]
            return (x + (dec - x) * edge).astype(np.float32)
        fg = par(defg, img, old, a)

    if p.get('bg_light') or p.get('bg_sat'):
        from .develop import par
        gl = np.float32(2.0 ** (p.get('bg_light', 0) / 100 * 1.2))
        ss = np.float32(1 + p.get('bg_sat', 0) / 100)

        def ls(x):
            x = x * gl
            if ss != 1:
                Y = _luma(x)[..., None]
                x = Y + (x - Y) * ss
            return x.astype(np.float32)
        bg = par(ls, bg)
    from .develop import par
    return par(lambda f, b, aa: f + (b - f) * (1 - aa[..., None]), fg, bg, a)
