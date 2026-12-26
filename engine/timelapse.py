"""BeWe: timelapse từ loạt ảnh chụp liên tục, KHOÁ MẮT con vật (công thức timelapse bói cá, vlog chim tập 85).

- Người dùng chấm mắt trên một hoặc vài ảnh. BeWe dò theo mắt qua cả loạt (so khớp mẫu, tiến và lùi từ mỗi
  điểm chấm; giữa hai điểm chấm thì trộn hai đường dò theo khoảng cách).
- Khoá mắt: khung cắt giữ mắt đứng yên ở TÂM khung (ngang 16:9 và dọc 9:16). Không khoá: giữ khung ảnh gốc. Gần mép ảnh khung
  tự trượt vào trong, độ trượt được làm mượt cho mắt dịch êm chứ không giật.
- Nhịp: N ảnh / giây (mặc định 12), ảnh đầu giữ thêm 1 s, ảnh cuối giữ thêm 1,5 s; video 24 hình / giây.
- Khử nhiễu kiểu video: nlmeans (bản ngang khử ở 1080 rồi phóng 4K + làm nét nhẹ, như tập 85).
- Mỗi ảnh một tiếng màn trập thật (assets/sfx/tieng_chup.wav), nổ đúng lúc đổi ảnh, to nhỏ ngẫu nhiên ±1 dB.
"""
import os
import subprocess
import tempfile
import wave

import cv2
import numpy as np

from engine import ffm, imageio

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLICK = os.path.join(APP_DIR, 'assets', 'sfx', 'tieng_chup.wav')
SHUTTERS_DIR = os.path.join(APP_DIR, 'assets', 'sfx', 'man_trap')


def shutters():
    """Danh sách file tiếng màn trập (01.wav, 02.wav…) theo thứ tự."""
    try:
        return [os.path.join(SHUTTERS_DIR, f) for f in sorted(os.listdir(SHUTTERS_DIR)) if f.lower().endswith('.wav')]
    except OSError:
        return [CLICK] if os.path.exists(CLICK) else []
OUT_FPS = 24
PATCH = 0.015                       # nửa cạnh mẫu dò quanh mắt / cạnh dài ảnh (nhỏ: chỉ đầu con vật, không lẫn nền)
EYE_H = (0.5, 0.5)                  # khoá mắt vào tâm khung (anh Đạt chọn 24/12/2026)
EYE_V = (0.5, 0.5)
V_OVER_H = 0.72                     # bề ngang khung dọc so với khung ngang (tập 85: 720 / 1000)
DN_H = 'scale=1920:1080:flags=area,nlmeans=s=4:p=7:r=15,scale=3840:2160:flags=lanczos,unsharp=5:5:0.4'
DN_V = 'nlmeans=s=3.5:p=7:r=15,unsharp=5:5:0.3'


# ---------------- dò mắt ----------------
def track(grays, anchor, pt, lo=0, hi=None):
    """Dò điểm pt (điểm ảnh) chấm trên khung anchor, từ khung lo tới hi (mặc định cả loạt). Trả về (vị trí, độ tin)."""
    n = len(grays)
    H, W = grays[0].shape[:2]
    r = max(8, int(max(H, W) * PATCH))
    sr = max(r * 3, int(max(H, W) * 0.12))
    pos, conf = [None] * n, [0.0] * n
    pos[anchor], conf[anchor] = (float(pt[0]), float(pt[1])), 1.0

    def patch(g, x, y):
        x, y = int(round(x)), int(round(y))
        x0, y0 = max(0, x - r), max(0, y - r)
        return g[y0:min(H, y + r + 1), x0:min(W, x + r + 1)], x - x0, y - y0

    ref, rox, roy = patch(grays[anchor], *pt)
    big = max(r * 3, int(max(H, W) * 0.12))

    def search(g, t, tx, ty, x0, y0, x1, y1):
        win = g[y0:y1, x0:x1]
        if win.shape[0] <= t.shape[0] or win.shape[1] <= t.shape[1]:
            return None
        res = cv2.matchTemplate(win, t, cv2.TM_CCOEFF_NORMED)
        _, sc, _, loc = cv2.minMaxLoc(res)
        return sc, x0 + loc[0] + tx, y0 + loc[1] + ty

    color = grays[0].ndim == 3

    def hist(p):
        c = p[p.shape[0] // 4:p.shape[0] * 3 // 4, p.shape[1] // 4:p.shape[1] * 3 // 4]   # phần giữa: đầu con vật
        hsv = cv2.cvtColor(np.ascontiguousarray(c), cv2.COLOR_RGB2HSV)
        h = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
        return cv2.normalize(h, h, 1, 0, cv2.NORM_L1)
    ref_h = hist(ref) if color else None

    def ref_score(g, x, y):
        """Độ giống mắt gốc tại (x, y), cả hình lẫn MÀU: chống bám sang nền (dây điện, cành cây) khi con vật bay đi."""
        p, px, py = patch(g, x, y)
        if p.shape != ref.shape:
            return 0.0
        sc = float(cv2.matchTemplate(p, ref, cv2.TM_CCOEFF_NORMED)[0, 0])
        if color:
            d = cv2.compareHist(ref_h, hist(p), cv2.HISTCMP_BHATTACHARYYA)   # 0 giống hệt .. 1 khác hẳn
            sc = min(sc, 1.0 - d) if d > 0.45 else sc
            if d > 0.6:
                sc = -1.0
        return sc

    for step in (1, -1):
        last, tmpl, ox, oy = pos[anchor], ref, rox, roy
        vel = np.zeros(2)
        i = anchor + step
        end_hi = n - 1 if hi is None else hi
        while max(0, lo) <= i <= end_hi:
            g = grays[i]
            px, py = last[0] + vel[0], last[1] + vel[1]       # đoán trước theo đà
            box = (int(max(0, px - sr)), int(max(0, py - sr)), int(min(W, px + sr)), int(min(H, py + sr)))
            cands = [c for c in (search(g, ref, rox, roy, *box), search(g, tmpl, ox, oy, *box)) if c]
            best = None
            for sc, x, y in cands:
                rs = ref_score(g, x, y)
                ok = sc >= 0.5 and rs >= 0.35
                if ok and (best is None or sc + rs > best[0] + best[3]):
                    best = (sc, x, y, rs)
            if best is None:                                   # nhảy xa (lao xuống, cất cánh): tìm cả ảnh bằng mẫu gốc
                c = search(g, ref, rox, roy, 0, 0, W, H)
                if c and c[0] >= 0.6:
                    rs = ref_score(g, c[1], c[2])
                    if rs >= 0.5:
                        best = (c[0], c[1], c[2], rs)
            c = 0.0
            if best:
                nl = (float(best[1]), float(best[2]))
                vel = 0.5 * vel + 0.5 * np.array([nl[0] - last[0], nl[1] - last[1]])
                last, c = nl, min(best[0], max(best[3], 0.0) + 0.3)
                if best[3] >= 0.5:
                    tmpl, ox, oy = patch(g, *last)            # chỉ cập nhật mẫu khi còn giống mắt gốc
            else:
                vel[:] = 0
            pos[i], conf[i] = last, c
            i += step
    return pos, conf


def track_multi(grays, anchors):
    """anchors: {chỉ số khung: (x, y) điểm ảnh}. Trả về mảng (N, 2) vị trí mắt và danh sách khung mất dấu."""
    n = len(grays)
    keys = sorted(anchors)
    # mỗi điểm chấm chỉ dò tới điểm chấm kế bên (xa hơn đã có điểm khác lo) -> nhanh hơn nhiều khi chấm nhiều ảnh
    tr = {}
    for j, k in enumerate(keys):
        lo = keys[j - 1] if j > 0 else 0
        hi = keys[j + 1] if j + 1 < len(keys) else n - 1
        tr[k] = track(grays, k, anchors[k], lo, hi)
    out = np.zeros((n, 2), np.float64)
    lost = []
    for i in range(n):
        before = [k for k in keys if k <= i]
        after = [k for k in keys if k >= i]
        if before and after and before[-1] != after[0]:
            a, b = before[-1], after[0]
            w = (i - a) / (b - a)
            pa, pb = np.array(tr[a][0][i]), np.array(tr[b][0][i])
            ca, cb = tr[a][1][i], tr[b][1][i]
            if ca >= 0.45 and cb < 0.45:
                w = 0.0                                   # đường từ b mất dấu: chỉ tin đường từ a
            elif cb >= 0.45 and ca < 0.45:
                w = 1.0
            elif np.hypot(*(pa - pb)) > 0.03 * max(grays[0].shape[:2]):
                w = 0.0 if i - a <= b - i else 1.0        # hai đường cãi nhau: tin điểm chấm gần hơn
            out[i] = pa * (1 - w) + pb * w
            c = max(ca, cb)
        else:
            k = before[-1] if before else after[0]
            out[i] = tr[k][0][i]
            c = tr[k][1][i]
        if c < 0.45:
            lost.append(i)
    good = np.array([i not in lost for i in range(n)])
    if lost and good.any():                               # khung mất dấu: nội suy giữa hai khung bám được
        f = np.arange(n)
        for k in (0, 1):
            out[~good, k] = np.interp(f[~good], f[good], out[good, k])
    return out, lost


# ---------------- khung cắt ----------------
def _soft(s, sigma=2.0):
    """Độ trượt khi chạm mép: làm mượt theo đúng dấu, rồi giữ ít nhất mức cần ở khung chạm mép.
    Mắt dịch êm vào / ra quanh chỗ chạm mép, các khung xa mép vẫn để mắt đúng giữa."""
    n = len(s)
    if not np.any(s):
        return s
    R = int(3 * sigma)
    kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * sigma ** 2))
    kk /= kk.sum()
    out = s.astype(np.float64)
    for _ in range(3):            # làm mượt nhiều lượt, mỗi lượt giữ mức cần ở khung chạm mép: lên xuống dần, không bậc
        sm = np.convolve(np.pad(out, R, mode='edge'), kk, 'same')[R:-R]
        out = np.where(np.abs(s) > np.abs(sm), s, sm)
    return out


