"""BeVe: hiệu ứng xử lý TỪNG KHUNG HÌNH bằng Python (ffmpeg không làm được): làm mịn da, sáng da, kéo dài chân.

Luồng: ffmpeg giải mã (xoay, chống rung, giảm nhiễu, thu cỡ) -> khung RGB qua ống -> xử lý ở đây -> ffmpeg mã hoá
(cắt dọc / vuông, tốc độ, fps, màu) kèm tiếng gốc. Chạy hết trên máy.

- Mịn da: YuNet tìm mặt (mỗi vài khung một lần, khung mặt được làm mượt theo thời gian để không giật), vùng da
  = màu da trong quanh mặt + cổ, làm mịn bằng lọc giữ cạnh (guided filter) rồi trả lại một phần vân da.
- Kéo chân: dò dáng người (D-FINE tìm người + RTMPose 17 điểm) trên các khung mẫu rải đều, làm mượt vị trí
  hông / cổ chân / đỉnh đầu theo thời gian, kéo giãn đoạn hông -> bàn chân, co bù phần trên đầu và dưới chân
  để giữ nguyên khung hình (không cắt mất đầu, không méo mặt).
"""
import os

import cv2
import numpy as np

from . import retouch as R

LS, RS, LH, RH, LK, RK, LA, RA = 5, 6, 11, 12, 13, 14, 15, 16


def active(p):
    return bool(p.get('skin') or p.get('legs') or p.get('skin_light'))


# ---------------- tìm người ----------------
def people(img):
    """Khung người (x, y, w, h) bằng D-FINE (lớp 0 COCO), lớn trước."""
    from . import subject
    if not subject.available():
        return []
    H, W = img.shape[:2]
    x = cv2.resize(img[..., :3], (640, 640), interpolation=cv2.INTER_LINEAR).astype(np.float32).transpose(2, 0, 1)[None] / 255.0
    lo, bx = subject._session().run(None, {'pixel_values': x})
    sc = 1 / (1 + np.exp(-lo[0][:, 0]))
    out = []
    for k in np.where(sc > 0.45)[0]:
        cx, cy, w, h = bx[0][k]
        out.append((float(sc[k]), ((cx - w / 2) * W, (cy - h / 2) * H, w * W, h * H)))
    # bỏ khung trùng
    keep = []
    for s, b in sorted(out, key=lambda t: -t[1][2] * t[1][3]):
        if all(_iou(b, c) < 0.5 for c in keep):
            keep.append(b)
    return keep


def _iou(a, b):
    ax1, ay1, bx1, by1 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw = max(0, min(ax1, bx1) - max(a[0], b[0]))
    ih = max(0, min(ay1, by1) - max(a[1], b[1]))
    i = iw * ih
    return i / max(1e-6, a[2] * a[3] + b[2] * b[3] - i)


def leg_info(img):
    """(đỉnh đầu, hông, cổ chân) theo tỉ lệ chiều cao khung, của người đứng lớn nhất thấy rõ chân; không có -> None."""
    from .ai import AI
    H = img.shape[0]
    best = None
    for b in people(img)[:3]:
        k = AI.get().pose(img, b)
        if not all(k[i, 2] > 0.3 for i in (LS, RS, LH, RH, LA, RA)):
            continue
        S = (k[LS, :2] + k[RS, :2]) / 2
        Hh = (k[LH, :2] + k[RH, :2]) / 2
        L = float(np.linalg.norm(Hh - S))
        a = (Hh - S) / max(L, 1e-3)
        if L < 0.05 * H or abs(a[0]) > 0.45:          # người nằm / nghiêng quá: bỏ
            continue
        ankle = float(max(k[LA, 1], k[RA, 1]))
        top = float(min(b[1], k[0, 1] - 0.9 * abs(S[1] - k[0, 1]) if k[0, 2] > 0.3 else b[1]))
        if ankle > H * 0.985:                        # chân bị cắt khỏi khung
            continue
        span = ankle - float(Hh[1])
        if best is None or span > best[3]:
            best = (max(0.0, top / H), float(Hh[1]) / H, min(1.0, (ankle + 0.05 * span) / H), span)
    return None if best is None else best[:3]


