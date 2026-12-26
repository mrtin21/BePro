"""Khung dùng chung cho các phần mềm ảnh mới của bộ BePro (BeWe, BeLe).

Cột trái: danh sách ảnh · giữa: khung xem (giữ nút "Xem gốc" để so sánh, bấm điểm / tô vùng khi công cụ cần)
· phải: bảng công cụ do từng app tự dựng · dưới: Xuất ảnh này / Xuất tất cả.
Ảnh xuất vào thư mục con mang tên app cạnh ảnh gốc; ảnh gốc không bao giờ bị ghi đè.
App con chỉ cần viết build_panel() và process().
"""
import os

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from engine import imageio
from engine.i18n import tr

PREV = 1600                                       # cạnh dài ảnh xem trước


def to_qimage(rgb):
    a = np.ascontiguousarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))
    h, w = a.shape[:2]
    return QImage(a.data, w, h, w * 3, QImage.Format_RGB888).copy()


class StatusLabel(QLabel):
    """Dòng trạng thái: chữ dài KHÔNG được kéo giãn cửa sổ ra ngoài màn hình; tự cắt '…', rê chuột xem đủ."""
    def __init__(self, text=''):
        super().__init__()
        self._full = ''
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.setText(text)

    def setText(self, t):
        self._full = t or ''
        self.setToolTip(self._full if len(self._full) > 60 else '')
        self._fit()

    def text(self):
        return self._full

    def _fit(self):
        w = max(40, self.width() - 4)
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, w))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


class Canvas(QWidget):
    """Khung xem ảnh. mode: None | 'point' (bấm chọn một điểm) | 'brush' (tô vùng bằng chuột)."""
    clicked = Signal(float, float)                # toạ độ 0..1 trên ảnh
    painted = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.img = None                           # QImage đang hiện
        self.mode = None
        self.mask = None                          # uint8 HxW (cỡ ảnh xem trước) cho chế độ tô
        self.brush = 40                           # bán kính bút, tính theo điểm ảnh xem trước
        self.points = []                          # [(x, y)] 0..1, vẽ dấu thập
        self.ghost = []                           # [(x, y)] 0..1, điểm máy tự dò (vòng vàng, khách bấm để sửa)
        self.lines = []                           # [((x0,y0),(x1,y1))] 0..1, vẽ đường gợi ý
        self._mouse = None

    def set_image(self, qimg):
        self.img = qimg
        self.update()

    def _rect(self):
        if self.img is None:
            return QRectF()
        W, H = self.width() - 16, self.height() - 16
        s = min(W / self.img.width(), H / self.img.height())
        w, h = self.img.width() * s, self.img.height() * s
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def _to_img(self, pos):
        r = self._rect()
        if r.isEmpty():
            return None
        x, y = (pos.x() - r.x()) / r.width(), (pos.y() - r.y()) / r.height()
        return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#1b1b1e'))
        if self.img is None:
            return
        r = self._rect()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(r, self.img)
        if self.mask is not None and self.mask.any():
            m = self.mask
            ov = np.zeros((m.shape[0], m.shape[1], 4), np.uint8)
            ov[..., 0] = 255
            ov[..., 1] = 60
            ov[..., 2] = 90
            ov[..., 3] = (m > 0) * 120
            q = QImage(ov.data, m.shape[1], m.shape[0], m.shape[1] * 4, QImage.Format_RGBA8888)
            p.drawImage(r, q)
        pen = QPen(QColor('#ffffff'), 2)
        p.setPen(pen)
        for (x0, y0), (x1, y1) in self.lines:
            p.drawLine(QPointF(r.x() + x0 * r.width(), r.y() + y0 * r.height()),
                       QPointF(r.x() + x1 * r.width(), r.y() + y1 * r.height()))
        for x, y in self.ghost:
            cx, cy = r.x() + x * r.width(), r.y() + y * r.height()
            p.setPen(QPen(QColor('#000000'), 4))
            p.drawEllipse(QPointF(cx, cy), 12, 12)
            p.setPen(QPen(QColor('#ffd23f'), 2))
            p.drawEllipse(QPointF(cx, cy), 12, 12)
            p.drawPoint(QPointF(cx, cy))
        for x, y in self.points:
            cx, cy = r.x() + x * r.width(), r.y() + y * r.height()
            p.setPen(QPen(QColor('#000000'), 4))
            p.drawEllipse(QPointF(cx, cy), 14, 14)
            p.setPen(QPen(QColor('#7CFC00'), 2))
            p.drawEllipse(QPointF(cx, cy), 14, 14)
            p.drawLine(QPointF(cx - 22, cy), QPointF(cx - 8, cy))
            p.drawLine(QPointF(cx + 8, cy), QPointF(cx + 22, cy))
            p.drawLine(QPointF(cx, cy - 22), QPointF(cx, cy - 8))
            p.drawLine(QPointF(cx, cy + 8), QPointF(cx, cy + 22))
        if self.mode == 'brush' and self._mouse is not None and self.mask is not None:
            rad = self.brush * r.width() / self.mask.shape[1]
            p.setPen(QPen(QColor('#ffffff'), 1.5))
            p.drawEllipse(self._mouse, rad, rad)

    def _paint_at(self, pos, erase=False):
        t = self._to_img(pos)
        if t is None or self.mask is None:
            return
        h, w = self.mask.shape
        cv2.circle(self.mask, (int(t[0] * w), int(t[1] * h)), int(self.brush), 0 if erase else 255, -1)
        self.update()

    def mousePressEvent(self, e):
        if self.mode == 'point':
            t = self._to_img(e.position())
            if t:
                self.clicked.emit(*t)
        elif self.mode == 'brush':
            self._paint_at(e.position(), e.button() == Qt.RightButton)

    def mouseMoveEvent(self, e):
        self._mouse = e.position()
        if self.mode == 'brush' and e.buttons():
            self._paint_at(e.position(), bool(e.buttons() & Qt.RightButton))
        elif self.mode == 'brush':
            self.update()

    def mouseReleaseEvent(self, e):
        if self.mode == 'brush':
            self.painted.emit()

    def wheelEvent(self, e):
        if self.mode == 'brush':
            self.brush = int(np.clip(self.brush * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15), 4, 400))
            self.update()