ZOOM_MIN = 0.8                      # khung được thu nhỏ (zoom vào) tối đa còn 80% để giữ mắt giữa khung
# phóng to tối đa khi xuất (quá mức này hình mờ, bể): bản ngang 4K tối đa 2 lần, bản dọc 1080 tối đa 1,25 lần
MAX_UP_H = 2.0
MAX_UP_V = 1.25


def min_zoom(src_w, want_h=True, want_v=True):
    """Cỡ khung nhỏ nhất (phần bề ngang ảnh gốc) để video không bị phóng to quá mức -> không mờ."""
    if not src_w:
        return 0.15
    z = 0.0
    if want_h:
        z = max(z, 3840 / MAX_UP_H / src_w)
    if want_v:
        z = max(z, 1080 / MAX_UP_V / (V_OVER_H * src_w))
    return float(min(1.0, z))


def src_width(path, small_shape=None):
    """Bề ngang ảnh gốc (đã xoay đúng chiều như ảnh nhỏ), chỉ đọc phần đầu file."""
    import os
    w = h = 0
    try:
        from PIL import Image
        with Image.open(path) as im:
            w, h = im.size
    except Exception:
        try:
            import rawpy
            with rawpy.imread(path) as r:
                w, h = r.sizes.width, r.sizes.height
        except Exception:
            return None
    if small_shape is not None:
        sh, sw = small_shape[:2]
        return max(w, h) if sw >= sh else min(w, h)
    return w


def _ramp(d, sigma):
    """d >= 0: lượng cần zoom vào ở từng khung. Làm mượt thành dốc lên / xuống dần (giữ ít nhất mức cần)."""
    if not np.any(d > 0):
        return d
    R = int(3 * sigma)
    kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * sigma ** 2))
    kk /= kk.sum()
    out = d.astype(np.float64)
    for _ in range(4):
        out = np.maximum(d, np.convolve(np.pad(out, R, mode='edge'), kk, 'same')[R:-R])
    return np.maximum(d, out)


ZOOM_SIGMA = 6.0                    # độ êm của zoom: dốc vào / ra trải khoảng 30–40 ảnh


def _smooth_below(t, sigma):
    """Đường cỡ khung êm và luôn <= t: lấy min trượt (rộng 6 sigma) rồi làm mượt Gauss cùng bề rộng."""
    n = len(t)
    if n < 2 or np.allclose(t, t[0]):
        return t.copy()
    R = int(3 * sigma)
    e = np.array([t[max(0, i - R):i + R + 1].min() for i in range(n)])
    kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * sigma ** 2))
    kk /= kk.sum()
    out = np.convolve(np.pad(e, R, mode='edge'), kk, 'same')[R:-R]
    return np.minimum(out, t)


EDGE_PAD = 0.30                     # bù viền: khung được ra ngoài mép ảnh gốc tối đa 30% bề ngang khung


def crops(eye, W, H, cw, aspect, tx, ty, zmin=None, floor=0.0, pad=0.0):
    """pad > 0 (bù viền): coi như ảnh rộng thêm pad × bề ngang khung mỗi phía; phần ngoài mép được lấp bằng nền mờ
    khi cắt (cut). Con vật sát mép ảnh gốc vẫn vào giữa khung."""
    if pad > 0:
        cw = np.minimum(np.broadcast_to(np.asarray(cw, np.float64), (len(eye),)), min(W, H * aspect))
        P = float(pad * cw.max())
        Q = P / aspect
        c = _crops(eye + np.array([P, Q]), W + 2 * P, H + 2 * Q, cw, aspect, tx, ty, zmin, floor)
        c[:, 0] -= P
        c[:, 1] -= Q
        return c
    return _crops(eye, W, H, cw, aspect, tx, ty, zmin, floor)


def _crops(eye, W, H, cw, aspect, tx, ty, zmin=None, floor=0.0):
    """eye: (N, 2) điểm ảnh. Trả về (N, 4) khung x0, y0, w, h (điểm ảnh) giữ mắt ở (tx, ty) của khung.
    Mắt sát mép ảnh (không đủ chỗ để mắt ở giữa): ZOOM VÀO dần ở các ảnh đó rồi zoom ra lại, mắt vẫn giữa khung;
    chỉ khi đã zoom tới giới hạn mới trượt khung (mắt lệch khỏi giữa một chút)."""
    ex, ey = eye[:, 0], eye[:, 1]
    cw = np.minimum(np.broadcast_to(np.asarray(cw, np.float64), ex.shape), min(W, H * aspect))
    fit = np.minimum.reduce([cw,
                             ex / max(tx, 1e-6), (W - ex) / max(1 - tx, 1e-6),
                             aspect * ey / max(ty, 1e-6), aspect * (H - ey) / max(1 - ty, 1e-6)])
    target = np.maximum(np.minimum(cw, fit), cw * (ZOOM_MIN if zmin is None else zmin))
    target = np.maximum(target, min(floor, min(W, H * aspect)))   # không nhỏ hơn mức gây mờ
    cwi = _smooth_below(target, ZOOM_SIGMA)      # zoom vào / ra chậm, đều; không bao giờ rộng hơn mức cần
    cwi = np.maximum(cwi, min(floor, min(W, H * aspect)))
    chi = cwi / aspect
    x0, y0 = ex - tx * cwi, ey - ty * chi
    sx = np.where(x0 < 0, -x0, np.where(x0 + cwi > W, W - (x0 + cwi), 0))
    sy = np.where(y0 < 0, -y0, np.where(y0 + chi > H, H - (y0 + chi), 0))
    x0 = np.clip(x0 + _soft(sx), 0, W - cwi)
    y0 = np.clip(y0 + _soft(sy), 0, H - chi)
    return np.stack([x0, y0, cwi, chi], 1)


def bird_scale(B, n):
    """Hệ số cỡ khung theo cỡ con vật (khung D-FINE): cỡ được làm mượt mạnh để con vật trong video giữ cỡ gần như
    không đổi, hoặc to / nhỏ dần đều. Trả mảng (n,) quanh 1.0 (1.0 = cỡ trung vị của cả loạt)."""
    if B is None or len(B) != n:
        return np.ones(n)
    sz = np.log(np.sqrt(np.maximum(B[:, 2], 1) * np.maximum(B[:, 3], 1)))
    # bỏ nhiễu do cánh xoè / cụp: trung vị trượt 7 ảnh rồi làm mượt Gauss rộng
    m = np.array([np.median(sz[max(0, i - 3):i + 4]) for i in range(n)])
    sig = max(6.0, n / 8)
    R = int(3 * sig)
    kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * sig ** 2))
    kk /= kk.sum()
    sm = np.convolve(np.pad(m, R, mode='reflect' if n > R else 'edge'), kk, 'same')[R:-R]
    f = np.exp(sm - np.median(sm))
    return np.clip(f, 0.75, 1.35)


def smooth_eye(eye, sigma=1.0):
    """Làm mượt nhẹ đường mắt (bớt rung vài điểm ảnh do dò), không làm trễ cú di chuyển lớn."""
    n = len(eye)
    if n < 3:
        return eye
    R = int(3 * sigma)
    kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * sigma ** 2))
    kk /= kk.sum()
    out = eye.copy()
    for c in range(2):
        sm = np.convolve(np.pad(eye[:, c], R, mode='edge'), kk, 'same')[R:-R]
        d = sm - eye[:, c]
        lim = 6.0                                      # chỉ kéo tối đa 6 điểm ảnh (ảnh nhỏ)
        out[:, c] = eye[:, c] + np.clip(d, -lim, lim)
    return out


