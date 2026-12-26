"""BeLe · ảnh phong cảnh (thuộc bộ BePro, phát triển bởi Lưu Thành Đạt).

- Cứu sáng: kéo lại vùng cháy, mở vùng tối, khử ám mờ (dùng bộ chỉnh sáng của BeSe: engine/develop.py), có nút ✦ Tự động.
- Xoá vật thừa: tô vùng bằng chuột rồi lấp kiểu đóng dấu tự động (chép vân giống nhất trong ảnh, cân màu theo mép).
  Hợp với vật nhỏ trên trời, nước, cỏ, tường; vật lớn nhiều chi tiết cần model AI (bản sau).
- Cân chân trời: dò nét ngang dài (engine/composition.py), xoay; mép thiếu thì phóng vừa khung hoặc lấp mép.
- Bố cục: cắt theo tỉ lệ, tự đặt đường chân trời lên đường một phần ba.
- Tăng chi tiết, làm nét, phóng to 2× (nội suy, không phải AI).
"""
import math
import os
import sys

import cv2
import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from apps.khung import PhotoTool, dev_params, upscale   # noqa: E402
from engine import bele_troi, composition, develop, geometry   # noqa: E402
from engine.i18n import tr                              # noqa: E402

RATIOS = [('Giữ khung gốc', None), ('3:2', 3 / 2), ('16:9', 16 / 9), ('2:1 toàn cảnh', 2.0), ('4:5 dọc', 4 / 5),
          ('1:1 vuông', 1.0), ('9:16 dọc', 9 / 16)]
LIGHT = ['exposure', 'highlights', 'shadows', 'whites', 'blacks', 'dehaze', 'clarity', 'texture_g', 'vibrance',
         'saturation', 'contrast', 'sharpen']


def _pushpull(img, hole):
    """Nội suy kéo-đẩy nhiều tầng: điền vùng hole (1) bằng giá trị mượt từ xung quanh."""
    w = (1 - hole).astype(np.float32)[..., None]
    pyr = [(img * w, w)]
    while min(pyr[-1][1].shape[:2]) > 4:
        a, b = pyr[-1]
        a2, b2 = cv2.pyrDown(a), cv2.pyrDown(b)
        pyr.append((a2 if a2.ndim == 3 else a2[..., None], b2 if b2.ndim == 3 else b2[..., None]))
    a, b = pyr[-1]
    cur = a / np.maximum(b, 1e-6)
    for a, b in reversed(pyr[:-1]):
        up = cv2.resize(cur, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR)
        if up.ndim == 2:
            up = up[..., None]
        k = np.clip(b * 4, 0, 1)
        cur = (a / np.maximum(b, 1e-6)) * k + up * (1 - k)
    return cur