def leg_track(samples):
    """samples: [(t, info hoặc None)] -> hàm t -> (đầu, hông, chân) đã làm mượt theo thời gian (hoặc None)."""
    ok = [(t, i) for t, i in samples if i is not None]
    if not ok:
        return None
    ts = np.array([t for t, _ in ok])
    v = np.array([i for _, i in ok], np.float64)
    if len(ok) >= 3:                                  # lọc trung vị 3 điểm rồi làm mượt nhẹ: không rung theo pose
        m = v.copy()
        for j in range(1, len(v) - 1):
            m[j] = np.median(v[j - 1:j + 2], 0)
        k = np.array([0.25, 0.5, 0.25])
        v = m.copy()
        for c in range(3):
            v[1:-1, c] = np.convolve(m[:, c], k, 'valid')

    def at(t):
        return tuple(float(np.interp(t, ts, v[:, c])) for c in range(3))
    return at


def leg_rows(H, info, amount):
    """Bảng hàng nguồn (H,) float32 cho remap theo chiều dọc. amount 0..1 (1 = chân dài thêm ~15%)."""
    head, hip, foot = info
    y = np.arange(H, dtype=np.float32) + 0.5
    s = 1 + 0.15 * amount
    sig = np.ones(H, np.float32)
    seg = (y >= hip * H) & (y < foot * H)
    sig[seg] = s
    extra = (s - 1) * seg.sum()
    free = (y < head * H) | (y >= foot * H)
    nf = float(free.sum())
    if nf < 4 or extra <= 0:
        return None
    c = (nf - extra) / nf
    if c < 0.4:
        k = nf * 0.6 / extra
        sig[seg] = 1 + (s - 1) * k
        c = 0.4
    sig[free] = c
    sig = cv2.GaussianBlur(sig[:, None], (1, 0), sigmaX=0.1, sigmaY=max(2.0, 0.02 * H))[:, 0]
    o = np.concatenate([[0], np.cumsum(sig)])
    o *= H / o[-1]
    return (np.interp(y, o, np.arange(H + 1, dtype=np.float32)) - 0.5).astype(np.float32)