def _fill_out(im, x0, y0, w, h, hole=None):
    """Vùng cắt ra ngoài mép ảnh (bù viền): phần trong ảnh giữ nguyên, phần ngoài lấp bằng ảnh soi gương qua mép rồi
    làm mờ mạnh. Con vật (hole) được xoá khỏi bản soi gương trước để viền không hiện "con thứ hai"."""
    H, W = im.shape[:2]
    l, t = max(0, -x0), max(0, -y0)
    r, b = max(0, x0 + w - W), max(0, y0 + h - H)
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    sub = im[ay0:ay1, ax0:ax1]
    if sub.shape[0] < 2 or sub.shape[1] < 2:
        return cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
    sh_, sw_ = sub.shape[:2]
    src = sub
    if hole is not None:                               # xoá con vật (vá bằng nền quanh nó) trên bản để soi gương
        hx, hy, hw, hh = hole
        mx, my = 0.35 * hw, 0.35 * hh
        bx0, by0 = int(max(0, hx - mx - ax0)), int(max(0, hy - my - ay0))
        bx1, by1 = int(min(sw_, hx + hw + mx - ax0)), int(min(sh_, hy + hh + my - ay0))
        if bx1 > bx0 and by1 > by0:
            f = 4                                      # vá ở cỡ nhỏ cho nhanh: chỉ dùng làm nền mờ
            u8 = sub if sub.dtype == np.uint8 else (np.clip(sub, 0, 1) * 255).astype(np.uint8)
            sm = cv2.resize(u8, (max(1, sw_ // f), max(1, sh_ // f)), interpolation=cv2.INTER_AREA)
            m = np.zeros(sm.shape[:2], np.uint8)
            m[by0 // f:by1 // f + 1, bx0 // f:bx1 // f + 1] = 255
            sm = cv2.inpaint(sm, m, 3, cv2.INPAINT_TELEA)
            big = cv2.resize(sm, (sw_, sh_), interpolation=cv2.INTER_LINEAR)
            src = big if sub.dtype == np.uint8 else big.astype(np.float32) / 255
    mode = cv2.BORDER_REFLECT_101 if (max(l, r) < sw_ and max(t, b) < sh_) else cv2.BORDER_REPLICATE
    ext = cv2.copyMakeBorder(src, t, b, l, r, mode)
    blur = cv2.GaussianBlur(ext, (0, 0), max(w, h) / 45.0)
    # chỗ nối: dải chuyển dần nằm VẮT QUA mép ảnh (một ít vào trong, một ít ra ngoài) để không hiện đường kẻ dọc.
    # Phía ngoài là ảnh soi gương (đã xoá con vật) mờ dần; phía trong chỉ chạm dải mỏng sát mép (thường là nền).
    band = max(3.0, 0.06 * max(w, h))
    hh_, ww_ = ext.shape[:2]
    yy = np.arange(hh_, dtype=np.float32)[:, None]
    xx = np.arange(ww_, dtype=np.float32)[None, :]
    d = np.full((hh_, ww_), 1e9, np.float32)         # khoảng cách (có dấu) tới mép ảnh thật ở các phía bị thiếu
    if l:
        d = np.minimum(d, xx - l)
    if r:
        d = np.minimum(d, (l + sw_) - 1 - xx)
    if t:
        d = np.minimum(d, yy - t)
    if b:
        d = np.minimum(d, (t + sh_) - 1 - yy)
    m = np.clip((d + band * 0.5) / band, 0, 1)         # 1 = ảnh thật, 0 = nền lấp; chuyển trong dải band quanh mép
    m = m * m * (3 - 2 * m)
    near = cv2.GaussianBlur(ext, (0, 0), max(1.5, band / 6))   # sát mép: soi gương hơi mờ, xa dần thì mờ hẳn
    k2 = np.clip(-d / (band * 2), 0, 1)
    k2 = (k2 * k2 * (3 - 2 * k2))
    if ext.ndim == 3:
        m, k2 = m[..., None], k2[..., None]
    fill = near.astype(np.float32) * (1 - k2) + blur.astype(np.float32) * k2
    inner = cv2.copyMakeBorder(sub, t, b, l, r, cv2.BORDER_REPLICATE)
    out = fill * (1 - m) + inner.astype(np.float32) * m
    return np.clip(out, 0, 255).astype(np.uint8) if im.dtype == np.uint8 else out


def cut(im, c, ow, oh, hole=None):
    """Cắt vùng c = (x, y, w, h) rồi đưa về cỡ ow × oh. Vùng ra ngoài mép ảnh (bù viền) -> lấp nền mờ; hole: khung
    con vật cùng hệ toạ độ, để nền lấp không có bóng con vật."""
    x, y, w, h = c
    x0, y0, w, h = int(round(x)), int(round(y)), int(round(w)), int(round(h))
    if x0 < -1 or y0 < -1 or x0 + w > im.shape[1] + 1 or y0 + h > im.shape[0] + 1:
        sub = _fill_out(im, x0, y0, w, h, hole)
        return cv2.resize(sub, (ow, oh), interpolation=cv2.INTER_AREA if w > ow else cv2.INTER_LANCZOS4)
    x0 = min(max(x0, 0), im.shape[1] - w)
    y0 = min(max(y0, 0), im.shape[0] - h)
    sub = im[y0:y0 + h, x0:x0 + w]
    return cv2.resize(sub, (ow, oh), interpolation=cv2.INTER_AREA if w > ow else cv2.INTER_LANCZOS4)


# ---------------- khử nhiễu + làm nét từng khung (một lần mỗi ảnh) ----------------
def _unsharp(u8, amount):
    b = cv2.GaussianBlur(u8, (5, 5), 0)
    return cv2.addWeighted(u8, 1 + amount, b, -amount, 0)


def noise_sigma(u8, b=24):
    """Độ nhiễu ước lượng (thang 0..255, kênh sáng) theo Immerkær, chia ô b×b và lấy 10% ô phẳng nhất: vân cỏ, lá,
    mặt nước không bị tính là nhiễu (thử thêm nhiễu 3 -> đo ~2, thêm 6 -> ~3,8)."""
    g = cv2.cvtColor(u8, cv2.COLOR_RGB2GRAY).astype(np.float32)
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32)
    r = np.abs(cv2.filter2D(g, -1, k))
    H, W = (r.shape[0] // b) * b, (r.shape[1] // b) * b
    if H < b or W < b:
        return 0.0
    m = r[:H, :W].reshape(H // b, b, W // b, b).mean((1, 3))
    return float(np.sqrt(np.pi / 2) / 6 * np.percentile(m, 10))


def series_noise(files, C, sw, samples=5):
    """Độ nhiễu của cả loạt: đo vùng cắt của 5 ảnh rải đều (đọc nhanh ở cỡ ~2400), lấy trung vị."""
    n = len(files)
    vals = []
    for i in sorted(set(np.linspace(0, n - 1, min(samples, n)).astype(int))):
        try:
            a = imageio.load_thumb(files[i], 2400)
        except Exception:
            continue
        s = a.shape[1] / sw
        x, y, w, h = [int(round(v * s)) for v in C[i]]
        c = a[max(0, y):y + h, max(0, x):x + w]
        if c.size:
            vals.append(noise_sigma((np.clip(c, 0, 1) * 255 + 0.5).astype(np.uint8)))
    return float(np.median(vals)) if vals else 0.0


def denoise_level(sig):
    """Mức khử nhiễu cho cả video (giữ một mức để hình không nhấp nháy): None = ảnh sạch, chỉ lọc nhẹ;
    số = độ mạnh h của Non-local means."""
    if sig < 0.8:
        return None
    return float(np.clip(1.2 * sig + 1.5, 2.5, 9.0))


def finish(u8, kind, denoise=True, size=None, level=None, fast=False):
    """Khử nhiễu ở ĐÚNG CỠ vùng cắt (chưa phóng: nhiễu chưa bị kéo to, chi tiết lông không bị bết) rồi mới phóng tới
    cỡ video (size=(rộng, cao)) + làm nét. level: từ denoise_level(). fast: máy yếu, cửa sổ tìm nhỏ hơn."""
    if denoise:
        if level is None:                        # ảnh sạch (JPEG đã khử nhiễu trong máy / Lightroom): lọc nhẹ, rất nhanh
            u8 = cv2.bilateralFilter(u8, 5, 10, 3)
        else:
            # Non-local means chỉ trên kênh sáng (nhanh gấp đôi bản đủ màu, nhiễu còn lại còn thấp hơn), kênh màu làm
            # mịn nhẹ: nhiễu màu ở ảnh ISO cao chủ yếu là đốm màu lốm đốm, mờ nhẹ là hết
            y = cv2.cvtColor(u8, cv2.COLOR_RGB2YCrCb)
            y[..., 0] = cv2.fastNlMeansDenoising(np.ascontiguousarray(y[..., 0]), None, level, 5, 9 if fast else 11)
            y[..., 1:] = cv2.GaussianBlur(y[..., 1:], (0, 0), 1.2)
            u8 = cv2.cvtColor(y, cv2.COLOR_YCrCb2RGB)
    if size is not None and (u8.shape[1], u8.shape[0]) != tuple(size):
        up = size[0] > u8.shape[1]
        u8 = cv2.resize(u8, tuple(size), interpolation=cv2.INTER_LANCZOS4 if up else cv2.INTER_AREA)
    return _unsharp(u8, (0.35 if kind == 'h' else 0.3) if denoise else (0.25 if kind == 'h' else 0.2))


# ---------------- nhịp + tiếng ----------------
def frame_counts(n, per_sec, hold_start=0.0, hold_end=0.0):
    """Số hình (ở 24 hình/s) cho từng ảnh; cộng dồn để làm tròn không lệch nhịp.
    Không giữ ảnh đầu / cuối (trước 1.8.6 giữ 1 s đầu + 1,5 s cuối: anh Đạt thấy thừa)."""
    d = np.full(n, 1.0 / per_sec)
    d[0] += hold_start
    d[-1] += hold_end
    edges = np.round(np.concatenate([[0], np.cumsum(d)]) * OUT_FPS).astype(int)
    return np.maximum(1, np.diff(edges))


def click_track(counts, path, gain_db=(-1.5, 0.5), src=None):
    """Ghi wav: một tiếng màn trập (file src, mặc định CLICK) đúng lúc mỗi ảnh hiện ra."""
    w = wave.open(src or CLICK)
    sr, ch = w.getframerate(), w.getnchannels()
    s = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, ch).astype(np.float32) / 32768
    w.close()
    if ch == 1:
        s = np.repeat(s, 2, 1)
    env = np.abs(s).max(1)
    on = int(np.argmax(env > env.max() * 0.3))
    s = s[max(on - 48, 0):]                          # tiếng nổ trùng đúng lúc đổi ảnh
    fade = np.linspace(1, 0, min(480, len(s)))[:, None]
    s[-len(fade):] *= fade
    s *= 0.5 / max(float(np.abs(s).max()), 1e-6)
    total = int(counts.sum() / OUT_FPS * sr)
    out = np.zeros((total + len(s), 2), np.float32)
    rng = np.random.default_rng(7)
    f = 0
    for c in counts:
        p = int(round(f / OUT_FPS * sr))
        out[p:p + len(s)] += s * 10 ** (rng.uniform(*gain_db) / 20)
        f += c
    out = np.clip(out[:total], -1, 1)
    o = wave.open(path, 'wb')
    o.setnchannels(2)
    o.setsampwidth(2)
    o.setframerate(sr)
    o.writeframes((out * 32767).astype(np.int16).tobytes())
    o.close()
    return path


# ---------------- cỡ khung đề xuất ----------------
def subject_width(img, pt):
    """Ước bề ngang con vật quanh điểm mắt: vùng NÉT (con vật lấy nét, nền nhoè) nối liền với mắt."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) if img.ndim == 3 else img.astype(np.float32)
    H, W = g.shape
    e = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.0), cv2.CV_32F))
    e = cv2.GaussianBlur(e, (0, 0), max(2.0, W / 400))
    x, y = int(np.clip(pt[0], 0, W - 1)), int(np.clip(pt[1], 0, H - 1))
    r = max(6, W // 120)
    ref = float(e[max(0, y - r):y + r, max(0, x - r):x + r].max())
    bg = float(np.median(e))
    m = (e > bg + 0.25 * (ref - bg)).astype(np.uint8)
    k = max(5, W // 110) | 1                       # bỏ vật mảnh (dây điện, cành nhỏ) dính vào con vật
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lb, st, _ = cv2.connectedComponentsWithStats(m)
    ys, xs = np.nonzero(lb)
    if len(xs) == 0:
        return W * 0.04
    d = (xs - x) ** 2 + (ys - y) ** 2              # mắt có thể nằm sát mép khối: lấy khối gần mắt nhất
    j = int(np.argmin(d))
    if d[j] > (W * 0.03) ** 2:
        return W * 0.04
    k = lb[ys[j], xs[j]]
    bw = st[k, 2]
    return float(np.clip(bw, W * 0.02, W * 0.4))


def suggest_zoom(small, eye, anchor_idx, B=None, src_w=None, want_h=True, want_v=True):
    """Cỡ khung ngang đề xuất (phần của bề ngang ảnh, bội số 5%): con vật chiếm khoảng 1/6 bề ngang khung (thoáng,
    thấy cảnh), khung không lớn tới mức mắt hay phải lệch tâm vì chạm mép ảnh, và KHÔNG nhỏ hơn mức làm video phải
    phóng to quá (min_zoom theo độ phân giải ảnh gốc)."""
    H, W = small[0].shape[:2]
    idx = sorted(anchor_idx) or [0]
    if B is not None and len(B) == len(small):
        bw = float(np.median(np.maximum(B[:, 2], 1)))       # bề ngang khung con vật D-FINE (chắc hơn vùng nét)
    else:
        bw = float(np.median([subject_width(small[i], eye[i]) for i in idx]))
    want = 6.0 * bw
    ex, ey = eye[:, 0], eye[:, 1]
    edge = np.minimum(np.minimum(2 * ex, 2 * (W - ex)), np.minimum(2 * ey, 2 * (H - ey)) * 16 / 9)
    cap = float(np.percentile(edge, 20))           # 80% số khung giữ mắt đúng tâm
    z = max(min(want, cap) / W, min_zoom(src_w, want_h, want_v))
    return float(np.clip(np.ceil(z * 20 - 1e-6) / 20, 0.15, 1.0))


AIM_SMALL, AIM_BIG = 0.20, 0.45     # con vật chiếm < 20% khung: canh GIỮA THÂN; > 45%: canh MẮT


def _box_center(B):
    """Tâm khung con vật, bớt rung do cánh xoè / cụp (trung vị 3 ảnh rồi làm mượt nhẹ)."""
    n = len(B)
    c = B[:, :2] + B[:, 2:4] / 2
    if n >= 3:
        m = c.copy()
        for i in range(1, n - 1):
            m[i] = np.median(c[i - 1:i + 2], 0)
        c = smooth_eye(m, 1.0)
    return c


def aim_points(eye, B, cw, aspect=16 / 9, margin=0.06, lost=None, eye_mode=False):
    """Điểm khung bám theo (tâm khung cắt).
    - Con vật NHỎ trong khung (chim xa, chim sẻ…): mắt chỉ vài điểm ảnh, dò dễ sai, và dù đúng thì thân vẫn lệch hẳn
      sang một bên -> canh GIỮA CON VẬT. Con vật to: canh MẮT. Ở giữa: pha dần (hệ số mượt theo thời gian).
    - Con vật TO (cò, diệc đứng gần): mắt ở chính giữa thì nửa thân bị cắt ra ngoài -> dời tâm vừa đủ để CẢ CON VẬT
      nằm trong khung, mắt vẫn gần giữa nhất có thể. Con vật to hơn cả khung thì canh giữa thân.
    - eye_mode (khách đã chấm mắt): canh mắt cả video. Ảnh MẤT DẤU mắt (lost, mắt chỉ là nội suy) thì canh thân.
    cw: bề ngang khung cắt từng ảnh (điểm ảnh nhỏ), aspect: rộng / cao. Trả (aim (n,2), w (n,) 1 = mắt, 0 = thân)."""
    n = len(eye)
    if B is None or len(B) != n:
        return eye, np.ones(n)
    cw = np.broadcast_to(np.asarray(cw, np.float64), (n,))
    ch = cw / aspect
    c = _box_center(B)
    bw, bh = B[:, 2].astype(np.float64), B[:, 3].astype(np.float64)
    if n >= 3:                                         # cỡ khung con vật cũng nhảy theo cánh: lấy trung vị 3 ảnh
        bw = np.array([np.median(bw[max(0, i - 1):i + 2]) for i in range(n)])
        bh = np.array([np.median(bh[max(0, i - 1):i + 2]) for i in range(n)])
    r = np.maximum(bw / np.maximum(cw, 1), bh / np.maximum(ch, 1))
    w = np.clip((r - AIM_SMALL) / (AIM_BIG - AIM_SMALL), 0, 1)
    # mắt (điểm khách chấm / điểm đã dò) KHÔNG nằm trong khung con vật -> khung con vật đang bám nhầm (bóng dưới
    # nước, con bên cạnh): bỏ khung đó, canh theo mắt
    pad = 0.35
    inside = ((eye[:, 0] >= c[:, 0] - bw * (0.5 + pad)) & (eye[:, 0] <= c[:, 0] + bw * (0.5 + pad)) &
              (eye[:, 1] >= c[:, 1] - bh * (0.5 + pad)) & (eye[:, 1] <= c[:, 1] + bh * (0.5 + pad)))
    w = np.where(inside, w, 1.0)
    if eye_mode:
        w = np.ones(n)
    ls = np.zeros(n, bool)
    if lost is not None and len(lost):                 # mắt mất dấu: tin khung con vật
        ls[[i for i in lost if 0 <= i < n]] = True
        inside = inside | ls
    if n >= 3:
        R = 9
        kk = np.exp(-np.arange(-R, R + 1) ** 2 / (2 * 3.0 ** 2))
        kk /= kk.sum()
        w = np.convolve(np.pad(w, R, mode='edge'), kk, 'same')[R:-R]
    if ls.any():                                       # ảnh mất dấu canh THÂN hẳn, chỉ chuyển dần ở 1-2 ảnh cạnh
        g = np.maximum.reduce([ls.astype(float), 0.6 * np.roll(ls, 1) * (np.arange(n) > 0),
                               0.6 * np.roll(ls, -1) * (np.arange(n) < n - 1),
                               0.25 * np.roll(ls, 2) * (np.arange(n) > 1), 0.25 * np.roll(ls, -2) * (np.arange(n) < n - 2)])
        w = np.minimum(w, 1 - g)
    aim = w[:, None] * eye + (1 - w[:, None]) * c
    # giữ cả con vật trong khung (chừa lề): tâm khung chỉ được nằm trong [mép phải thân - nửa khung, mép trái + nửa]
    for k, (half, size) in enumerate(((cw / 2 * (1 - margin), bw), (ch / 2 * (1 - margin), bh))):
        lo, hi = c[:, k] + size / 2 - half, c[:, k] - size / 2 + half
        fit = lo <= hi
        aim[:, k] = np.where(~inside, aim[:, k], np.where(fit, np.clip(aim[:, k], lo, hi), c[:, k]))
    return smooth_eye(aim, 1.0), w


def frame_boxes(eye, sw, sh, zoom, B=None, lock=True, want_h=True, want_v=True, fixed=False, src_w=None,
                eye_mode=False, lost=None, edge=True):
    """Khung cắt từng ảnh (điểm ảnh nhỏ) cho bản ngang 16:9 và bản dọc 9:16. Dùng chung cho Xem trước và dựng
    video nên xem trước thế nào thì video ra đúng thế ấy.
    fixed: giữ cỡ khung cố định: không tự zoom vào khi mắt sát mép, không co giãn theo cỡ con vật (khung trượt).
    Con vật nhỏ trong khung thì canh giữa thân thay vì mắt (aim_points). eye_mode: khách đã tự chấm mắt trong video
    này -> canh MẮT cả video (khách chấm là muốn mắt vào giữa). edge: bù viền (con vật sát mép ảnh gốc vẫn vào giữa,
    phần khung ra ngoài mép lấp nền mờ)."""
    n = len(eye)
    k = bird_scale(B, n) if (lock and not fixed) else np.ones(n)   # khung to / nhỏ theo cỡ con vật
    ev = eye
    if lock:
        eye = smooth_eye(eye)
        ev, _ = aim_points(eye, B, zoom * sw * V_OVER_H * k, 9 / 16, lost=lost, eye_mode=eye_mode)
        eye, _ = aim_points(eye, B, zoom * sw * k, 16 / 9, lost=lost, eye_mode=eye_mode)
    zm = 1.0 if fixed else None
    # sàn chống mờ (điểm ảnh nhỏ): khung không bao giờ nhỏ hơn mức phải phóng to quá MAX_UP khi xuất
    fh = 3840 / MAX_UP_H / src_w * sw if src_w else 0.0
    fv = 1080 / MAX_UP_V / src_w * sw if src_w else 0.0
    pad = EDGE_PAD if (edge and lock) else 0.0
    CH = crops(eye, sw, sh, zoom * sw * k, 16 / 9, *EYE_H, zmin=zm, floor=fh, pad=pad) if want_h else None
    CV = crops(ev, sw, sh, zoom * sw * V_OVER_H * k, 9 / 16, *EYE_V, zmin=zm, floor=fv, pad=pad) if want_v else None
    return CH, CV


# ---------------- dựng ----------------
def ranges(idx):
    """[3,4,5,9] -> '4–6, 10' (đếm từ 1)."""
    out, i = [], 0
    idx = sorted(idx)
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and idx[j + 1] == idx[j] + 1:
            j += 1
        out.append(f'{idx[i] + 1}' if i == j else f'{idx[i] + 1}–{idx[j] + 1}')
        i = j + 1
    return ', '.join(out)


def load_small(files, progress=None, cancel=None, side=1400, cache=None):
    """Ảnh nhỏ (màu) để dò mắt. cache: dict đường dẫn -> ảnh, đọc rồi thì lần sau không đọc lại."""
    small = [cache.get(f) if cache is not None else None for f in files]
    cnt = [sum(a is not None for a in small)]

    from . import bo_nho

    def one(i):
        if cancel and cancel():
            return
        a = bo_nho.proxy_get(files[i], side)          # proxy lần trước (ảnh không đổi): đọc nhanh từ ổ máy
        if a is None:
            a = (np.clip(imageio.load_thumb(files[i], side), 0, 1) * 255).astype(np.uint8)  # ảnh màu: chim khác nền
            bo_nho.proxy_put(files[i], side, a)
        small[i] = a
        if cache is not None:
            cache[files[i]] = a
        cnt[0] += 1
        if progress:
            progress(cnt[0] - 1, f'Đang dò ảnh {cnt[0]}/{len(files)}')
    todo = [i for i, a in enumerate(small) if a is None]
    if todo:                                          # giải nén JPEG nhả GIL: đọc song song theo số nhân
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers()) as ex:
            list(ex.map(one, todo))
        bo_nho.save()
    if (cancel and cancel()) or any(a is None for a in small):
        return None
    sh, sw = small[0].shape[:2]
    return [g if g.shape[:2] == (sh, sw) else cv2.resize(g, (sw, sh), interpolation=cv2.INTER_AREA) for g in small]


def plan(files, anchors, progress=None, cancel=None, small=None, cache=None, auto=True, det_cache=None):
    """Chỉ dò mắt (nhanh, không ghi video). Nhận diện con vật (D-FINE) trên từng ảnh để mắt chỉ được tìm trong con
    vật. auto: khách chưa chấm thì máy tự chấm mắt ảnh đầu. Trả (mắt (N,2) điểm ảnh nhỏ, khung mất dấu, ảnh nhỏ,
    {chỉ số: (x,y)} điểm mốc đã dùng)."""
    from . import subject
    small = small or load_small(files, progress, cancel, cache=cache)
    if small is None:
        return None, [], None, {}
    sh, sw = small[0].shape[:2]
    idx = {f: i for i, f in enumerate(files)}
    anc = {idx[p]: (x * sw, y * sh) for p, (x, y) in anchors.items() if p in idx}
    B, seen = None, []
    if (anc or auto) and subject.available():
        k0 = min(anc) if anc else None
        B, seen = subject.boxes(small, start=(k0, anc[k0]) if anc else None, progress=progress, cancel=cancel,
                                cache=det_cache, keys=list(files), pins=anc)
        if B is None:
            return None, [], None, {}
        if not seen:
            B = None
    if B is not None:
        B = clean_boxes(B, set(seen))
    if det_cache is not None:
        det_cache['_khung_con_vat'] = B
    if auto and not anc:
        # khách chưa chấm: máy tự chấm mắt ẢNH ĐẦU (chỗ nét nhất, trong con vật) rồi bám theo. Khách đã chấm thì chỉ
        # bám theo điểm khách chấm, máy không tự thêm điểm nào nữa.
        if progress:
            progress(0, 'Đang tự tìm mắt ở ảnh đầu…')
        (x, y), _ = auto_eye(small[0], path=files[0], box=B[0] if B is not None else None)
        anc = {0: (x * sw, y * sh)}
    if not anc:
        return np.tile([sw / 2, sh / 2], (len(files), 1)).astype(np.float64), [], small, {}
    if progress:
        progress(0, 'Đang dò mắt qua cả loạt…')
    eye, lost = track_multi(small, anc)
    if B is not None:
        eye, lost = fix_with_boxes(small, eye, lost, anc, B, seen)
        if subject.eye_available() and seen:
            eye, lost = _bird_eye_pass(files, small, eye, lost, anc, B, seen, progress, cancel, det_cache)
            if eye is None:
                return None, [], None, {}
        eye, lost = despike(eye, lost, anc, B)
    from . import bo_nho
    bo_nho.save()
    return eye, lost, small, anc


def clean_boxes(B, seen, win=3, ratio=2.5):
    """Khung con vật bung to / co nhỏ bất thường một vài ảnh (máy nhận nhầm cả mảng cỏ, cả ảnh…) -> bỏ, nội suy
    từ ảnh bên cạnh. So diện tích với trung vị các ảnh quanh đó (±win)."""
    B = np.array(B, np.float64)
    n = len(B)
    if n < 4:
        return B
    area = np.maximum(B[:, 2] * B[:, 3], 1)
    bad = np.zeros(n, bool)
    for i in range(n):
        nb = [j for j in range(max(0, i - win), min(n, i + win + 1)) if j != i]
        m = np.median(area[nb])
        if area[i] > ratio * m or area[i] < m / ratio:
            bad[i] = True
    if bad.all() or not bad.any():
        return B
    idx = np.arange(n)
    for c in range(4):
        B[bad, c] = np.interp(idx[bad], idx[~bad], B[~bad, c])
    return B


def despike(eye, lost, anc, B, k=0.35):
    """Mắt nhảy 1-2 ảnh sang cánh / đuôi rồi về lại -> khung giật. So từng ảnh với ĐƯỜNG BAY của ảnh hai bên
    (nối thẳng ảnh trước và ảnh sau): lệch quá k cỡ thân con vật, và lệch nhiều hơn quãng chim đi được giữa hai ảnh đó,
    thì kéo về đường bay, coi là mất dấu. Chim bay nhanh thật thì ảnh hai bên cũng đi xa nên không bị sửa.
    Điểm khách chấm giữ nguyên."""
    eye = np.array(eye, np.float64)
    n = len(eye)
    if n < 5:
        return eye, lost
    if B is not None:
        size = np.sqrt(np.maximum(B[:, 2] * B[:, 3], 1))
    else:
        size = np.full(n, 0.05 * max(1.0, float(np.abs(eye).max())))
    keep = set(anc)
    lost = set(lost)
    for span in (1, 2):                               # 1 ảnh lỗi, rồi 2 ảnh lỗi liền nhau
        for i in range(n):
            js = list(range(i, min(n, i + span)))
            if len(js) < span or any(j in keep for j in js):
                continue
            lo, hi = i - 1, i + span
            if lo >= 0 and hi < n:
                pa, pb, t0, t1 = eye[lo], eye[hi], lo, hi
            elif lo < 0 and hi + 1 < n:               # đầu chuỗi: kéo dài đường bay của hai ảnh sau
                pa, pb, t0, t1 = eye[hi], eye[hi + 1], hi, hi + 1
            elif hi >= n and lo - 1 >= 0:             # cuối chuỗi
                pa, pb, t0, t1 = eye[lo - 1], eye[lo], lo - 1, lo
            else:
                continue
            step = np.hypot(*(pb - pa)) / max(1, t1 - t0)
            pred = [pa + (pb - pa) * (j - t0) / (t1 - t0) for j in js]
            dev = [np.hypot(*(eye[j] - p)) for j, p in zip(js, pred)]
            sz = float(np.median(size[max(0, i - 2):min(n, i + span + 2)]))
            if min(dev) > max(k * sz, 1.5 * step):
                for j, p in zip(js, pred):
                    eye[j] = p
                    lost.add(j)
    return eye, sorted(lost)

def _bird_eye_pass(files, small, eye, lost, anc, B, seen, progress, cancel, det_cache):
    from . import bo_nho
    """Mô hình mắt chim chạy trên ảnh gốc từng khung: chọn mắt (trái/phải) gần đường đã dò nhất. Điểm khách chấm
    giữ nguyên. Ảnh mô hình không chắc (< 0,35) giữ kết quả cũ."""
    from . import subject
    n = len(files)
    sw = small[0].shape[1]
    eye = eye.copy()
    seen = set(seen)
    model = {}
    cnt = [0]

    def one(i):
        if cancel and cancel():
            return
        f = files[i]
        key = (f, 'mat', tuple(np.round(B[i]).astype(int)))
        mk = ('mat', key[2], sw)
        if det_cache is not None and key in det_cache:
            r = det_cache[key]
        else:
            r = bo_nho.get(f, mk)                     # lần trước đã tìm mắt ở đúng khung này
            if r is bo_nho.MISSING:
                r = subject.bird_eyes(f, B[i], sw)
                bo_nho.put(f, mk, r)
            if det_cache is not None:
                det_cache[key] = r
        model[i] = r
        cnt[0] += 1
        if progress:
            progress(cnt[0] - 1, f'Đang tìm mắt chim {cnt[0]}/{len(seen)}')
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(workers()) as ex:        # đọc ảnh gốc + mô hình mắt: song song theo số nhân CPU
        list(ex.map(one, sorted(seen)))
    if cancel and cancel():
        return None, []
    good = set()
    # mắt nhìn rõ hơn (độ tin cao hơn) thắng; hai mắt ngang nhau thì lấy mắt gần mắt vừa chọn ở ảnh trước
    order = sorted(range(n), key=lambda i: min(abs(i - k) for k in anc))
    prev = {}
    for i in order:
        r = model.get(i)
        if i in anc or not r:
            continue
        nb = [j for j in (i - 1, i + 1) if j in prev or j in anc]
        p = prev.get(nb[0], anc.get(nb[0])) if nb else eye[i]
        a, b = sorted(r, key=lambda c: -c[2])
        if a[2] - b[2] < 0.15:
            size = max(B[i, 2], B[i, 3], 1)
            a = min(r, key=lambda c: np.hypot(c[0] - p[0], c[1] - p[1]) / size - c[2])
        if a[2] >= 0.3:
            eye[i] = a[:2]
            prev[i] = a[:2]
            good.add(i)
    # ảnh nhảy lệch: vị trí mắt trong khung con vật khác hẳn các ảnh bên cạnh (mà các ảnh đó khớp nhau) -> lấy theo
    # các ảnh bên cạnh. Điểm khách chấm không bị đụng tới.
    rel = np.stack([(eye[:, 0] - B[:, 0]) / np.maximum(B[:, 2], 1), (eye[:, 1] - B[:, 1]) / np.maximum(B[:, 3], 1)], 1)
    bad = []
    for i in range(n):
        if i in anc:
            continue
        nb = [j for j in range(max(0, i - 3), min(n, i + 4)) if j != i]
        if len(nb) < 3:
            continue
        med = np.median(rel[nb], 0)
        spread = np.median(np.abs(rel[nb] - med).sum(1))
        if np.abs(rel[i] - med).sum() > max(0.12, 4 * spread):
            bad.append(i)
    if bad:
        ok = np.array([i for i in range(n) if i not in set(bad)])
        for i in bad:
            u, v = np.interp(i, ok, rel[ok, 0]), np.interp(i, ok, rel[ok, 1])
            eye[i] = (B[i, 0] + u * B[i, 2], B[i, 1] + v * B[i, 3])
            good.discard(i)
    lost = [i for i in lost if i not in good and i not in set(bad)]
    return eye, lost


def workers():
    """Số ảnh xử lý song song khi dựng: theo số nhân CPU, chừa nhân cho máy (OpenCV tự chia luồng bên trong)."""
    from . import perf
    c = os.cpu_count() or 4
    return 2 if perf.LOW else int(np.clip(c // 4, 2, 6))


def _low_priority(procs):
    """Dựng video chạy ở mức ưu tiên thấp hơn bình thường: tận dụng hết CPU lúc máy rảnh, nhưng người dùng mở
    phần mềm khác / lướt web vẫn mượt (Windows tự nhường CPU cho việc của người dùng)."""
    try:
        if os.name == 'nt':
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)          # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(0)
    except Exception:
        pass


def _normal_priority():
    try:
        if os.name == 'nt':
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x20)            # NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def build(files, anchors, out_base, per_sec=12, zoom=0.45, want_h=True, want_v=True, denoise=True, sound=True,
          edit=None, progress=None, cancel=None, lock=True, cache=None, det_cache=None, overlay=None, fixed=False,
          deflicker=True, interp=False, edge=True):
    """files: ảnh theo thứ tự; anchors: {đường dẫn: (x, y) 0..1}; zoom: bề ngang khung ngang / bề ngang ảnh.
    edit(rgb) -> rgb: chỉnh ảnh thêm cho từng khung (khử nhiễu AI, sáng…), có thể None.
    Trả về (danh sách file video, danh sách khung mất dấu mắt)."""
    t_start = _now()                                  # tính cả dò mắt: để báo trước thời gian dựng cho đúng
    n = len(files)
    say = progress or (lambda i, s: None)
    det_cache = {} if det_cache is None else det_cache
    # 1) dò mắt trên ảnh nhỏ (không khoá mắt: giữ nguyên khung ảnh gốc, cắt giữa cho đúng tỉ lệ)
    if not lock:
        anchors, zoom = {}, 1.0
    eye, lost, small, anc = plan(files, anchors, progress, cancel, cache=cache, auto=lock, det_cache=det_cache)
    if small is None:
        return [], []
    sh, sw = small[0].shape[:2]
    B = det_cache.get('_khung_con_vat') if lock else None
    src_w = src_width(files[0], small[0].shape)
    if zoom is None:                                  # chưa chọn tay: dùng cỡ khung đề xuất
        zoom = suggest_zoom(small, eye, sorted(anc), B, src_w, want_h, want_v) if anc else 0.6
    CH, CV = frame_boxes(eye, sw, sh, zoom, B, lock, want_h, want_v, fixed, src_w,
                         eye_mode=bool(set(anchors or {}) & set(files)), lost=lost, edge=edge)
    counts = frame_counts(n, per_sec)
    gains = flicker_gains(small, CH if CH is not None else CV) if deflicker else None
    if interp:
        from . import chen_khung
        interp = chen_khung.available()
    # 2) ghi video qua ffmpeg (ống dữ liệu thô), mỗi bản một tiến trình
    outs, procs = [], []
    tmp = tempfile.mkdtemp(prefix='bewe_')
    snd = sound if isinstance(sound, str) and os.path.exists(sound) else (CLICK if sound else None)
    wav = click_track(counts, os.path.join(tmp, 'chup.wav'), src=snd) if snd and os.path.exists(snd) else None
    specs = []
    if want_h:
        specs.append(('ngang4K', CH, 3840, 2160, 'h'))
    if want_v:
        specs.append(('doc', CV, 1080, 1920, 'v'))
    for tag, C, ow, oh, kind in specs:
        out = f'{out_base}_{tag}_{per_sec}fps.mp4'      # ghi số ảnh/giây vào tên: ..._ngang4K_12fps.mp4
        cmd = [ffm.ffmpeg(), '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{ow}x{oh}',
               '-r', str(OUT_FPS), '-i', '-']
        if wav:
            cmd += ['-i', wav]
        cmd += ffm.video_args() + ['-pix_fmt', 'yuv420p']
        cmd += (['-c:a', 'aac', '-b:a', '192k', '-shortest'] if wav else []) + ['-movflags', '+faststart', out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **ffm.low_priority())
        procs.append((p, C, ow, oh, kind, out))

    from . import perf
    long_s = max(sw, sh)
    src_long = long_s * (src_w / sw) if src_w else None
    HCAP = 1920 if perf.LOW else 2560                 # cỡ làm việc tối đa của bản ngang (khử nhiễu tốn theo điểm ảnh)

    def work_w(C, i, ow, kind):
        """Bề ngang làm việc: cỡ thật của vùng cắt trên ảnh gốc, nhưng không quá cỡ video / mức trần."""
        cap = min(ow, HCAP) if kind == 'h' else ow
        nat = C[i][2] * (src_w / sw) if src_w else ow
        return int(max(64, min(nat, cap)))

    lvl = {}
    if denoise:                                       # một mức khử nhiễu cho cả video (không nhấp nháy)
        say(0, 'Đang đo độ nhiễu ảnh')
        L = denoise_level(series_noise(files, CH if CH is not None else CV, sw))
        lvl = {'h': L, 'v': L}

    def frames_of(i):
        """Đọc 1 ảnh (chỉ đủ độ phân giải cần), cắt ở cỡ thật, khử nhiễu MỘT lần rồi phóng -> khung uint8 từng bản."""
        f = files[i]
        need = max(long_s * work_w(C, i, ow, kind) / max(C[i][2], 1) for _, C, ow, oh, kind, _ in procs) * 1.03
        if src_long:
            need = min(need, src_long)
        im, _ = imageio.load(f, int(need) + 2)
        s = im.shape[1] / sw
        res = []
        for p, C, ow, oh, kind, out in procs:
            ww = work_w(C, i, ow, kind)
            fr = cut(im, C[i] * s, ww, int(round(ww * oh / ow)), None if B is None else B[i] * s)
            if gains is not None:                     # cân sáng / màu theo các ảnh bên cạnh (chống nhấp nháy)
                fr = fr * gains[i]
            if edit is not None:
                fr = edit(fr)
            u8 = (np.clip(fr, 0, 1) * 255 + 0.5).astype(np.uint8)
            u8 = finish(u8, kind, denoise, (ow, oh), lvl.get(kind), perf.LOW)
            if overlay:                                # logo + thông số máy ảnh (chèn sau khử nhiễu để chữ sắc)
                from . import overlay as ov
                u8 = ov.apply(u8, overlay, f)
            res.append(u8)
        return res

    import time as _t
    from concurrent.futures import ThreadPoolExecutor
    t0 = _t.time()
    nw = workers() if edit is None else 1
    ex = ThreadPoolExecutor(nw)
    _low_priority(procs)
    try:
        say(0, f'Đang dựng khung 1/{n}')
        first = frames_of(0)                          # ảnh đầu chạy trước: đo mức nhiễu cho cả video
        futs = {k: ex.submit(frames_of, k) for k in range(1, min(n, nw + 2))}   # đọc trước vài ảnh, không dồn RAM
        for i in range(n):
            if cancel and cancel():
                break
            res = first if i == 0 else futs.pop(i).result()
            if i >= 1 and i + nw + 1 < n:
                futs[i + nw + 1] = ex.submit(frames_of, i + nw + 1)
            if interp and i >= 1:                     # ghi ảnh trước, các khung sau của nó chèn dần sang ảnh này
                _write(procs, prev, counts[i - 1], cancel, res if counts[i - 1] <= 4 else None)
            elif not interp:
                _write(procs, res, counts[i], cancel)
            prev = res
            el = _t.time() - t0
            left = el / (i + 1) * (n - i - 1)
            eta = f' · còn khoảng {int(left // 60)} phút {int(left % 60)} giây' if i >= 1 else ''
            say(i, f'Đang dựng khung {i + 1}/{n}{eta}')
        if interp and not (cancel and cancel()):
            _write(procs, prev, counts[n - 1], cancel)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
        _normal_priority()
        for p, C, ow, oh, kind, out in procs:
            if cancel and cancel():                   # bấm Dừng: tắt ngay ffmpeg, không chờ nó mã hoá nốt
                p.kill()
                p.wait()
                try:
                    os.remove(out)
                except OSError:
                    pass
                continue
            p.stdin.close()
            err = p.stderr.read().decode('utf-8', 'replace')
            if p.wait() != 0 and not (cancel and cancel()):
                raise RuntimeError(err[-300:])
            if cancel and cancel():
                try:
                    os.remove(out)
                except OSError:
                    pass
            else:
                outs.append(out)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    if outs:
        speed_put(n, _now() - t_start, len(specs), interp)
    return outs, lost


def _now():
    import time
    return time.time()


def _write(procs, res, count, cancel, nxt=None):
    """Ghi các khung của một ảnh: khung đầu là ảnh, các khung sau giữ nguyên (hoặc chèn dần sang ảnh kế nếu nxt)."""
    count = int(count)
    for (p, *_), k in zip(procs, range(len(procs))):
        u8 = res[k]
        b = u8.tobytes()
        for j in range(count):
            if cancel and cancel():
                return
            if nxt is not None and j > 0:
                from . import chen_khung
                p.stdin.write(chen_khung.middle(u8, nxt[k], j / count).tobytes())
            else:
                p.stdin.write(b)


# ---------------- cân sáng giữa các ảnh (chống nhấp nháy) ----------------
def flicker_gains(small, C, sigma=2.5):
    """Hệ số nhân màu cho từng ảnh (n, 3): độ sáng từng kênh trong vùng cắt được kéo về đường cong mượt của các ảnh
    bên cạnh. Đổi sáng thật (bay vào bóng râm) vẫn giữ nhưng chuyển dần; lệch đột ngột (mây, máy đo sáng nhảy) bị
    cân lại. Giới hạn ±20% để không làm hỏng màu."""
    n = len(small)
    m = np.zeros((n, 3))
    sw = small[0].shape[1]
    for i, a in enumerate(small):
        x, y, w, h = [int(round(v)) for v in C[i]]
        c = a[max(0, y):y + h, max(0, x):x + w]
        if c.size == 0:
            c = a
        m[i] = c.reshape(-1, 3).mean(0) + 1.0
    if n < 3:
        return np.ones((n, 3), np.float32)
    lm = np.log(m)
    R = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-R, R + 1) / sigma) ** 2)
    k /= k.sum()
    sm = np.stack([np.convolve(np.pad(lm[:, c], R, mode='edge'), k, 'valid') for c in range(3)], 1)
    g = np.exp(sm - lm)
    return np.clip(g, 0.8, 1.25).astype(np.float32)


def edge_count(eye, C, sw, sh, thr=0.25):
    """Số ảnh mắt lệch tâm quá thr (phần khung) VÌ khung đã chạm mép ảnh gốc (con vật sát mép, không dời được)."""
    if C is None:
        return 0
    cx, cy = C[:, 0] + C[:, 2] / 2, C[:, 1] + C[:, 3] / 2
    off = np.maximum(np.abs(eye[:, 0] - cx) / C[:, 2], np.abs(eye[:, 1] - cy) / C[:, 3])
    edge = (C[:, 0] <= 1) | (C[:, 1] <= 1) | (C[:, 0] + C[:, 2] >= sw - 1) | (C[:, 1] + C[:, 3] >= sh - 1)
    return int(((off > thr) & edge).sum())


# ---------------- tốc độ dựng trên máy này (để báo trước thời gian) ----------------
def _speed_file():
    from . import he_may
    return he_may.data_dir('bewe_toc_do.json')


def speed_put(n, secs, nout, interp):
    """Ghi lại giây / ảnh của lần dựng vừa xong (trung bình trượt), riêng cho có / không chèn khung."""
    import json
    try:
        p = _speed_file()
        d = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
        key = f'{nout}{"_chen" if interp else ""}'
        v = secs / max(1, n)
        d[key] = v if key not in d else 0.6 * d[key] + 0.4 * v
        os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(d, open(p, 'w', encoding='utf-8'))
    except Exception:
        pass


def estimate(n, nout=2, interp=False):
    """Ước tính số giây dựng n ảnh (cả dò mắt) theo tốc độ đã đo trên máy này; chưa đo thì đoán theo số nhân."""
    import json
    try:
        d = json.load(open(_speed_file(), encoding='utf-8'))
    except Exception:
        d = {}
    key = f'{nout}{"_chen" if interp else ""}'
    if key in d:
        v = d[key]
    elif str(nout) in d:
        v = d[str(nout)] * (1.6 if interp else 1.0)
    else:
        c = os.cpu_count() or 4
        v = 0.55 * max(1.0, 24 / c) ** 0.6 * (nout / 2 + 0.2) * (1.6 if interp else 1.0)
    return n * v + 3


def fmt_secs(s):
    s = int(round(s))
    return f'{s // 60} phút {s % 60} giây' if s >= 60 else f'{s} giây'


# ---------------- tự tìm mắt (điểm lấy nét) ----------------
def _sony_focus(path):
    """Điểm lấy nét Sony (thẻ FocusLocation 0x2027 trong MakerNote) của file gốc máy ảnh (ARW / JPG chưa qua
    Lightroom). Trả (x, y) 0..1 hoặc None. File đã xuất qua Camera Raw / Lightroom thường mất thẻ này."""
    import struct
    try:
        with open(path, 'rb') as fh:
            data = fh.read(4 << 20)
        if data[:2] == b'\xff\xd8':                     # JPEG: tìm khối APP1 Exif
            i = data.find(b'Exif\x00\x00')
            if i < 0:
                return None
            d = data[i + 6:]
        else:
            d = data                                    # ARW là TIFF
        E = '<' if d[:2] == b'II' else '>'

        def ifd(off):
            n = struct.unpack(E + 'H', d[off:off + 2])[0]
            out = {}
            for k in range(n):
                e = d[off + 2 + 12 * k: off + 14 + 12 * k]
                tag, typ, cnt = struct.unpack(E + 'HHI', e[:8])
                out[tag] = (typ, cnt, e[8:12])
            return out
        i0 = ifd(struct.unpack(E + 'I', d[4:8])[0])
        ie = ifd(struct.unpack(E + 'I', i0[0x8769][2])[0])
        mo = struct.unpack(E + 'I', ie[0x927c][2])[0]
        if d[mo:mo + 4] != b'SONY':
            return None
        mk = ifd(mo + 12)
        typ, cnt, v = mk[0x2027]
        o = struct.unpack(E + 'I', v)[0]
        w, h, x, y = struct.unpack(E + '4H', d[o:o + 8])
        if w and h and (x or y):
            return x / w, y / h
    except Exception:
        return None
    return None


def _gray01(img):
    g = (img[..., :3].astype(np.float32) @ np.float32([0.299, 0.587, 0.114])) if img.ndim == 3 else img.astype(np.float32)
    return g / 255.0 if g.max() > 1.5 else g


def _pupil(g, cx, cy, S, spread, weight=None):
    """Tìm con ngươi quanh (cx, cy) trên ảnh xám g: đốm tròn tối hơn xung quanh ở MỌI phía, viền tương phản rõ.
    S: bề ngang ảnh đầy đủ tính theo điểm ảnh của g (để đặt cỡ mắt); spread: độ lệch cho phép (điểm ảnh)."""
    H, W = g.shape
    R = int(spread * 2)
    x0, x1, y0, y1 = max(0, int(cx) - R), min(W, int(cx) + R + 1), max(0, int(cy) - R), min(H, int(cy) + R + 1)
    if x1 - x0 < 4 or y1 - y0 < 4:                    # điểm đoán nằm ngoài ảnh (con vật sát / ra khỏi mép): không tìm
        return (float(np.clip(cx, 0, W - 1)), float(np.clip(cy, 0, H - 1))), 0.0
    roi = g[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    near = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * spread ** 2))
    if weight is not None:
        near = near * weight[y0:y1, x0:x1]
    best, bxy, conf = -1.0, (cx, cy), 0.0
    for k in (0.0015, 0.0025, 0.004, 0.0065):         # bán kính con ngươi so với bề ngang ảnh (chim xa: rất nhỏ)
        r = max(1.5, S * k)
        dk = cv2.GaussianBlur(roi, (0, 0), r * 0.5)
        sur = cv2.GaussianBlur(roi, (0, 0), r * 0.4)
        bh = None
        for ang in range(0, 360, 45):                 # nền tối cạnh đầu chim không lọt: phải sáng hơn ở mọi phía
            ca, sa = np.cos(np.radians(ang)) * r * 1.9, np.sin(np.radians(ang)) * r * 1.9
            sh = cv2.warpAffine(sur, np.float32([[1, 0, -ca], [0, 1, -sa]]), (roi.shape[1], roi.shape[0]),
                                borderMode=cv2.BORDER_REPLICATE)
            bh = sh - dk if bh is None else np.minimum(bh, sh - dk)
        bh = np.clip(bh, 0, None)
        m1 = cv2.GaussianBlur(roi, (0, 0), r * 1.5)
        sd = np.sqrt(np.clip(cv2.GaussianBlur(roi * roi, (0, 0), r * 1.5) - m1 * m1, 0, None))
        sc = bh * sd * np.sqrt(near) * np.clip(1.2 - dk * 2, 0.1, 1.2)
        j = int(np.argmax(sc))
        if sc.flat[j] > best:
            best = float(sc.flat[j])
            ry, rx = np.unravel_index(j, sc.shape)
            bxy = (x0 + rx, y0 + ry)
            conf = float(np.clip(bh.flat[j] / 0.15, 0, 1))
    return bxy, conf


def auto_eye(img, hint=None, path=None, fine=False, box=None):
    """Tự tìm mắt con vật (img: ảnh nhỏ RGB). Thứ tự: điểm lấy nét ghi trong file (Sony), không có thì vùng NÉT
    NHẤT ảnh (máy bắt nét vào mắt / đầu); quanh đó tìm con ngươi. fine + path: chấm lại trên ảnh gốc độ phân giải
    cao (mắt chim xa trên ảnh nhỏ chỉ vài điểm ảnh). hint (x, y) 0..1: ưu tiên gần đó. Trả ((x, y) 0..1, độ tin)."""
    H, W = img.shape[:2]
    g = _gray01(img)
    fp = _sony_focus(path) if path else None
    if fp is not None:
        hint = fp
    lap = cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 0.8), cv2.CV_32F, ksize=3)
    e = cv2.GaussianBlur(lap * lap, (0, 0), W * 0.004)   # thử trên 70 ảnh bói cá: 0.004 trúng nhất
    if hint is not None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        sg = W * (0.05 if fp is not None else 0.12)
        e = e * np.exp(-(((xx - hint[0] * W) ** 2 + (yy - hint[1] * H) ** 2) / (2 * sg * sg)))
    if box is not None:                               # chỉ tìm trong con vật (D-FINE), nửa trên ưu tiên (đầu)
        bx_, by_, bw_, bh_ = box
        m = np.zeros_like(e)
        y0_, y1_ = int(max(0, by_)), int(min(H, by_ + bh_))
        m[y0_:y1_, int(max(0, bx_)):int(min(W, bx_ + bw_))] = 1
        yy_ = np.arange(H, dtype=np.float32)[:, None]
        m *= np.clip(1.3 - (yy_ - by_) / max(bh_, 1), 0.3, 1)
        e = e * m
    py, px = np.unravel_index(int(np.argmax(e)), e.shape)   # đỉnh độ nét: thường sát mắt
    en = e / (e.max() + 1e-12)
    (bx, by), conf = _pupil(g, px, py, W, W * 0.015, weight=en)  # mắt = đốm tròn tối, ở chỗ nét nhất
    x, y = bx / W, by / H
    if fine and path:
        try:
            big, _ = imageio.load(path, max(W * 3, 4200))
            gb = _gray01(big)
            Hb, Wb = gb.shape
            (bx, by), conf = _pupil(gb, x * Wb, y * Hb, Wb, Wb * 0.008)
            x, y = bx / Wb, by / Hb
        except Exception:
            pass
    return (float(x), float(y)), conf


def auto_anchors(small, files=None, manual=None, every=8):
    """Tự chấm mắt cho cả loạt: tìm mắt trên từng ảnh, chỉ giữ những ảnh mà điểm tìm được KHỚP với ảnh liền trước
    và liền sau (chắc chắn đúng), thưa khoảng `every` ảnh một điểm. Ảnh khách đã chấm tay (manual: {chỉ số: (x,y)
    điểm ảnh}) luôn được ưu tiên, quanh đó không tự chấm. Trả {chỉ số: (x, y) điểm ảnh nhỏ}."""
    n = len(small)
    H, W = small[0].shape[:2]
    manual = manual or {}
    pts = []
    for i, im in enumerate(small):
        (x, y), c = auto_eye(im, path=files[i] if files else None)
        pts.append((x * W, y * H, c))
    tol = W * 0.02
    good = []
    for i in range(n):
        nb = [j for j in (i - 1, i + 1) if 0 <= j < n]
        if all(np.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]) < tol for j in nb):
            good.append(i)
    out = dict(manual)
    last = -10 ** 9
    for i in good:
        if any(abs(i - m) < every // 2 for m in manual):
            continue
        if i - last >= every:
            out[i] = (pts[i][0], pts[i][1])
            last = i
    return out, pts


def fix_with_boxes(small, eye, lost, anc, B, seen):
    """Dùng khung con vật (subject.boxes) để sửa đường mắt:
    - mắt dò ra NGOÀI con vật (trượt sang dây, lá, nền) -> coi là mất dấu;
    - ảnh mất dấu: tìm con ngươi trong con vật, quanh vị trí mắt so với thân (lấy từ điểm khách chấm gần nhất);
    - còn không thấy: nội suy theo vị trí TƯƠNG ĐỐI trong con vật (con vật bay đi, mắt đi theo), không nội suy thẳng.
    Trả (mắt (n,2), danh sách ảnh mất dấu)."""
    n = len(small)
    eye = np.array(eye, np.float64)
    keys = sorted(anc)
    rel = {}
    for k in keys:
        x, y, w, h = B[k]
        rel[k] = ((anc[k][0] - x) / max(w, 1), (anc[k][1] - y) / max(h, 1))
    seen = set(seen)
    bad = set(lost)
    for i in range(n):
        x, y, w, h = B[i]
        m = 0.12
        if not (x - m * w <= eye[i, 0] <= x + w * (1 + m) and y - m * h <= eye[i, 1] <= y + h * (1 + m)):
            bad.add(i)
    for k in keys:
        bad.discard(k)
    still = []
    for i in sorted(bad):
        if i not in seen:
            still.append(i)
            continue
        k = min(keys, key=lambda a: abs(a - i))
        x, y, w, h = B[i]
        px, py = x + rel[k][0] * w, y + rel[k][1] * h
        g = _gray01(small[i])
        H, W = g.shape
        # chỉ xét trong khung con vật: trọng số = độ nét * nằm trong khung
        lap = cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 0.8), cv2.CV_32F, ksize=3)
        e = cv2.GaussianBlur(lap * lap, (0, 0), W * 0.004)
        box = np.zeros_like(e)
        x0, y0 = int(max(0, x)), int(max(0, y))
        box[y0:int(min(H, y + h)), x0:int(min(W, x + w))] = 1
        wgt = e / (e.max() + 1e-12) * box
        spread = max(w, h) * 0.18
        (bx, by), conf = _pupil(g, px, py, W, spread, weight=np.sqrt(wgt))
        if conf >= 0.35:
            eye[i] = (bx, by)
        else:
            still.append(i)
    # nội suy phần còn mất theo toạ độ tương đối trong khung con vật
    good = [i for i in range(n) if i not in set(still)]
    if good and still:
        gi = np.array(good)
        ru = np.array([(eye[i, 0] - B[i, 0]) / max(B[i, 2], 1) for i in good])
        rv = np.array([(eye[i, 1] - B[i, 1]) / max(B[i, 3], 1) for i in good])
        for i in still:
            u, v = np.interp(i, gi, ru), np.interp(i, gi, rv)
            eye[i] = (B[i, 0] + u * B[i, 2], B[i, 1] + v * B[i, 3])
    return eye, sorted(still)