def _best_source(work, hole, box, ring):
    """Tìm chỗ trong ảnh có vân giống nhất với vòng quanh vùng cần lấp (so khớp mẫu có mặt nạ).
    work: ảnh nhỏ float; hole: uint8; box: (x0,y0,x1,y1) quanh vùng; ring: mặt nạ vòng quanh trong box.
    Trả về độ dời (dx, dy) trên ảnh nhỏ hoặc None."""
    x0, y0, x1, y1 = box
    T = np.ascontiguousarray(work[y0:y1, x0:x1])
    M = np.ascontiguousarray(np.repeat(ring[..., None], 3, 2).astype(np.float32))
    if M.sum() < 30 or T.shape[0] >= work.shape[0] or T.shape[1] >= work.shape[1]:
        return None
    res = cv2.matchTemplate(work, T, cv2.TM_SQDIFF, mask=M)
    res = np.nan_to_num(res, nan=np.inf, posinf=np.inf)
    # nguồn không được chứa chỗ cần lấp (của chính nó hay vùng khác)
    hk = np.ones((y1 - y0, x1 - x0), np.float32)
    ov = cv2.matchTemplate(hole.astype(np.float32), hk, cv2.TM_CCORR)
    res[ov > 0.5] = np.inf
    # tránh lấy ngay sát chỗ cũ (dễ chép lặp mép)
    bw, bh = x1 - x0, y1 - y0
    res[max(0, y0 - bh // 2):y0 + bh // 2 + 1, max(0, x0 - bw // 2):x0 + bw // 2 + 1] = np.inf
    # ưu tiên nguồn gần (cùng tầng xa / gần, cùng ánh sáng)
    yy, xx = np.mgrid[0:res.shape[0], 0:res.shape[1]].astype(np.float32)
    d = np.hypot(xx - x0, yy - y0) / max(work.shape[:2])
    res = res / max(float(M.sum()), 1.0) * (1 + 1.5 * d)          # ưu tiên nguồn gần (cùng tầng xa / gần, cùng ánh sáng)
    # lấy vài chục ứng viên tốt nhất (cách xa nhau), rồi xét cả phần bên trong: phải hợp với màu nền dự đoán
    hole_in = (hole[y0:y1, x0:x1] > 0).astype(np.uint8)
    guess = cv2.GaussianBlur(_pushpull(T, hole_in), (0, 0), 2.0)
    r = res.copy()
    cands = []
    for _ in range(40):
        _, _, loc, _ = cv2.minMaxLoc(np.where(np.isfinite(r), r, np.float32(3e38)).astype(np.float32))
        v = r[loc[1], loc[0]]
        if not np.isfinite(v):
            break
        cands.append((float(v), loc))
        r[max(0, loc[1] - bh // 3):loc[1] + bh // 3 + 1, max(0, loc[0] - bw // 3):loc[0] + bw // 3 + 1] = np.inf
    best = None
    hm = hole_in[..., None].astype(np.float32)
    for v, (lx, ly) in cands:
        S = work[ly:ly + bh, lx:lx + bw]
        inner = float((((cv2.GaussianBlur(S, (0, 0), 2.0) - guess) ** 2) * hm).sum() / max(hm.sum() * 3, 1))
        c = v + 2.0 * inner
        if best is None or c < best[0]:
            best = (c, lx, ly)
    if best is None:
        return None
    return best[1] - x0, best[2] - y0


def lap_vung(img, mask):
    """Lấp vùng mask (float 0..1 hoặc uint8, cùng cỡ ảnh), kiểu đóng dấu tự động:
    với từng vùng, tìm chỗ khác trong ảnh có vân giống nhất với vòng quanh nó, chép vân sang,
    rồi cộng một lớp chỉnh màu mượt (kéo-đẩy) để mép khớp. Không tìm được nguồn thì điền mượt."""
    H, W = img.shape[:2]
    m = (mask > (0.5 if mask.dtype != np.uint8 else 127)).astype(np.uint8)
    if not m.any():
        return img
    k = max(3, int(max(H, W) * 0.003) | 1)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    s = min(1.0, 900 / max(H, W))
    work = cv2.resize(img, (max(8, round(W * s)), max(8, round(H * s))), interpolation=cv2.INTER_AREA).astype(np.float32)
    ws = (cv2.resize(m, (work.shape[1], work.shape[0]), interpolation=cv2.INTER_AREA) > 0).astype(np.uint8)
    out = img.copy()
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ws, 8)
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        mg = max(4, int(max(bw, bh) * 0.35))
        bx0, by0 = max(0, x - mg), max(0, y - mg)
        bx1, by1 = min(work.shape[1], x + bw + mg), min(work.shape[0], y + bh + mg)
        comp = (lab[by0:by1, bx0:bx1] == i).astype(np.uint8)
        ring = ((1 - ws[by0:by1, bx0:bx1]) & cv2.dilate(comp, np.ones((2 * mg + 1, 2 * mg + 1), np.uint8)))
        off = _best_source(work, ws, (bx0, by0, bx1, by1), ring)
        # vùng tương ứng ở ảnh lớn
        X0, Y0 = int(bx0 / s), int(by0 / s)
        X1, Y1 = min(W, int(np.ceil(bx1 / s))), min(H, int(np.ceil(by1 / s)))
        hole = (cv2.resize(comp, (X1 - X0, Y1 - Y0), interpolation=cv2.INTER_NEAREST) > 0) & (m[Y0:Y1, X0:X1] > 0)
        hole = hole.astype(np.uint8)
        tgt = out[Y0:Y1, X0:X1]
        src = None
        if off is not None:
            dx, dy = int(round(off[0] / s)), int(round(off[1] / s))
            sx0, sy0 = X0 + dx, Y0 + dy
            if 0 <= sx0 and 0 <= sy0 and sx0 + (X1 - X0) <= W and sy0 + (Y1 - Y0) <= H:
                src = img[sy0:sy0 + (Y1 - Y0), sx0:sx0 + (X1 - X0)]
        if src is None:                               # không có nguồn: điền mượt
            fill = _pushpull(tgt, hole)
        else:                                         # chép vân + chỉnh màu mượt theo chênh lệch ở mép
            diff = _pushpull(tgt - src, hole)
            fill = src + diff
        a = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), max(1.0, k * 0.7))[..., None]
        a = np.maximum(a, hole[..., None].astype(np.float32))
        out[Y0:Y1, X0:X1] = tgt * (1 - a) + np.clip(fill, 0, 1) * a
    return out.astype(np.float32)


def horizon_y(img):
    """Vị trí đường chân trời (0..1 theo chiều cao) hoặc None: hàng có nét ngang mạnh và trải rộng nhất."""
    g, s = composition._gray_small(img, 640)
    gy = np.abs(cv2.Sobel(cv2.GaussianBlur(g, (0, 0), 2).astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    thr = np.percentile(gy, 90)
    cover = (gy > thr).mean(1)                       # tỉ lệ bề ngang có nét ngang mạnh
    cover = np.convolve(cover, np.ones(5) / 5, 'same')
    h = len(cover)
    cover[:int(h * 0.08)] = 0
    cover[int(h * 0.92):] = 0
    y = int(np.argmax(cover))
    return (y / h) if cover[y] >= 0.35 else None


def crop_ratio(img, ratio, hy=None):
    if not ratio:
        return img
    H, W = img.shape[:2]
    if W / H > ratio:
        w, h = int(H * ratio), H
    else:
        w, h = W, int(W / ratio)
    x0 = (W - w) // 2
    y0 = (H - h) // 2
    if hy is not None and h < H:                     # đặt chân trời lên đường 1/3 gần nhất
        y = hy * H
        best = None
        for t in (1 / 3, 2 / 3):
            c = int(np.clip(y - t * h, 0, H - h))
            d = abs((y - c) / h - t)
            if best is None or d < best[0]:
                best = (d, c)
        y0 = best[1]
    return np.ascontiguousarray(img[y0:y0 + h, x0:x0 + w])


def rotate_fill(img, deg):
    """Xoay giữ nguyên khung, mép thiếu được lấp thay vì phóng to (giữ được nhiều cảnh hơn)."""
    if abs(deg) < 1e-3:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), -deg, 1.0)
    out = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    valid = cv2.warpAffine(np.ones((h, w), np.uint8), M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    return lap_vung(np.clip(out, 0, 1), (1 - valid).astype(np.uint8) * 255)


def auto_light(img):
    """Gợi ý thông số cứu sáng từ biểu đồ sáng."""
    Y = develop.luma(cv2.resize(img, (max(8, img.shape[1] // 4), max(8, img.shape[0] // 4)), interpolation=cv2.INTER_AREA))
    p10, p50, p99 = np.percentile(Y, [10, 50, 99.5])
    clipped = float((Y > 0.97).mean())
    hl = -int(np.clip(clipped * 900 + max(0, p99 - 0.95) * 400, 0, 85))
    sh = int(np.clip((0.2 - p10) * 320, 0, 75))
    ex = int(np.clip((0.3 - p50) * 120, 0, 30))           # chỉ nâng ảnh tối; ảnh đã đủ sáng không hạ xuống
    wh, bl = develop.auto_levels(img)
    wh, bl = int(np.clip(wh, -15, 25)), int(np.clip(bl, -12, 10))
    con = float(np.percentile(Y, 95) - np.percentile(Y, 5))
    dh = int(np.clip((0.55 - con) * 60, 0, 25))
    return {'exposure': ex, 'highlights': hl, 'shadows': sh, 'whites': wh, 'blacks': bl, 'dehaze': dh,
            'clarity': 12, 'vibrance': 15}


class BeLeWindow(PhotoTool):
    NAME = 'BeLe'

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr('BeLe · ảnh phong cảnh · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        self.canvas.painted.connect(self.refresh)

    def build_panel(self, v):
        self.section(v, 'Cứu sáng')
        self.button(v, '✦ Tự động cứu sáng', self.auto, 'Tự kéo vùng cháy, mở vùng tối, cân điểm trắng đen.', accent=True)
        self.slider(v, 'highlights', 'Vùng sáng (cứu vùng cháy)', -100, 100)
        self.slider(v, 'shadows', 'Vùng tối (mở vùng tối)', -100, 100)
        self.slider(v, 'exposure', 'Phơi sáng', -100, 100)
        self.slider(v, 'whites', 'Điểm trắng', -100, 100)
        self.slider(v, 'blacks', 'Điểm đen', -100, 100)
        self.slider(v, 'contrast', 'Tương phản', -100, 100)
        self.slider(v, 'dehaze', 'Khử ám mờ', -100, 100)
        self.slider(v, 'vibrance', 'Độ rực', -100, 100)
        self.slider(v, 'saturation', 'Bão hòa', -100, 100)

        self.section(v, 'Bầu trời')
        self.slider(v, 'sky_blue', 'Trời xanh sâu hơn', -100, 100, tip='Tự dò vùng trời, chỉ chỉnh trong trời.')
        self.slider(v, 'sky_cloud', 'Mây nổi khối', -100, 100, tip='Tăng tương phản trong mây, không đụng cảnh bên dưới.')
        self.slider(v, 'sky_exp', 'Trời sáng / tối', -100, 100, tip='Kéo trời tối lại khi trời bị cháy sáng.')
        self.sky_note = QLabel('')
        self.sky_note.setObjectName('hint')
        self.sky_note.setWordWrap(True)
        v.addWidget(self.sky_note)

        self.section(v, 'Khử nhiễu')
        self.slider(v, 'ai_nr', 'Khử nhiễu AI', 0, 100,
                    tip='Mô hình SCUNet chạy trên máy: sạch hạt nhiễu khi chụp ISO cao, giữ chi tiết. Lần đầu mỗi ảnh mất vài giây.')
        self.slider(v, 'ai_detail', 'Tái tạo chi tiết', 0, 100, tip='Làm nét chi tiết nhỏ sau khi khử nhiễu.')

        self.section(v, 'Ghép phơi sáng (HDR)')
        self.button(v, '✦ Chọn 2–9 ảnh chụp bù trừ sáng…', self.make_hdr,
                    'Chọn các tấm chụp cùng cảnh ở nhiều mức sáng (bracketing). BeLe căn khớp rồi ghép thành một ảnh '
                    'đủ chi tiết cả vùng sáng lẫn vùng tối, lưu vào thư mục BeLe và mở ra để chỉnh tiếp.')

        self.section(v, 'Chân trời và bố cục')
        self.button(v, '✦ Cân thẳng chân trời', self.auto_level, 'Dò đường chân trời / nét ngang dài rồi xoay cho thẳng.')
        self.slider(v, 'rotate', 'Xoay (độ × 10)', -150, 150)
        self.fill_edge = QCheckBox(tr('Lấp mép thay vì phóng to khi xoay'))
        self.fill_edge.setToolTip(tr('Bật: giữ nguyên khung, góc thiếu được lấp. Tắt: phóng vừa đủ để không lộ góc.'))
        self.fill_edge.toggled.connect(self.refresh)
        v.addWidget(self.fill_edge)
        v.addWidget(QLabel(tr('Tỉ lệ khung (tự đặt chân trời lên đường 1/3)')))
        self.ratio = QComboBox()
        for n, _ in RATIOS:
            self.ratio.addItem(tr(n))
        self.ratio.currentIndexChanged.connect(self.refresh)
        v.addWidget(self.ratio)

        self.section(v, 'Xoá vật thừa')
        self.b_brush = QPushButton(tr('🖌 Tô vùng cần xoá'))
        self.b_brush.setCheckable(True)
        self.b_brush.setToolTip(tr('Bật rồi tô lên vật thừa. Chuột phải để tẩy, lăn chuột để đổi cỡ bút.'))
        self.b_brush.toggled.connect(self.brush_mode)
        v.addWidget(self.b_brush)
        self.button(v, 'Bỏ vùng đã tô', self.clear_mask)
        hint = QLabel(tr('Hợp với vật nhỏ trên trời, nước, cỏ, tường. Vật lớn nhiều chi tiết sẽ có bản AI sau.'))
        hint.setWordWrap(True)
        hint.setObjectName('hint')
        v.addWidget(hint)

        self.section(v, 'Chi tiết')
        self.slider(v, 'clarity', 'Độ trong (clarity)', -100, 100)
        self.slider(v, 'texture_g', 'Tăng chi tiết (texture)', -100, 100)
        self.slider(v, 'sharpen', 'Làm nét', 0, 150)
        v.addWidget(QLabel(tr('Phóng to khi xuất')))
        self.scale = QComboBox()
        for n in ('1× (giữ cỡ)', '2× (nội suy, chưa phải AI)'):
            self.scale.addItem(tr(n))
        v.addWidget(self.scale)

    # ---------- thao tác ----------
    def params(self):
        p = super().params()
        p['ratio'] = RATIOS[self.ratio.currentIndex()][1]
        p['fill_edge'] = self.fill_edge.isChecked()
        p['scale'] = 2 if self.scale.currentIndex() == 1 else 1
        p['_nogeo'] = self.b_brush.isChecked()
        return p

    def auto(self):
        if self.src is None:
            return
        for k, x in auto_light(self.src).items():
            if k in self.sliders:
                self.sliders[k].set(x)

    def auto_level(self):
        if self.src is None:
            return
        ang, conf = composition.straighten_angle(self.src)
        if conf < 0.15:
            self.status.setText(tr('Không thấy đường chân trời rõ để cân.'))
            return
        self.sliders['rotate'].set(round(ang * 10))
        self.status.setText(tr('Đã cân thẳng: ') + f'{ang:+.1f}°')

    def make_hdr(self):
        from PySide6.QtWidgets import QFileDialog
        from engine import imageio
        exts = ' '.join('*' + e for e in sorted(imageio.IMG_EXT))
        fs, _ = QFileDialog.getOpenFileNames(self, tr('Chọn các tấm chụp bù trừ sáng'), os.path.dirname(self.cur_path() or ''),
                                             tr('Ảnh') + f' ({exts} {exts.upper()})')
        if len(fs) < 2:
            if fs:
                self.status.setText(tr('Cần ít nhất 2 ảnh để ghép.'))
            return
        fs = fs[:9]

        def work(sig, fs):
            imgs, meta = [], None
            for i, f in enumerate(fs):
                sig.progress.emit(i, tr('Đang đọc ') + os.path.basename(f))
                rgb, m = imageio.load(f)
                meta = meta or m
                if imgs and rgb.shape != imgs[0].shape:
                    rgb = cv2.resize(rgb, (imgs[0].shape[1], imgs[0].shape[0]), interpolation=cv2.INTER_AREA)
                imgs.append(rgb)
            out = bele_troi.hdr(imgs, lambda t: sig.progress.emit(len(fs), tr(t)))
            base = os.path.splitext(os.path.basename(fs[0]))[0]
            path = self.out_path(fs[0], '_HDR')
            return imageio.save(out, path, meta, src=fs[0])
        j = self.Job(work, fs)
        self.busy.start('hdr', 'Đang ghép phơi sáng', len(fs) + 1)
        j.sig.progress.connect(lambda i, t: (self.busy.step('hdr', i, t), self.status.setText(t)))
        j.sig.done.connect(self._hdr_done)
        j.sig.fail.connect(lambda m: (self.busy.stop('hdr'), self.status.setText(tr('Ghép lỗi: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _hdr_done(self, path):
        self.busy.stop('hdr')
        self.add_paths([path])
        if path in self.files:
            self.list.setCurrentRow(self.files.index(path))
        self.status.setText(tr('Đã ghép xong, lưu ở ') + path)

    def image_loaded(self):
        ctx = self.context()
        m = ctx.get('mask')
        shp = self.src.shape[:2]
        if m is None or m.shape != shp:
            m = np.zeros(shp, np.uint8)
            ctx['mask'] = m
        self.canvas.mask = m if self.b_brush.isChecked() else None
        self.canvas.brush = max(6, int(max(shp) * 0.02))

    def brush_mode(self, on):
        self.canvas.mode = 'brush' if on else None
        if self.src is not None:
            self.canvas.mask = self.context().get('mask') if on else None
        self.refresh()

    def clear_mask(self):
        m = self.context().get('mask')
        if m is not None:
            m[:] = 0
            self.canvas.update()
            self.refresh()

    def context(self):
        ctx = super().context()
        return ctx

    # ---------- xử lý ----------
    def process(self, img, p, ctx, full=False, progress=None):
        out = img
        if p.get('ai_nr') or p.get('ai_detail'):
            from engine import denoise_ai
            out = denoise_ai.apply(out, p, keep=not full)
        m = ctx.get('mask')
        if m is not None and m.any():
            mm = cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR) if m.shape != img.shape[:2] else m
            out = lap_vung(out, mm)
        dp = dev_params(**{k: p.get(k, 0) for k in LIGHT})
        if any(dp[k] for k in LIGHT):
            out = develop.apply(out, dp)
        if p.get('sky_blue') or p.get('sky_cloud') or p.get('sky_exp'):
            key = ('sky', out.shape)
            sm = ctx.get(key)
            if sm is None:
                sm = bele_troi.sky_mask(out)
                ctx[key] = sm
                self._sky_frac = float(sm.mean())
            out = bele_troi.sky(out, sm, p.get('sky_blue', 0), p.get('sky_cloud', 0), p.get('sky_exp', 0))
        if not p.get('_nogeo'):
            deg = p.get('rotate', 0) / 10
            if deg:
                out = rotate_fill(out, deg) if p.get('fill_edge') else geometry.rotate(out, deg)
            if p.get('ratio'):
                out = crop_ratio(out, p['ratio'], horizon_y(out))
        if full and p.get('scale', 1) > 1:
            out = upscale(out, p['scale'])
        return out


def main():
    from PySide6.QtWidgets import QApplication
    import app
    qa = QApplication(sys.argv)
    app.style(qa, 'BeLe')
    w = BeLeWindow()
    from apps.welcome import show_fit
    show_fit(w)
    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    if args:
        w.add_paths(args)
    from engine.he_may import on_file_open
    on_file_open(qa, w.add_paths)
    sys.exit(qa.exec())


if __name__ == '__main__':
    main()