def apply_legs(img, rows):
    H, W = img.shape[:2]
    mx = np.broadcast_to(np.arange(W, dtype=np.float32), (H, W))
    my = np.broadcast_to(rows[:, None], (H, W))
    return cv2.remap(img, np.ascontiguousarray(mx), np.ascontiguousarray(my), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------- mịn da ----------------
class FaceTrack:
    """Tìm mặt mỗi `every` khung, làm mượt khung mặt theo thời gian; mất dấu ngắn vẫn giữ để không nháy."""

    def __init__(self, every=3):
        self.every, self.n, self.tracks = every, 0, []

    def update(self, img):
        from .ai import AI
        if self.n % self.every == 0:
            fs = AI.get().faces(img)
            new = []
            for f in fs[:6]:
                b = np.concatenate([np.array(f['box'], np.float64), f['lm'].reshape(-1).astype(np.float64)])
                old = min(self.tracks, key=lambda t: np.hypot(*(t['b'][:2] + t['b'][2:4] / 2 - b[:2] - b[2:4] / 2)),
                          default=None)
                if old is not None and np.hypot(*(old['b'][:2] + old['b'][2:4] / 2 - b[:2] - b[2:4] / 2)) < 0.6 * b[2]:
                    old['b'] = old['b'] * 0.45 + b * 0.55
                    old['miss'] = 0
                    new.append(old)
                    self.tracks = [t for t in self.tracks if t is not old]
                else:
                    new.append({'b': b, 'miss': 0})
            for t in self.tracks:                     # mất dấu: giữ thêm ~0,4 giây
                t['miss'] += 1
                if t['miss'] <= 4:
                    new.append(t)
            self.tracks = new
        self.n += 1
        return [t['b'] for t in self.tracks]


def _skin_mask(roi):
    """roi uint8 RGB -> mask da 0..1 (màu da theo YCrCb, mềm)."""
    ycc = cv2.cvtColor(roi, cv2.COLOR_RGB2YCrCb).astype(np.float32)
    cr, cb, yy = ycc[..., 1], ycc[..., 2], ycc[..., 0]
    m = (R.smoothstep(128, 138, cr) * (1 - R.smoothstep(172, 185, cr)) *
         R.smoothstep(70, 80, cb) * (1 - R.smoothstep(128, 140, cb)) * R.smoothstep(35, 60, yy))
    return m.astype(np.float32)


def smooth_skin(img, boxes, amount, light=0.0):
    """Làm mịn (amount 0..1) và sáng da (light 0..1) trong vùng quanh từng mặt. img uint8 RGB, trả uint8."""
    if not boxes or (amount <= 0 and light <= 0):
        return img
    H, W = img.shape[:2]
    out = img
    for b in boxes:
        x, y, bw, bh = b[:4]
        lm = np.asarray(b[4:14]).reshape(5, 2) if len(b) >= 14 else None
        cx, cy = x + bw / 2, y + bh / 2
        x0, x1 = int(max(0, cx - 1.0 * bw)), int(min(W, cx + 1.0 * bw))
        y0, y1 = int(max(0, cy - 0.95 * bh)), int(min(H, cy + 1.6 * bh))     # cả cổ
        if x1 - x0 < 16 or y1 - y0 < 16:
            continue
        roi = out[y0:y1, x0:x1]
        sc = min(1.0, 260 / max(bw, 1))                                        # làm ở cỡ mặt ~260 px
        small = cv2.resize(roi, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if sc < 1 else roi
        f = small.astype(np.float32) / 255
        sk = _skin_mask(small)
        # chỉ trong hình bầu dục quanh mặt + cổ, mép mềm
        h, w = sk.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        fcx, fcy = (cx - x0) * sc, (cy - y0) * sc
        ell = ((xx - fcx) / (0.85 * bw * sc)) ** 2 + ((yy - fcy - 0.25 * bh * sc) / (1.25 * bh * sc)) ** 2
        sk *= np.clip(1.6 - ell, 0, 1)
        if lm is not None:                    # giữ nguyên mắt, môi, răng: chỉ mịn phần da
            q = (lm - [x0, y0]) * sc
            ed = float(np.linalg.norm(q[1] - q[0]))
            keep = np.zeros_like(sk)
            for e in q[:2]:
                cv2.ellipse(keep, (int(e[0]), int(e[1])), (int(0.30 * ed), int(0.17 * ed)), 0, 0, 360, 1.0, -1)
            mc = (q[3] + q[4]) / 2
            md = float(np.linalg.norm(q[4] - q[3]))
            ang = float(np.degrees(np.arctan2(q[4][1] - q[3][1], q[4][0] - q[3][0])))
            cv2.ellipse(keep, (int(mc[0]), int(mc[1] + 0.05 * md)), (int(0.72 * md), int(0.42 * md)), ang, 0, 360, 1.0, -1)
            keep = cv2.GaussianBlur(keep, (0, 0), max(1.0, 0.06 * ed))
            sk *= 1 - keep
        sk = cv2.GaussianBlur(sk, (0, 0), max(1.0, 0.012 * bw * sc))
        fw = bw * sc
        Y = R._luma1(f)
        res = f
        if amount > 0:
            r1, r2 = max(2, int(fw / 40)), max(4, int(fw / 15))
            e = (0.03 + 0.06 * amount) ** 2
            base = R.guided(Y, f, r1, e)
            base = R.guided(R._luma1(base), base, r2, (0.015 + 0.03 * amount) ** 2)
            g1 = cv2.GaussianBlur(f, (0, 0), max(0.7, fw / 260))
            tex = 0.55 - 0.35 * amount                                         # giữ lại vân da, không thành da nhựa
            sm = base + (f - g1) * tex
            res = f + (sm - f) * (sk * min(1.0, 0.35 + 0.75 * amount))[..., None]
        if light > 0:
            lift = 0.10 * light * sk[..., None]
            res = res + lift * (1 - res)
        d = (res - f)
        if sc < 1:
            d = cv2.resize(d, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR)
        if out is img:
            out = img.copy()
        out[y0:y1, x0:x1] = np.clip(roi.astype(np.float32) + d * 255, 0, 255).astype(np.uint8)
    return out


# ---------------- cả khung ----------------
class Processor:
    """Xử lý tuần tự các khung của một đoạn video. legs: hàm t -> info (từ leg_track) hoặc None."""

    def __init__(self, p, legs=None):
        self.skin = p.get('skin', 0) / 100
        self.light = p.get('skin_light', 0) / 100
        self.legs_amt = p.get('legs', 0) / 100
        self.legs = legs
        self.faces = FaceTrack()

    def __call__(self, img, t):
        if self.skin > 0 or self.light > 0:
            img = smooth_skin(img, self.faces.update(img), self.skin, self.light)
        if self.legs_amt > 0 and self.legs is not None:
            rows = leg_rows(img.shape[0], self.legs(t), self.legs_amt)
            if rows is not None:
                img = apply_legs(img, rows)
        return img


def analyse_legs(path, t0, t1, pre_vf, progress=None, cancel=None, n=None):
    """Dò dáng trên các khung mẫu rải đều đoạn [t0, t1] (giây video gốc). Trả hàm t (tính từ t0) -> info."""
    from . import ffm
    dur = max(0.1, t1 - t0)
    n = n or int(min(24, max(4, dur / 1.0)))
    samples = []
    for i in range(n):
        if cancel and cancel():
            return None
        t = t0 + dur * (i + 0.5) / n
        try:
            fr = ffm.frame(path, t, pre_vf, 960)
            samples.append((t - t0, leg_info(fr)))
        except Exception:
            samples.append((t - t0, None))
        if progress:
            progress((i + 1) / n)
    return leg_track(samples)


def run_pipe(ff, src, dst, p, inf, pre_vf, post_cmd, dims, fps, t0, t1, progress=None, cancel=None, legs=None, cwd=None):
    """Giải mã -> xử lý từng khung -> mã hoá. post_cmd(list): phần lệnh mã hoá sau '-i pipe:0'."""
    import subprocess
    import threading
    from .ffm import NOWIN
    W, H = dims
    dec = [ff, '-v', 'error', '-nostdin']
    if t0:
        dec += ['-ss', f'{t0:.3f}']
    if t1 is not None:
        dec += ['-to', f'{t1:.3f}']
    dec += ['-i', src]
    if pre_vf:
        dec += ['-vf', pre_vf]
    dec += ['-an', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-fps_mode', 'passthrough', 'pipe:1']
    enc = [ff, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', f'{fps:.6f}',
           '-i', 'pipe:0'] + post_cmd
    pd = subprocess.Popen(dec, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN, cwd=cwd)
    pe = subprocess.Popen(enc, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN, cwd=cwd)
    errs = {'d': [], 'e': []}
    for k, pr in (('d', pd), ('e', pe)):
        threading.Thread(target=lambda k=k, pr=pr: errs[k].append(pr.stderr.read()), daemon=True).start()
    proc = Processor(p, legs)
    n = W * H * 3
    total = max(1, int((((t1 if t1 is not None else inf['duration']) - (t0 or 0))) * fps))
    i = 0
    stopped = False
    try:
        while True:
            if cancel and cancel():
                stopped = True
                break
            buf = pd.stdout.read(n)
            if len(buf) < n:
                break
            fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            fr = proc(fr, i / fps)
            pe.stdin.write(np.ascontiguousarray(fr).tobytes())
            i += 1
            if progress and i % 5 == 0:
                progress(min(1.0, i / total))
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            pe.stdin.close()
        except OSError:
            pass
        if stopped or pd.poll() is None:          # lỗi giữa chừng: không để ffmpeg giải mã treo chờ ống
            pd.kill()
        if stopped:
            pe.kill()
        pd.wait()
        pe.wait()
    err = (b''.join(x for x in errs['e'] if x) or b''.join(x for x in errs['d'] if x)).decode('utf-8', 'replace')
    if stopped:
        return -1, ''
    if i == 0 or pd.returncode not in (0, None):
        return (pe.returncode or pd.returncode or 1), err[-800:] or 'không đọc được khung hình nào'
    return pe.returncode, err[-800:]