class Slider(QWidget):
    """Tên + thanh trượt + số. Bấm đúp vào tên để về mặc định."""
    changed = Signal()

    def __init__(self, label, lo, hi, val=0, tip=''):
        super().__init__()
        self.default = val
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 2, 0, 2)
        v.setSpacing(0)
        h = QHBoxLayout()
        self.name = QLabel(tr(label))
        self.num = QLabel(str(val))
        self.num.setAlignment(Qt.AlignRight)
        self.num.setFixedWidth(44)
        h.addWidget(self.name, 1)
        h.addWidget(self.num)
        v.addLayout(h)
        self.s = QSlider(Qt.Horizontal)
        self.s.setRange(lo, hi)
        self.s.setValue(val)
        self.s.valueChanged.connect(self._ch)
        v.addWidget(self.s)
        if tip:
            self.setToolTip(tr(tip))
        self.name.mouseDoubleClickEvent = lambda e: self.s.setValue(self.default)

    def _ch(self, x):
        self.num.setText(str(x))
        self.changed.emit()

    def value(self):
        return self.s.value()

    def set(self, x):
        self.s.setValue(int(x))


class PhotoTool(QMainWindow):
    NAME = 'BeXX'
    SUB = ''

    def __init__(self):
        super().__init__()
        from app import Job
        self.Job = Job
        self.pool = QThreadPool.globalInstance()
        self.setAcceptDrops(True)
        self.files, self.cur = [], -1
        self.src = None                           # ảnh xem trước gốc (float RGB)
        self.ctx = {}                             # đường dẫn -> dữ liệu riêng từng ảnh (vùng tô, điểm…)
        self.sliders = {}
        self._gen = 0
        self._result = None
        self._timer = QTimer(self, singleShot=True, interval=180)
        self._timer.timeout.connect(self._render)

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(8, 8, 8, 8)
        h.setSpacing(8)
        # trái: danh sách ảnh
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QSize(130, 96))
        self.list.setGridSize(QSize(146, 130))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        self.list.setWordWrap(True)
        self.list.setFixedWidth(320)
        from engine import theme
        self.list.setStyleSheet(f'QListWidget::item:selected {{ background: {theme.color(self.NAME, 1)}; color: #111; }}')
        self.list.setSelectionMode(QListWidget.ExtendedSelection)   # Ctrl / Shift + bấm, Ctrl+A: chọn nhiều ảnh
        self.list.currentRowChanged.connect(self.select)
        self.list.itemSelectionChanged.connect(self.selection_changed)
        from PySide6.QtGui import QKeySequence, QShortcut
        sa = QShortcut(QKeySequence.SelectAll, self)
        sa.activated.connect(self.select_all)
        left.addWidget(self.list, 1)
        r = QHBoxLayout()
        for text, fn in (('⌂', self.toggle_welcome), ('Mở thư mục', self.open_folder), ('＋ Ảnh', self.open_files),
                         ('Bỏ hết', self.clear)):
            b = QPushButton(tr(text))
            b.clicked.connect(fn)
            r.addWidget(b)
        left.addLayout(r)
        h.addLayout(left)

        # giữa: khung xem + welcome
        self.center = QStackedWidget()
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(0, 0, 0, 0)
        self.canvas = Canvas()
        mv.addWidget(self.canvas, 1)
        from apps.tien_trinh import BusyBar
        self.busy = BusyBar(theme.color(self.NAME, 1))
        mv.addWidget(self.busy)
        bar = QHBoxLayout()
        self.b_orig = QPushButton(tr('Giữ để xem gốc'))
        self.b_orig.pressed.connect(lambda: self._show(True))
        self.b_orig.released.connect(lambda: self._show(False))
        bar.addWidget(self.b_orig)
        self.status = StatusLabel('')
        self.status.setObjectName('hint')
        bar.addWidget(self.status, 1)
        self.b_one = QPushButton(tr('Xuất ảnh đang chọn'))
        self.b_one.clicked.connect(lambda: self.export(False))
        self.b_all = QPushButton(tr('Xuất tất cả'))
        self.b_all.setObjectName('accent')
        self.b_all.clicked.connect(lambda: self.export(True))
        bar.addWidget(self.b_one)
        bar.addWidget(self.b_all)
        mv.addLayout(bar)
        from apps.welcome import Welcome
        self.welcome = Welcome(self.NAME, [('Mở thư mục ảnh', self.open_folder, True), ('Mở ảnh', self.open_files, False)])
        self.center.addWidget(self.welcome)
        self.center.addWidget(mid)
        self.mid = mid
        h.addWidget(self.center, 1)

        # phải: công cụ
        panel = QWidget()
        panel.setObjectName('side')
        self.pv = QVBoxLayout(panel)
        self.pv.setContentsMargins(12, 10, 12, 10)
        self.build_panel(self.pv)
        self.pv.addStretch(1)
        sc = QScrollArea()
        sc.setWidget(panel)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setFixedWidth(370)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        fit_panel(panel)
        h.addWidget(sc)
        self.setCentralWidget(root)

    # ---------- dựng bảng công cụ ----------
    def build_panel(self, v):
        pass

    def section(self, v, title):
        lab = QLabel(tr(title))
        lab.setStyleSheet('font-weight:700;font-size:12.5pt;margin-top:10px')
        v.addWidget(lab)

    def slider(self, v, key, label, lo, hi, val=0, tip=''):
        s = Slider(label, lo, hi, val, tip)
        s.changed.connect(self.refresh)
        v.addWidget(s)
        self.sliders[key] = s
        return s

    def button(self, v, text, fn, tip='', accent=False):
        b = QPushButton(tr(text))
        if accent:
            b.setObjectName('accent')
        if tip:
            b.setToolTip(tr(tip))
        b.clicked.connect(fn)
        v.addWidget(b)
        return b

    def params(self):
        return {k: s.value() for k, s in self.sliders.items()}

    # ---------- xử lý (app con viết) ----------
    def process(self, img, p, ctx, full=False, progress=None):
        return img

    def context(self):
        p = self.cur_path()
        return self.ctx.setdefault(p, {}) if p else {}

    # ---------- danh sách ảnh ----------
    def cur_path(self):
        return self.files[self.cur] if 0 <= self.cur < len(self.files) else None

    def toggle_welcome(self):
        if self.center.currentWidget() is self.welcome and self.files:
            self.center.setCurrentWidget(self.mid)
        else:
            self.center.setCurrentWidget(self.welcome)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls()])

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục ảnh'))
        if d:
            self.clear()
            self.add_paths([d])

    def open_files(self):
        exts = ' '.join('*' + e for e in sorted(imageio.IMG_EXT))
        fs, _ = QFileDialog.getOpenFileNames(self, tr('Chọn ảnh'), '', tr('Ảnh') + f' ({exts} {exts.upper()})')
        if fs:
            self.add_paths(fs)

    def clear(self):
        self.files, self.cur, self.src = [], -1, None
        self.ctx.clear()
        self.list.clear()
        self.canvas.set_image(None)
        self.center.setCurrentWidget(self.welcome)

    def add_paths(self, paths):
        new = []
        for p in paths:
            if os.path.isdir(p):
                try:
                    new += [os.path.join(p, f) for f in sorted(os.listdir(p), key=str.lower)]
                except OSError:
                    pass
            else:
                new.append(p)
        have = set(self.files)
        new = [p for p in new if os.path.isfile(p) and imageio.is_image(p) and p not in have]
        if not new:
            self.status.setText(tr('Không có ảnh nào đọc được ở đây.'))
            return
        start = len(self.files)
        for p in new:
            self.files.append(p)
            it = QListWidgetItem(os.path.basename(p))
            it.setToolTip(p)
            self.list.addItem(it)
        self.center.setCurrentWidget(self.mid)
        self.status.setText(f'{len(self.files)} ' + tr('ảnh'))
        if self.cur < 0:
            self.list.setCurrentRow(start)
        self.files_changed()

        cache = getattr(self, 'CACHE_THUMBS', False)

        def work(sig, items):
            from engine import bo_nho
            for k, (i, p) in enumerate(items):
                try:
                    a = bo_nho.proxy_get(p, 260) if cache else None     # BeWe: ảnh nhỏ lần trước, khỏi đọc lại
                    if a is not None:
                        a = a.astype(np.float32) / 255
                    else:
                        a = imageio.load_thumb(p, 260)
                        if cache:
                            bo_nho.proxy_put(p, 260, (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))
                    self._thumbs[i] = to_qimage(a)
                except Exception:
                    pass
                sig.progress.emit(i, '')
                if cache and k % 200 == 199:
                    bo_nho.save()
            if cache:
                bo_nho.save()
            return True
        self._thumbs = getattr(self, '_thumbs', {})
        self._nthumb = getattr(self, '_nthumb', 0)
        self._tthumb = getattr(self, '_tthumb', 0) + len(new)
        self.busy.start('thumb', 'Đang nạp ảnh', self._tthumb)
        self.busy.step('thumb', self._nthumb)
        j = self.Job(work, list(enumerate(new, start)))
        j.sig.progress.connect(self._thumb_ready)
        j.sig.done.connect(self._thumbs_done)
        j.sig.fail.connect(lambda m: self._thumbs_done(None))
        self.pool.start(j)

    def files_changed(self):
        pass

    # ---------- chọn nhiều ảnh ----------
    def select_all(self):
        from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QPlainTextEdit, QTextEdit)):     # đang gõ chữ: Ctrl+A chọn chữ như thường
            fw.selectAll()
            return
        self.list.selectAll()

    def selected_files(self):
        """Ảnh đang chọn, theo thứ tự danh sách (ít nhất 1: ảnh đang xem)."""
        rows = sorted(self.list.row(it) for it in self.list.selectedItems())
        fs = [self.files[r] for r in rows if 0 <= r < len(self.files)]
        return fs or ([self.cur_path()] if self.cur_path() else [])

    def selection_changed(self):
        n = len(self.list.selectedItems())
        if n > 1:
            self.status.setText(f'{tr("Đang chọn")} {n}/{len(self.files)} {tr("ảnh")}')

    def _thumbs_done(self, _):
        if self._nthumb >= self._tthumb:
            self._nthumb = self._tthumb = 0
            self.busy.stop('thumb')

    def _thumb_ready(self, i, _):
        self._nthumb += 1
        self.busy.step('thumb', self._nthumb)
        q = self._thumbs.get(i)
        it = self.list.item(i)
        if q is not None and it is not None:
            it.setIcon(QIcon(QPixmap.fromImage(q)))

    def select(self, row):
        if row < 0 or row >= len(self.files):
            return
        self.cur = row
        p = self.files[row]
        self.status.setText(tr('Đang đọc ảnh…'))
        self.busy.start('load', 'Đang đọc ảnh ' + os.path.basename(p))

        def work(sig, p):
            rgb, meta = imageio.load(p, PREV)
            return p, rgb
        j = self.Job(work, p)
        j.sig.done.connect(self._loaded)
        j.sig.fail.connect(lambda m: (self.busy.stop('load'), self.status.setText(tr('Không đọc được ảnh này.'))))
        self.pool.start(j)

    def _loaded(self, res):
        p, rgb = res
        if p != self.cur_path():
            return
        self.busy.stop('load')
        self.src = rgb
        self.status.setText(f'{os.path.basename(p)} · {self.cur + 1}/{len(self.files)}')
        self.image_loaded()
        self.refresh()

    def image_loaded(self):
        pass

    # ---------- xem trước ----------
    def refresh(self):
        self._timer.start()

    def _render(self):
        if self.src is None:
            return
        self._gen += 1
        gen, img, p, ctx = self._gen, self.src, self.params(), dict(self.context())

        def work(sig, gen, img, p, ctx):
            return gen, self.process(img, p, ctx, full=False)
        self.busy.start('render', 'Đang tạo ảnh xem trước…')
        j = self.Job(work, gen, img, p, ctx)
        j.sig.done.connect(self._rendered)
        j.sig.fail.connect(lambda m: (self.busy.stop('render'),
                                      self.status.setText(tr('Lỗi xử lý: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _rendered(self, res):
        gen, out = res
        if gen != self._gen:
            return
        self.busy.stop('render')
        self._result = to_qimage(out)
        self._show(False)

    def _show(self, orig):
        if orig and self.src is not None:
            self.canvas.set_image(to_qimage(self.src))
        elif self._result is not None:
            self.canvas.set_image(self._result)

    # ---------- xuất ----------
    def out_path(self, src, suffix=''):
        d = os.path.join(os.path.dirname(src), self.NAME)
        os.makedirs(d, exist_ok=True)
        base = os.path.splitext(os.path.basename(src))[0]
        path = os.path.join(d, f'{base}{suffix}.jpg')
        if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(src)):
            path = os.path.join(d, f'{base}_{self.NAME}.jpg')
        return path

    def export(self, all_files):
        if not self.files:
            return
        items = list(self.files) if all_files else self.selected_files()
        p = self.params()
        ctxs = {f: dict(self.ctx.get(f, {})) for f in items}
        self.b_one.setEnabled(False)
        self.b_all.setEnabled(False)

        def work(sig, items, p, ctxs):
            done = []
            for i, f in enumerate(items):
                sig.progress.emit(i, os.path.basename(f))
                rgb, meta = imageio.load(f)
                out = self.process(rgb, p, ctxs[f], full=True)
                done.append(imageio.save(out, self.out_path(f), meta, src=f))
            return done
        j = self.Job(work, items, p, ctxs)
        self.busy.start('export', 'Đang xuất ảnh', len(items))
        j.sig.progress.connect(lambda i, n: (self.busy.step('export', i, tr('Đang xuất ảnh') + f' {i + 1}/{len(items)}: {n}'),
                                             self.status.setText(tr('Đang xuất ') + f'{i + 1}/{len(items)}: {n}')))
        j.sig.done.connect(self._exported)
        j.sig.fail.connect(self._export_fail)
        self.pool.start(j)

    def _exported(self, done):
        self.busy.stop('export')
        self.b_one.setEnabled(True)
        self.b_all.setEnabled(True)
        if done:
            self.status.setText(tr('Đã xuất ') + f'{len(done)} ' + tr('ảnh vào') + f' {os.path.dirname(done[0])}')

    def _export_fail(self, m):
        self.busy.stop('export')
        self.b_one.setEnabled(True)
        self.b_all.setEnabled(True)
        self.status.setText(tr('Xuất lỗi: ') + m.strip().splitlines()[-1])


def fit_panel(panel):
    """Bảng công cụ không bao giờ tràn ngang: ô chọn co theo bề rộng, chữ dài tự xuống dòng."""
    from PySide6.QtWidgets import QComboBox, QSizePolicy
    for c in panel.findChildren(QComboBox):
        c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(8)
        c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    for b in panel.findChildren(QPushButton):
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    for lab in panel.findChildren(QLabel):
        lab.setWordWrap(True)


def dev_params(**kw):
    """Bộ thông số develop.apply với mọi khoá = 0, rồi gán các khoá truyền vào."""
    from engine import develop
    p = {k: 0 for k in develop.KEYS}
    p.update({k: v for k, v in kw.items() if v})
    return p


def upscale(img, factor):
    """Phóng to bằng nội suy Lanczos + làm nét nhẹ có ngưỡng (không phải AI)."""
    if factor <= 1:
        return img
    h, w = img.shape[:2]
    out = cv2.resize(img, (w * factor, h * factor), interpolation=cv2.INTER_LANCZOS4)
    bl = cv2.GaussianBlur(out, (0, 0), 0.8 * factor)
    hp = out - bl
    hp = np.sign(hp) * np.maximum(np.abs(hp) - 0.004, 0)
    return np.clip(out + 0.6 * hp, 0, 1).astype(np.float32)
