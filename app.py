"""BeSe (phát triển bởi Lưu Thành Đạt) — giao diện chính (PySide6). Chạy hoàn toàn trên máy, không cần mạng."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor
import re
import os
import sys
import time
import traceback

import cv2
import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QRadioButton, QToolButton, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QProgressDialog, QPushButton, QScrollArea, QSlider, QSplitter, QStackedWidget, QTabWidget, QToolBar, QVBoxLayout,
                               QSizePolicy, QWidget)

from engine import denoise_ai, autoedit, background, cull, develop, geometry, imageio, looks, openeyes
from engine.i18n import LANG, load_config, save_config, tr
import icons
from engine.ai import AI, Analysis
from engine.retouch import CHOICES, GROUPS, SPECS, auto_params, beme_auto, clean_params, default_params, needs_person, render

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PRESET_DIR = os.path.join(APP_DIR, 'presets')          # preset có sẵn
from engine.he_may import user_dir as _user_dir   # noqa: E402
USER_DIR = _user_dir(APP_DIR)                          # Windows: = APP_DIR · Mac .app: ~/Library/Application Support/BePro
USER_PRESET_DIR = os.path.join(USER_DIR, 'presets')    # preset người dùng lưu
from engine import perf
ACCENT = ['#ff7fb5']               # màu chính của app (khung cắt, ô lỗi); style() đặt theo app
LEVEL_W = (2080, 1795, 1485)  # bề rộng cửa sổ cần cho từng mức thanh trên cùng (mức 3 cho màn hẹp hơn nữa)
PREVIEW = perf.PREVIEW      # cạnh dài ảnh xem trước (máy yếu nhỏ hơn)
FAST = perf.FAST            # cạnh dài ảnh xem nhanh khi đang kéo
LOGO = os.path.join(APP_DIR, 'assets', 'logo.png')
ICON = os.path.join(APP_DIR, 'assets', 'icon.ico')
from engine.version import VERSION as _V, DATE as _VD
VERSION = f'{_V} · {_VD}'
SETTINGS_FILE = '_retouch_settings.json'          # tên cũ: bản trước ghi cạnh ảnh, nay chỉ còn ĐỌC để nhận lại
# nhớ thông số đã chỉnh: cất trong thư mục riêng của phần mềm, KHÔNG ghi file lạ vào thư mục ảnh của khách
from engine.he_may import data_dir as _data_dir, open_path as _open_path   # noqa: E402
MEMO_DIR = _data_dir('nho_chinh')


def memo_file(folder):
    import hashlib
    key = os.path.normcase(os.path.abspath(folder)).encode('utf-8')
    return os.path.join(MEMO_DIR, hashlib.md5(key).hexdigest()[:20] + '.json')


def to_qimage(rgb):
    a = np.ascontiguousarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))
    h, w = a.shape[:2]
    return QImage(a.data, w, h, 3 * w, QImage.Format_RGB888).copy()


# ---------------- luồng nền ----------------
BEME_LEVELS = (0.45, 0.7, 1.0)    # Nhẹ / Vừa / Đậm


class Sig(QObject):
    done = Signal(object)
    fail = Signal(str)
    progress = Signal(int, str)


class Job(QRunnable):
    """Việc chạy nền. Giữ tham chiếu tới việc và đối tượng tín hiệu cho tới khi kết quả đã về luồng giao diện:
    nếu không, Python có thể dọn mất đối tượng tín hiệu trước khi tín hiệu kịp tới, app treo ở "Đang phân tích…"."""
    _live = set()

    def __init__(self, fn, *a):
        super().__init__()
        self.setAutoDelete(False)
        self.fn, self.a, self.sig = fn, a, Sig()
        Job._live.add(self)
        self.sig.done.connect(self._release)
        self.sig.fail.connect(self._release)

    def _release(self, *_):
        QTimer.singleShot(0, lambda: Job._live.discard(self))

    closing = False                       # app đang tắt: bỏ qua kết quả, không báo lỗi

    def run(self):
        if Job.closing:
            return
        try:
            res = self.fn(self.sig, *self.a)
        except Exception:
            if Job.closing:
                return
            try:
                self.sig.fail.emit(traceback.format_exc())
            except RuntimeError:
                pass
            return
        try:
            self.sig.done.emit(res)
        except RuntimeError:
            pass


OWN_KEYS = ('open_eyes', 'eye_donor')     # thông số riêng từng ảnh: không truyền sang ảnh khác, không vào preset


def _sync_keys():
    """Mục → các thông số được chép khi đồng bộ (bỏ mở mắt và khung cắt riêng của từng ảnh)."""
    d = {}
    for t, items in GROUPS:
        if t.startswith('_') or t == 'Tổng':
            continue
        d[t] = tuple(k for k, *_ in items if k not in OWN_KEYS)
    d['Nền'] += ('bg_file',)
    d['Áp màu'] += ('lut_file',)
    d['Watermark'] += ('wm_text', 'wm_logo')
    d['Da'] = ('beauty',) + d['Da']
    return d


SYNC_KEYS = _sync_keys()


def inherit(params):
    """Bản sao thông số để dùng cho ảnh khác: bỏ các thông số riêng của ảnh (mở mắt)."""
    d = dict(params)
    d['open_eyes'] = 0
    d['eye_donor'] = ''
    return d


def list_dir(d):
    """Các file trong thư mục (không đọc được thư mục thì trả về rỗng thay vì báo lỗi)."""
    try:
        return [os.path.join(d, f) for f in sorted(os.listdir(d), key=str.lower)]
    except OSError:
        return []


def bad_thumb():
    """Ô ảnh nhỏ cho file không đọc được."""
    pm = QPixmap(150, 100)
    pm.fill(QColor(48, 48, 52))
    p = QPainter(pm)
    p.setPen(QColor(ACCENT[0]))
    f = p.font()
    f.setPointSize(26)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, '⚠')
    p.end()
    return pm


class UserError(Exception):
    """Lỗi cần báo cho người dùng bằng lời dễ hiểu (file hỏng…), không phải lỗi chương trình."""


class Photo:
    def __init__(self, path):
        self.path = path
        self.preview = None      # RGB float ở cạnh dài PREVIEW
        self.analysis = None
        self.params = None
        self.thumb = None
        self.small = None        # bản nhỏ để xem nhanh khi đang kéo thanh trượt
        self.cache = {}          # nhớ kết quả bước da (ảnh xem trước)
        self.cache_small = {}
        self.full = None         # ảnh gốc đủ độ phân giải (chỉ giữ cho ảnh đang xem)
        self.cache_full = {}
        self.cull = None         # kết quả lọc ảnh AI: (verdict, điểm, lý do)
        self.pix = None          # ảnh nhỏ gốc (để vẽ huy hiệu lọc ảnh)


# ---------------- khung xem ảnh ----------------
class Viewer(QWidget):
    """Xem ảnh: lăn chuột để zoom, kéo để di chuyển; chế độ Chia đôi kéo vạch giữa để so sánh.
    Chế độ cắt: kéo trong khung để dời, kéo 4 góc / 4 cạnh để đổi cỡ (giữ tỉ lệ nếu đã chọn)."""
    cropChanged = Signal(float, float, float, float)
    picked = Signal(float, float)

    def __init__(self):
        super().__init__()
        self.pick_mode = False   # chấm chọn điểm trắng
        self.crop_mode = False
        self.crop = (0.0, 0.0, 1.0, 1.0)
        self.ratio = None        # tỉ lệ rộng/cao theo pixel, None = tự do
        self.grid = 0
        self.before = self.after = None
        self.mode = 'after'      # after | before | split
        self.split = 0.5
        self.zoom = None         # None = vừa khung (tỉ lệ tính theo ảnh xem trước)
        self.center = QPointF(0.5, 0.5)
        self.hi = None           # (trước, sau) bản nét độ phân giải gốc, vẽ đè khi phóng to
        self.native = 1.0        # cạnh ảnh gốc / cạnh ảnh xem trước
        self._drag = None
        self.peek = False
        self.setMouseTracking(True)
        self.setMinimumSize(400, 300)
        self.setFocusPolicy(Qt.StrongFocus)

    zoomed = Signal()

    def set_images(self, before, after, keep_view=True):
        self.before, self.after = before, after
        self.hi = None
        if not keep_view:
            self.zoom, self.center = None, QPointF(0.5, 0.5)
        self.update()

    def _scale(self):
        img = self.after or self.before
        if img is None:
            return 1
        fit = min(self.width() / img.width(), self.height() / img.height())
        return fit if self.zoom is None else self.zoom

    def _rect(self):
        img = self.after or self.before
        s = self._scale()
        w, h = img.width() * s, img.height() * s
        x = self.width() / 2 - self.center.x() * w
        y = self.height() / 2 - self.center.y() * h
        if self.zoom is None:
            x, y = (self.width() - w) / 2, (self.height() - h) / 2
        return QRectF(x, y, w, h)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(28, 28, 30))
        img = self.after or self.before
        if img is None:
            if os.path.exists(LOGO):
                if not hasattr(self, '_logo'):
                    self._logo = QPixmap(LOGO).scaled(120, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                p.drawPixmap(int(self.width() / 2 - 60), int(self.height() / 2 - 170), self._logo)
            p.setPen(QColor(150, 150, 150))
            p.drawText(self.rect(), Qt.AlignCenter, tr('Kéo thả ảnh hoặc thư mục vào đây\nhoặc bấm "Mở thư mục"'))
            return
        r = self._rect()
        mode = 'before' if self.peek else self.mode
        hb, ha = self.hi if (self.hi and not self.crop_mode) else (None, None)
        B, A = hb or self.before, ha or self.after
        eff = self._scale() * (img.width() / A.width() if A is not None else 1)
        p.setRenderHint(QPainter.SmoothPixmapTransform, eff < 1.5)
        draw = lambda im: self._draw(p, r, im)
        if mode == 'before' and self.before is not None:
            draw(B)
        elif mode == 'split' and self.before is not None and self.after is not None:
            sx = self.width() * self.split
            p.save(); p.setClipRect(QRectF(0, 0, sx, self.height())); draw(B); p.restore()
            p.save(); p.setClipRect(QRectF(sx, 0, self.width() - sx, self.height())); draw(A); p.restore()
            p.setPen(QPen(QColor(255, 255, 255, 220), 2))
            p.drawLine(int(sx), 0, int(sx), self.height())
            self._pill(p, int(sx) - 92, 12, 'TRƯỚC')
            self._pill(p, int(sx) + 10, 12, 'SAU')
        else:
            draw(A or B)
        if self.crop_mode:
            self._paint_crop(p, r)
        elif self.grid:
            self._paint_grid(p, r)
        if self.peek or mode == 'before':
            self._pill(p, 12, 12, 'ẢNH GỐC')

    def _draw(self, p, r, im):
        """Chỉ vẽ phần ảnh đang thấy trên màn hình (ảnh gốc 30–60MP vẫn kéo mượt)."""
        vis = r.intersected(QRectF(self.rect()))
        if vis.isEmpty():
            return
        sx, sy = im.width() / r.width(), im.height() / r.height()
        src = QRectF((vis.x() - r.x()) * sx, (vis.y() - r.y()) * sy, vis.width() * sx, vis.height() * sy)
        p.drawImage(vis, im, src)

    def _crop_rect(self, r=None):
        r = r or self._rect()
        x, y, w, h = self.crop
        return QRectF(r.x() + x * r.width(), r.y() + y * r.height(), w * r.width(), h * r.height())

    def _paint_grid(self, p, c):
        p.setPen(QPen(QColor(255, 255, 255, 150), 1))
        L = lambda x0, y0, x1, y1: p.drawLine(QPointF(c.x() + x0 * c.width(), c.y() + y0 * c.height()),
                                              QPointF(c.x() + x1 * c.width(), c.y() + y1 * c.height()))
        g = self.grid or 1
        if g == 1:
            for t in (1 / 3, 2 / 3):
                L(t, 0, t, 1); L(0, t, 1, t)
        elif g == 2:
            L(0, 0, 1, 1); L(1, 0, 0, 1)
        elif g == 3:
            for t in (0.382, 0.618):
                L(t, 0, t, 1); L(0, t, 1, t)
        elif g == 4:
            for t in (.25, .5, .75):
                L(t, 0, t, 1); L(0, t, 1, t)

    def _paint_crop(self, p, r):
        c = self._crop_rect(r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        shade = QPainterPath()
        shade.setFillRule(Qt.OddEvenFill)
        shade.addRect(r)
        shade.addRect(c)
        p.drawPath(shade)
        self._paint_grid(p, c)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ACCENT[0]), 2))
        p.drawRect(c)
        p.setPen(QPen(QColor(255, 255, 255), 4))
        k = 18
        for (x, y, dx, dy) in ((c.left(), c.top(), 1, 1), (c.right(), c.top(), -1, 1),
                               (c.left(), c.bottom(), 1, -1), (c.right(), c.bottom(), -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * k, y)); p.drawLine(QPointF(x, y), QPointF(x, y + dy * k))
        x, y, w, h = self.crop
        img = self.after or self.before
        if img is not None:
            self._pill(p, int(c.x()) + 8, int(c.bottom()) - 36, f'{w * 100:.0f}%')

    def _hit(self, pos):
        c = self._crop_rect()
        t = 16
        hx = 'l' if abs(pos.x() - c.left()) < t else 'r' if abs(pos.x() - c.right()) < t else ''
        hy = 't' if abs(pos.y() - c.top()) < t else 'b' if abs(pos.y() - c.bottom()) < t else ''
        inside_y = c.top() - t < pos.y() < c.bottom() + t
        inside_x = c.left() - t < pos.x() < c.right() + t
        if hx and hy:
            return hx + hy
        if hx and inside_y:
            return hx
        if hy and inside_x:
            return hy
        if c.contains(pos):
            return 'move'
        return None

    def _drag_crop(self, kind, start, c0, pos):
        r = self._rect()
        img = self.after or self.before
        W, H = img.width(), img.height()
        dx, dy = (pos.x() - start.x()) / r.width(), (pos.y() - start.y()) / r.height()
        x, y, w, h = c0
        mn = 0.03
        if kind == 'move':
            x = min(max(0, x + dx), 1 - w); y = min(max(0, y + dy), 1 - h)
            self.crop = (x, y, w, h)
            return
        l, t, rt, b = x, y, x + w, y + h
        if 'l' in kind: l = min(max(0, l + dx), rt - mn)
        if 'r' in kind: rt = max(min(1, rt + dx), l + mn)
        if 't' in kind: t = min(max(0, t + dy), b - mn)
        if 'b' in kind: b = max(min(1, b + dy), t + mn)
        w, h = rt - l, b - t
        if self.ratio:
            # giữ tỉ lệ: lấy cạnh đang kéo làm chuẩn, cạnh kia theo sau, neo góc đối diện
            if kind in ('l', 'r'):
                h = w * W / (H * self.ratio)
            elif kind in ('t', 'b'):
                w = h * H * self.ratio / W
            else:
                if w * W / (h * H) > self.ratio:
                    w = h * H * self.ratio / W
                else:
                    h = w * W / (H * self.ratio)
            # co lại nếu tràn mép
            s = min(1.0, (1 / w) if w > 1 else 1, (1 / h) if h > 1 else 1)
            w, h = w * s, h * s
            l = rt - w if 'l' in kind else (l if 'r' in kind else (x + (c0[2] - w) / 2))
            t = b - h if 't' in kind else (t if 'b' in kind else (y + (c0[3] - h) / 2))
            l = min(max(0, l), 1 - w); t = min(max(0, t), 1 - h)
        self.crop = (l, t, w, h)

    def _pill(self, p, x, y, text):
        r = QRectF(x, y, 82, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(r, 14, 14)
        p.setPen(QColor(255, 255, 255))
        p.drawText(r, Qt.AlignCenter, tr(text))

    def wheelEvent(self, e):
        img = self.after or self.before
        if img is None or self.crop_mode:
            return
        old = self._scale()
        r = self._rect()
        pos = e.position()
        u = (pos.x() - r.x()) / r.width()
        v = (pos.y() - r.y()) / r.height()
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        fit = min(self.width() / img.width(), self.height() / img.height())
        new = max(fit, min(max(16.0, 8 * self.native), old * f))   # tới 800% ảnh gốc
        self.zoom = None if abs(new - fit) < 1e-3 else new
        if self.zoom:
            w, h = img.width() * new, img.height() * new
            self.center = QPointF(u - (pos.x() - self.width() / 2) / w, v - (pos.y() - self.height() / 2) / h)
        self.update()
        self.zoomed.emit()

    def mousePressEvent(self, e):
        if self.pick_mode and (self.after or self.before) is not None and not self.crop_mode:
            r = self._rect()
            u = (e.position().x() - r.x()) / r.width()
            v = (e.position().y() - r.y()) / r.height()
            if 0 <= u <= 1 and 0 <= v <= 1:
                self.picked.emit(u, v)
            return
        if self.crop_mode and (self.after or self.before) is not None:
            k = self._hit(e.position())
            self._drag = ('crop', (k, e.position(), self.crop)) if k else None
            return
        if self.mode == 'split' and abs(e.position().x() - self.width() * self.split) < 12:
            self._drag = ('split', None)
        else:
            self._drag = ('pan', (e.position(), QPointF(self.center)))

    def mouseMoveEvent(self, e):
        if self.crop_mode and (self.after or self.before) is not None:
            if self._drag and self._drag[0] == 'crop':
                k, start, c0 = self._drag[1]
                self._drag_crop(k, start, c0, e.position())
                self.update()
            else:
                k = self._hit(e.position())
                cur = {'move': Qt.SizeAllCursor, 'l': Qt.SizeHorCursor, 'r': Qt.SizeHorCursor, 't': Qt.SizeVerCursor,
                       'b': Qt.SizeVerCursor, 'lt': Qt.SizeFDiagCursor, 'rb': Qt.SizeFDiagCursor,
                       'rt': Qt.SizeBDiagCursor, 'lb': Qt.SizeBDiagCursor}.get(k, Qt.ArrowCursor)
                self.setCursor(cur)
            return
        if self.pick_mode:
            self.setCursor(Qt.CrossCursor)
        elif self.mode == 'split' and abs(e.position().x() - self.width() * self.split) < 12:
            self.setCursor(Qt.SplitHCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        if not self._drag:
            return
        kind, data = self._drag
        if kind == 'split':
            self.split = min(0.98, max(0.02, e.position().x() / self.width()))
        elif self.zoom:
            start, c0 = data
            r = self._rect()
            d = e.position() - start
            self.center = QPointF(c0.x() - d.x() / r.width(), c0.y() - d.y() / r.height())
        self.update()

    def mouseReleaseEvent(self, e):
        if self._drag and self._drag[0] == 'crop':
            self.cropChanged.emit(*self.crop)
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        img = self.after or self.before
        if img is None or self.crop_mode:
            return
        if self.zoom is None:
            r = self._rect()
            self.center = QPointF((e.position().x() - r.x()) / r.width(), (e.position().y() - r.y()) / r.height())
            self.zoom = max(1.0, self.native)     # 100% điểm ảnh của ảnh gốc
        else:
            self.zoom = None
        self.update()
        self.zoomed.emit()


# ---------------- thanh trượt ----------------
class TLabel(QLabel):
    """Nhãn tự dịch nội dung theo ngôn ngữ đang chọn (dùng cho thanh trạng thái)."""
    def __init__(self, text=''):
        super().__init__(tr(text))

    def setText(self, text):
        super().setText(tr(text))


def card(title, grid=False):
    """Nhóm chỉnh có tiêu đề kèm icon (thay khung QGroupBox có chữ)."""
    box = QGroupBox()
    box.setObjectName('card')
    outer = QVBoxLayout(box)
    outer.setSpacing(2)
    head = QHBoxLayout()
    head.setSpacing(8)
    ic = QLabel()
    ic.setPixmap(icons.pixmap(icons.GROUP_ICONS.get(title, 'fx'), 20))
    lab = QLabel(tr(title))
    lab.setObjectName('cardtitle')
    head.addWidget(ic)
    head.addWidget(lab, 1)
    outer.addLayout(head)
    box.head = head
    if grid:
        inner = QGridLayout()
        outer.addLayout(inner)
        return box, inner
    return box, outer


class ParamSlider(QWidget):
    changed = Signal(str, int)

    def __init__(self, key, label, lo, hi, default):
        super().__init__()
        self.key, self.default = key, default
        g = QGridLayout(self)
        g.setContentsMargins(0, 2, 0, 2)
        self.name = QLabel(label)
        self.val = QLabel(str(default))
        self.val.setAlignment(Qt.AlignRight)
        self.val.setFixedWidth(46)
        self.s = QSlider(Qt.Horizontal)
        self.s.setRange(lo, hi)
        self.s.setValue(default)
        if hi - lo <= 1:
            self.s.setFixedWidth(60)
        g.addWidget(self.name, 0, 0)
        g.addWidget(self.val, 0, 1)
        g.addWidget(self.s, 1, 0, 1, 2)
        self.s.valueChanged.connect(self._on)
        self.setToolTip('Bấm đúp vào tên để về mặc định')

    def _on(self, v):
        self.val.setText(str(v))
        self.changed.emit(self.key, v)

    def set(self, v):
        self.s.blockSignals(True)
        self.s.setValue(v)
        self.val.setText(str(v))
        self.s.blockSignals(False)

    def mouseDoubleClickEvent(self, e):
        self.s.setValue(self.default)


class ParamChoice(QWidget):
    changed = Signal(str, int)

    def __init__(self, key, label, items, default):
        super().__init__()
        self.key, self.default = key, default
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        h.addWidget(QLabel(label))
        self.c = QComboBox()
        self.c.addItems(items)
        self.c.setCurrentIndex(default)
        h.addWidget(self.c, 1)
        self.c.currentIndexChanged.connect(lambda i: self.changed.emit(self.key, i))

    def set(self, v):
        self.c.blockSignals(True)
        self.c.setCurrentIndex(int(v))
        self.c.blockSignals(False)


class ParamSeg(QWidget):
    """Chọn bằng một hàng nút (vd. hướng nắng), cùng giao diện với ParamChoice."""
    changed = Signal(str, int)

    def __init__(self, key, label, items, default, marks):
        super().__init__()
        self.key, self.default = key, default
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 2, 0, 2)
        v.addWidget(QLabel(label))
        h = QHBoxLayout()
        h.setSpacing(4)
        self.bs = []
        for i, (t, m) in enumerate(zip(items, marks)):
            b = QPushButton(m)
            b.setCheckable(True)
            b.setToolTip(t)
            b.setMinimumWidth(40)
            b.clicked.connect(lambda _=False, k=i: (self.set(k), self.changed.emit(self.key, k)))
            h.addWidget(b)
            self.bs.append(b)
        v.addLayout(h)
        self.set(default)

    def set(self, v):
        for i, b in enumerate(self.bs):
            b.setChecked(i == int(v))


# ---------------- cửa sổ chính ----------------
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr('BeSe · sửa ảnh AI offline · phát triển bởi Lưu Thành Đạt') + f' · v{_V}')
        self.resize(1600, 980)
        self.setAcceptDrops(True)
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(2)
        self.photos = []
        self.cur = None
        self.base_params = default_params()
        self._gen = 0
        self._busy = False
        self._pending = False
        self._thumb_q = []

        self._undo, self._redo = [], []
        self._last_edit = 0.0

        # dưới cùng: dải ảnh
        self.list = QListWidget()
        self.list.setObjectName('film')
        self.list.setIconSize(QSize(150, 100))
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setFlow(QListWidget.LeftToRight)
        self.list.setWrapping(False)
        self.list.setMovement(QListWidget.Static)
        self.list.setGridSize(QSize(170, 132))
        self.list.setFixedHeight(156)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.select)
        self.list.setSelectionMode(QListWidget.ExtendedSelection)     # Ctrl / Shift để chọn nhiều ảnh (đồng bộ)

        # giữa: khung xem
        self.viewer = Viewer()
        self.viewer.grid = 0
        self.viewer.cropChanged.connect(self.on_crop)
        self.viewer.picked.connect(self.on_pick)

        # bên phải: bảng chỉnh
        side = QWidget()
        side.setObjectName('side')
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 10, 12, 10)
        sv.setSpacing(8)
        prow = QHBoxLayout()
        self.preset = QComboBox()
        self.preset.setObjectName('presets')
        self.preset.setMinimumWidth(170)
        self.preset.activated.connect(self.apply_preset)
        b_save = QPushButton('Lưu')
        b_save.setToolTip('Lưu cài đặt hiện tại thành preset theo gu riêng')
        b_save.clicked.connect(self.save_preset)
        prow.addWidget(QLabel('Preset'))
        prow.addWidget(self.preset, 1)
        prow.addWidget(b_save)
        sv.addLayout(prow)
        self.sliders = {}
        TABS = [('Sáng', ['Cân bằng trắng', 'Ánh sáng', 'Hiện diện', 'Đường cong']),
                ('Màu', ['Áp màu', 'Ánh nắng', 'HSL · Sắc độ', 'HSL · Bão hòa', 'HSL · Độ sáng', 'Chỉnh màu 3 vùng', 'Chi tiết', 'Ống kính', 'Hiệu ứng']),
                ('Da', ['Tổng', 'Da', 'Sáng da', 'Mắt · Miệng', 'Tóc']),
                ('Nắn', ['Nắn mặt', 'Nắn dáng']), ('Nền', ['Nền']), ('Cắt', ['Cắt ảnh']), ('Logo', ['Watermark'])]
        groups = dict(GROUPS)
        self.TABS = TABS
        self._auto_busy = False
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(20, 20))
        self.tab_names = []
        self.tabs.tabBar().setExpanding(False)
        self.tabs.setUsesScrollButtons(False)
        for tname, gnames in TABS:
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(4, 8, 4, 8)
            for title in gnames:
                box, bl = card(title)
                self._card_tools(box, title)
                for k, lab, lo, hi, d in groups[title]:
                    lab = tr(lab)
                    if k == 'sun_pos':
                        w = ParamSeg(k, lab, [tr(x) for x in CHOICES[k]], d,
                                     ['↖ ' + tr('Trên trái'), '↑', '↗ ' + tr('Trên phải'), '← ' + tr('Trái'), tr('Phải') + ' →'])
                    elif k in CHOICES:
                        w = ParamChoice(k, lab, [tr(x) for x in CHOICES[k]], d)
                    else:
                        if k.startswith('hsl_'):
                            hue = dict((c, h) for c, _, h in develop.HSL_COLORS)[k.split('_')[2]]
                            col = QColor.fromHsvF(hue / 360, 0.75, 0.95).name()
                            lab = f'<span style="color:{col}">●</span> {lab}'
                        w = ParamSlider(k, lab, lo, hi, d)
                    w.changed.connect(self.on_param)
                    bl.addWidget(w)
                    self.sliders[k] = w
                    if k == 'bg_mode':
                        self.bg_btn = QPushButton('Chọn ảnh nền…')
                        self.bg_btn.clicked.connect(self.pick_bg)
                        self.bg_lab = QLabel('')
                        self.bg_lab.setObjectName('hint')
                        bl.addWidget(self.bg_btn)
                        bl.addWidget(self.bg_lab)
                    if k == 'open_eyes':
                        rowe = QHBoxLayout()
                        self.oe_btn = QPushButton('👁 Mở mắt tự động')
                        self.oe_btn.setToolTip('Tìm tấm cùng loạt chụp có mắt mở của cùng người (cùng tư thế đầu), '
                                               'rồi ghép đôi mắt đó vào ảnh nhắm mắt; tự khớp ánh sáng, màu và độ nét')
                        self.oe_btn.clicked.connect(self.auto_open_eyes)
                        self.oe_pick = QPushButton('Chọn ảnh lấy mắt…')
                        self.oe_pick.setToolTip('Tự chọn một ảnh khác của cùng người, mắt mở, tư thế đầu gần giống')
                        self.oe_pick.clicked.connect(self.pick_eye_donor)
                        rowe.addWidget(self.oe_btn)
                        rowe.addWidget(self.oe_pick)
                        bl.addLayout(rowe)
                        self.oe_lab = QLabel('')
                        self.oe_lab.setObjectName('hint')
                        self.oe_lab.setWordWrap(True)
                        bl.addWidget(self.oe_lab)
                    if k == 'look_amt':
                        self.lut_btn = QPushButton('Nạp LUT (.cube)…')
                        self.lut_btn.setToolTip('Dùng bộ màu LUT 3D (.cube) của anh: từ Lightroom, Premiere, DaVinci hoặc mua ngoài')
                        self.lut_btn.clicked.connect(self.pick_lut)
                        self.lut_lab = QLabel('')
                        self.lut_lab.setObjectName('hint')
                        bl.addWidget(self.lut_btn)
                        bl.addWidget(self.lut_lab)
                    if k == 'bg_even':
                        self.even_btn = QPushButton('✦ Tự cân phông')
                        self.even_btn.setToolTip('Tự dò phông studio rồi làm đều sáng, đều màu, xóa nếp nhăn và vết bẩn trên phông')
                        self.even_btn.clicked.connect(self.auto_even)
                        bl.addWidget(self.even_btn)
                pl.addWidget(box)
            if tname == 'Sáng':
                gb, gl = card('Tự động', grid=True)
                self.pick_btn = QPushButton('⊕ Chấm điểm trắng')
                self.pick_btn.setCheckable(True)
                self.pick_btn.setToolTip('Bấm rồi chấm vào chỗ lẽ ra màu trắng/xám (áo trắng, tường xám) để cân trắng (W)')
                self.pick_btn.toggled.connect(self.toggle_pick)
                a_esc = QAction(self)
                a_esc.setShortcut(QKeySequence('Esc'))
                a_esc.triggered.connect(lambda: self.pick_btn.setChecked(False))
                self.addAction(a_esc)
                b_awb = QPushButton('Cân trắng tự động')
                b_awb.clicked.connect(self.auto_wb)
                b_atone = QPushButton('Ánh sáng tự động')
                b_atone.clicked.connect(self.auto_light)
                b_acol = QPushButton('Đặt lại sáng · màu')
                b_acol.clicked.connect(self.reset_develop)
                gl.addWidget(self.pick_btn, 0, 0)
                gl.addWidget(b_awb, 0, 1)
                gl.addWidget(b_atone, 1, 0)
                gl.addWidget(b_acol, 1, 1)
                pl.insertWidget(0, gb)
                h = QLabel('Thứ tự nên làm: cân trắng → phơi sáng → vùng sáng / vùng tối → điểm trắng / điểm đen → '
                           'tương phản, đường cong → màu. File RAW giữ được nhiều chi tiết vùng cháy và vùng tối hơn JPEG.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            if tname == 'Màu':
                h = QLabel('HSL: chỉnh riêng từng màu (vd. Cam + Đỏ cho màu da, Lam cho trời). '
                           'Chỉnh màu 3 vùng: chọn màu (độ, 0 đỏ · 30 cam · 60 vàng · 120 lục · 200 lam · 280 tím) rồi tăng độ đậm.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            if tname == 'Nắn':
                h = QLabel('Mẹo: 20–40 là tự nhiên. "Chân dài" cần ảnh toàn thân thấy rõ bàn chân.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            if tname == 'Nền':
                h = QLabel('Lần đầu dùng mục Nền ở mỗi ảnh mất khoảng 6 giây để tách người.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            if tname == 'Cắt':
                gb, gl = card('Bố cục', grid=False)
                b_lay = QPushButton('✦ Bố cục tự động')
                b_lay.setObjectName('accent')
                b_lay.setToolTip('Xoay thẳng theo đường ngang / dọc trong ảnh, đặt người theo quy tắc một phần ba, '
                                 'chừa khoảng trên đầu, không cắt vào mặt')
                b_lay.clicked.connect(lambda: self.auto_group('Cắt ảnh'))
                gl.addWidget(b_lay)
                self.grid_box = QComboBox()
                self.grid_box.addItems(geometry.GRIDS)
                self.grid_box.setCurrentIndex(1)
                self.grid_box.currentIndexChanged.connect(self.set_grid)
                gl.addWidget(QLabel('Lưới hướng dẫn'))
                gl.addWidget(self.grid_box)
                b_full = QPushButton('Khung về toàn ảnh')
                b_full.clicked.connect(self.crop_full)
                gl.addWidget(b_full)
                pl.addWidget(gb)
                h = QLabel('Kéo trong khung để dời, kéo góc hoặc cạnh để đổi cỡ. Chọn tỉ lệ thì khung giữ đúng tỉ lệ. '
                           'Rời tab Cắt để xem ảnh đã cắt. "Áp cho tất cả ảnh" áp tỉ lệ, xoay, lật; khung của từng ảnh giữ riêng.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            if tname == 'Logo':
                gb, gl = card('Nội dung', grid=False)
                gl.addWidget(QLabel('Chữ watermark'))
                self.wm_edit = QLineEdit()
                self.wm_edit.setPlaceholderText('vd. © Lưu Thành Đạt')
                self.wm_edit.textEdited.connect(self.on_wm_text)
                gl.addWidget(self.wm_edit)
                r2 = QHBoxLayout()
                b_logo = QPushButton('Chọn logo PNG…')
                b_logo.clicked.connect(self.pick_logo)
                b_nologo = QPushButton('Bỏ logo')
                b_nologo.clicked.connect(self.clear_logo)
                r2.addWidget(b_logo); r2.addWidget(b_nologo)
                gl.addLayout(r2)
                self.logo_lab = QLabel('')
                self.logo_lab.setObjectName('hint')
                gl.addWidget(self.logo_lab)
                pl.insertWidget(0, gb)
                h = QLabel('Có logo thì dùng logo, không thì dùng chữ. Logo nên là PNG nền trong suốt. '
                           'Watermark chỉ in vào ảnh xuất ra, ảnh gốc không đổi.')
                h.setObjectName('hint'); h.setWordWrap(True); pl.addWidget(h)
            pl.addStretch(1)
            sc = QScrollArea()
            sc.setWidget(page)
            sc.setWidgetResizable(True)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.tabs.addTab(sc, icons.icon(icons.TAB_ICONS.get(tname, 'fx'), 20), tr(tname))
            self.tab_names.append(tname)
        sv.addWidget(self.tabs, 1)
        # cột icon dọc bên trái bảng chỉnh (thay thanh tab ngang cho gọn, dễ nhìn)
        self.tabs.tabBar().hide()
        self.rail = QWidget()
        self.rail.setObjectName('rail')
        rl = QVBoxLayout(self.rail)
        rl.setContentsMargins(4, 10, 4, 10)
        rl.setSpacing(4)
        self.rail_btns = []
        for i, tname in enumerate(self.tab_names):
            b = QToolButton()
            b.setText(tr(tname))
            b.setIcon(icons.icon(icons.TAB_ICONS.get(tname, 'fx'), 26))
            b.setIconSize(QSize(26, 26))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setFixedSize(68, 62)
            b.clicked.connect(lambda _=False, i=i: self.tabs.setCurrentIndex(i))
            rl.addWidget(b)
            self.rail_btns.append(b)
        rl.addStretch(1)
        self.rail_btns[0].setChecked(True)
        self.tabs.currentChanged.connect(lambda i: self.rail_btns[i].setChecked(True))
        a_pick = QAction(self)
        a_pick.setShortcut(QKeySequence('W'))
        a_pick.triggered.connect(lambda: self.pick_btn.toggle())
        self.addAction(a_pick)
        self.tabs.currentChanged.connect(self.on_tab)
        row = QHBoxLayout()
        b_reset = QPushButton('Về mặc định')
        b_reset.clicked.connect(self.reset_params)
        b_sync = QPushButton('⇉ Đồng bộ thông số…')
        b_sync.setToolTip('Chép thông số của ảnh này sang các ảnh khác: chọn mục nào cần đồng bộ, '
                          'sang tất cả ảnh hoặc các ảnh đang chọn ở dải dưới (Ctrl / Shift + bấm)')
        b_sync.clicked.connect(lambda: self.sync_dialog())
        row.addWidget(b_reset)
        row.addWidget(b_sync)
        sv.addLayout(row)
        side.setFixedWidth(440)

        # thanh trên cùng
        top = QWidget()
        top.setObjectName('top')
        tl = QHBoxLayout(top)
        tl.setContentsMargins(12, 8, 12, 8)
        tl.setSpacing(6)
        if os.path.exists(LOGO):
            logo = QLabel()
            logo.setPixmap(QPixmap(LOGO).scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo.setCursor(Qt.PointingHandCursor)
            logo.setToolTip('Giới thiệu BeSe')
            logo.mousePressEvent = lambda e: self.about()
            tl.addWidget(logo)
        brand = QLabel('<span style="font-size:20pt;font-weight:700;color:#ff7fb5">BeSe</span>'
                       '<span style="color:#999">  by Lưu Thành Đạt</span>')
        tl.addWidget(brand)
        self.brand = brand
        tl.addSpacing(18)

        def btn(text, fn, key=None, tip=None, accent=False):
            b = QPushButton(text)
            b.clicked.connect(fn)
            if accent:
                b.setObjectName('accent')
            if key:
                a = QAction(self)
                a.setShortcut(QKeySequence(key))
                a.triggered.connect(fn)
                self.addAction(a)
                tip = (tip + ' ' if tip else '') + f'({key})'
            if tip:
                b.setToolTip(tip)
            tl.addWidget(b)
            return b

        self.b_home = btn('⌂', self.toggle_welcome, None, 'Trang chào')
        self.b_odir = btn('Mở thư mục', self.open_folder, 'Ctrl+O', 'Mở thư mục')
        self.b_ofile = btn('Mở ảnh', self.open_files, 'Ctrl+Shift+O', 'Mở ảnh')
        tl.addSpacing(10)
        self.b_undo = btn('↶ Hoàn tác', self.undo, 'Ctrl+Z', 'Hoàn tác')
        self.b_redo = btn('↷ Làm lại', self.redo, 'Ctrl+Y', 'Làm lại')
        b_beme = btn('✦ BeSe', self.auto_tone, 'Ctrl+T',
                     'Một chạm tự chỉnh: làm da tự nhiên, mắt sáng, tự cân phơi sáng và màu', accent=True)
        b_beme.setMinimumWidth(120)
        self.b_beme = b_beme
        self.beme_lv = QComboBox()
        self.beme_lv.addItems(['Mức: Nhẹ', 'Mức: Vừa', 'Mức: Đậm'])
        self.beme_lv.setToolTip('Mức của nút BeSe. Đổi mức thì ảnh vừa bấm BeSe được chỉnh lại theo mức mới.')
        self.beme_lv.setCurrentIndex(int(load_config().get('beme_level', 1)))
        self.beme_lv.currentIndexChanged.connect(self.on_beme_level)
        tl.addWidget(self.beme_lv)
        self.b_orig = btn('↺ Khôi phục gốc', self.restore_original, 'Ctrl+Shift+R',
                          'Bỏ mọi chỉnh sửa của ảnh đang xem, đưa về đúng ảnh gốc. Ctrl+Z để lấy lại.')
        tl.addSpacing(10)
        self.mode_box = QComboBox()
        self.mode_box.addItems(['Xem: Sau', 'Xem: Trước', 'Xem: Chia đôi'])
        self.mode_box.currentIndexChanged.connect(self.set_mode)
        tl.addWidget(self.mode_box)
        tl.addStretch(1)
        self.fmt = QComboBox()
        self.fmt.addItems(['JPEG 95%', 'TIFF 16-bit'])
        self.fmt.setMaximumWidth(125)
        tl.addWidget(self.fmt)
        self.dest = QComboBox()
        self.dest.setToolTip('Nơi lưu ảnh xuất')
        self.dest.setMaximumWidth(200)
        self._fill_dest(load_config().get('out_dir', ''))
        self.dest.activated.connect(self.on_dest)
        tl.addWidget(self.dest)
        self.b_exp1 = btn('Xuất ảnh này', self.export_one, 'Ctrl+E', 'Xuất ảnh này', accent=True)
        self.b_expall = btn('Xuất tất cả', self.export_all, 'Ctrl+Shift+E', 'Xuất tất cả', accent=True)
        btn('?', self.help, 'F1', 'Hướng dẫn')
        b_set = btn('', self.settings, None, 'Cài đặt')
        b_set.setIcon(icons.icon('gear', 20, '#dddddd'))
        b_set.setToolTip(tr('Cài đặt') + ' · ' + tr('Ngôn ngữ, hiệu năng máy'))
        self.b_about = btn('Giới thiệu', self.about, None, 'Thông tin phần mềm và tác giả')
        self._compact = -1

        from apps.welcome import Welcome
        self.welcome = Welcome('BeSe', [('Mở thư mục ảnh', self.open_folder, True), ('Mở ảnh', self.open_files, False)])
        self.center = QStackedWidget()
        self.center.addWidget(self.welcome)
        self.center.addWidget(self.viewer)
        mid = QSplitter()
        mid.addWidget(self.center)
        right = QWidget()
        rh = QHBoxLayout(right)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(0)
        rh.addWidget(self.rail)
        rh.addWidget(side)
        mid.addWidget(right)
        mid.setStretchFactor(0, 1)
        mid.setCollapsible(1, False)

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.top_wrap = QScrollArea()
        self.top_wrap.setWidget(top)
        self.top_wrap.setWidgetResizable(True)
        self.top_wrap.setFrameShape(QFrame.NoFrame)
        self.top_wrap.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.top_wrap.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.top_wrap.setStyleSheet('QScrollArea { background: #1d1d20; } QScrollBar:horizontal { height: 6px; }')
        self.top_wrap.setFixedHeight(top.sizeHint().height() + 6)
        cl.addWidget(self.top_wrap)
        cl.addWidget(mid, 1)
        cl.addWidget(self._cull_bar())
        cl.addWidget(self.list)
        self.setCentralWidget(central)

        self.status = TLabel('BeSe sẵn sàng. Ảnh xuất vào thư mục con BeSe, ảnh gốc không bị thay đổi.')
        self.statusBar().addWidget(self.status, 1)
        from apps.tien_trinh import BusyBar
        from engine import theme as _th
        self.busy = BusyBar(_th.color('BeSe', 1))
        self.busy.setFixedWidth(420)
        self.statusBar().addPermanentWidget(self.busy)
        if LANG != 'vi':
            translate_tree(self)
        for b, ic in ((self.b_undo, 'undo'), (self.b_redo, 'redo')):
            b.setText(b.text().lstrip('↶↷ '))
            b.setIcon(icons.icon(ic, 18, '#dddddd'))
        self._full_text = {b: b.text() for b in (self.b_undo, self.b_redo, self.b_exp1, self.b_expall, self.b_about,
                                                 self.b_odir, self.b_ofile, self.b_orig)}
        self._brand_full = self.brand.text()
        scr = QApplication.primaryScreen()
        self._set_compact(self._level_for(scr.availableGeometry().width() if scr else 1920))
        self._set_vcompact((scr.availableGeometry().height() if scr else 1040) < 860)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_now)
        # đang kéo: vẽ nhanh ở ảnh nhỏ; thả tay 0,35 giây: vẽ lại nét ở ảnh xem trước
        self._fast = False
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(lambda: self.request(immediate=True))
        # phóng to quá độ phân giải ảnh xem trước: dựng bản nét từ ảnh gốc
        self._hi_busy = False
        self._hi_gen = 0
        self.hi_timer = QTimer(self)
        self.hi_timer.setSingleShot(True)
        self.hi_timer.timeout.connect(self.render_hi)
        self.viewer.zoomed.connect(lambda: self.hi_timer.start(120))
        self.refresh_presets()
        try:
            os.makedirs(USER_PRESET_DIR, exist_ok=True)
        except OSError:
            pass

    # ----- mở ảnh -----
    # ---- thanh trên cùng tự gọn lại trên màn hình hẹp (laptop, màn phóng 125–150%) ----
    @staticmethod
    def _level_for(w):
        return 0 if w >= LEVEL_W[0] else 1 if w >= LEVEL_W[1] else 2 if w >= LEVEL_W[2] else 3

    def _set_compact(self, lv):
        if lv == self._compact:
            return
        self._compact = lv
        for b, t in self._full_text.items():
            b.setText(t)
        self.brand.setText(self._brand_full)
        self.mode_box.setMaximumWidth(16777215)
        self.dest.setMaximumWidth(200)
        self.fmt.setMaximumWidth(125)
        self.beme_lv.setMaximumWidth(16777215)
        self.b_beme.setMinimumWidth(120)
        self.brand.setVisible(True)
        if lv >= 1:
            self.brand.setText('<span style="font-size:20pt;font-weight:700;color:#ff7fb5">BeSe</span>')
            self.brand.setToolTip(tr('Phát triển bởi Lưu Thành Đạt'))
            self.b_undo.setText('')
            self.b_redo.setText('')
            self.b_about.setText('')
            self.b_about.setIcon(icons.icon('info', 20, '#dddddd'))
        else:
            self.b_about.setIcon(QIcon())
        top = self.brand.parentWidget()
        top.setStyleSheet('QPushButton { padding: 7px 9px; } QComboBox { padding-left: 6px; }' if lv >= 2 else '')
        top.layout().setSpacing(4 if lv >= 2 else 6)
        if lv >= 2:
            self.b_exp1.setText(tr('Xuất ảnh'))
            self.b_expall.setText(tr('Xuất hết'))
            self.mode_box.setMaximumWidth(120)
            self.dest.setMaximumWidth(170)
            self.b_orig.setText(tr('↺ Gốc'))
        if lv >= 3:                                      # màn rất hẹp (laptop 1280–1366, phóng chữ 125%)
            self.brand.setVisible(False)
            self.b_orig.setText('↺')
            self.b_odir.setText(tr('Thư mục'))
            self.b_ofile.setText(tr('Ảnh'))
            self.b_exp1.setText(tr('Xuất'))
            self.b_expall.setText(tr('Xuất hết'))
            self.b_beme.setMinimumWidth(90)
            self.mode_box.setMaximumWidth(105)
            self.beme_lv.setMaximumWidth(100)
            self.fmt.setMaximumWidth(100)
            self.dest.setMaximumWidth(125)

    def _set_vcompact(self, on):
        """Màn thấp (laptop 768 px, phóng chữ 125%): cột mục chỉ còn icon, dải ảnh thấp hơn để cửa sổ vừa màn hình."""
        if getattr(self, '_vcompact', None) == on:
            return
        self._vcompact = on
        for b, t in zip(self.rail_btns, self.tab_names):
            b.setToolButtonStyle(Qt.ToolButtonIconOnly if on else Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(68, 44 if on else 62)
            b.setToolTip(tr(t))
        self.list.setIconSize(QSize(110, 74) if on else QSize(150, 100))
        self.list.setGridSize(QSize(126, 100) if on else QSize(170, 132))
        self.list.setFixedHeight(118 if on else 156)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        scr = self.screen()
        sw = scr.availableGeometry().width() if scr else 1920
        self._set_compact(self._level_for(min(e.size().width(), sw)))
        sh = scr.availableGeometry().height() if scr else 1040
        self._set_vcompact(min(e.size().height(), sh) < 860)
        self.top_wrap.setFixedHeight(self.top_wrap.widget().sizeHint().height()
                                     + (6 if self.top_wrap.widget().minimumSizeHint().width() > self.top_wrap.width() else 0))

    def closeEvent(self, e):
        Job.closing = True
        super().closeEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                paths += list_dir(p)
            else:
                paths.append(p)
        self.add_paths(paths, empty_msg=True)

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục ảnh'))
        if d:
            self.add_paths(list_dir(d), replace=True, empty_msg=True)

    def open_files(self):
        exts = ' '.join('*' + e for e in sorted(imageio.IMG_EXT))
        fs, _ = QFileDialog.getOpenFileNames(self, tr('Chọn ảnh'), '', tr(f'Ảnh ({exts} {exts.upper()})'))
        if fs:
            self.add_paths(fs, empty_msg=True)

    def add_paths(self, paths, replace=False, empty_msg=False):
        paths = [p for p in paths if os.path.isfile(p) and imageio.is_image(p)]
        if not replace:                                 # không thêm trùng ảnh đã có trong danh sách
            have = {os.path.normcase(os.path.abspath(ph.path)) for ph in self.photos}
            paths = [p for p in paths if os.path.normcase(os.path.abspath(p)) not in have]
        paths = list(dict.fromkeys(paths))
        if not paths:
            if empty_msg:
                self.status.setText('Không có ảnh nào BeSe đọc được ở đây (JPG, PNG, TIFF, WebP, HEIC hoặc RAW máy ảnh).')
            return
        if replace:
            self.photos.clear()
            self.list.clear()
            self.cull_filter.setCurrentIndex(0)          # thư mục mới: bỏ kết quả lọc cũ
            for c, t in zip(self.cull_chips, ('Tất cả', 'Đạt', 'Cân nhắc', 'Loại')):
                c.setText(tr(t))
                c.setEnabled(False)
            self.b_cull_copy.setEnabled(False)
        saved = self._load_saved(paths)
        for p in paths:
            ph = Photo(p)
            ph.params = clean_params(saved.get(os.path.basename(p))) if os.path.basename(p) in saved else None
            self.photos.append(ph)
            it = QListWidgetItem(os.path.basename(p))
            it.setToolTip(p)
            self.list.addItem(it)
        self.status.setText(f'{len(self.photos)} ảnh')
        if self.cur is None or replace:
            self.list.setCurrentRow(0)
        self._load_thumbs()

    def _load_saved(self, paths):
        out = {}
        for d in {os.path.dirname(p) for p in paths}:
            olds = [os.path.join(d, sub, SETTINGS_FILE) for sub in ('AI_Retouch', imageio.OUT_DIR)]   # bản trước
            for f in olds + [memo_file(d)]:
                if os.path.exists(f):
                    try:
                        out.update(json.load(open(f, encoding='utf-8')))
                    except Exception:
                        pass
        return out

    def _load_thumbs(self):
        todo = [ph for ph in self.photos if ph.thumb is None]

        def work(sig, items):
            def one(ph):
                try:
                    a = imageio.load_thumb(ph.path, 300)
                except Exception:
                    a = None
                self._thumb_q.append((ph, a))
                sig.progress.emit(0, '')
            # đọc nhiều ảnh nhỏ cùng lúc (giải nén JPEG/RAW chạy song song trên nhiều nhân)
            with ThreadPoolExecutor(min(8, max(2, (os.cpu_count() or 4) // 2))) as ex:
                list(ex.map(one, items))
            # RAW của máy ảnh quá mới: chuyển sẵn sang DNG ở chế độ nền để lúc bấm vào ảnh mở ngay
            for ph in items:
                try:
                    imageio.prepare_raw(ph.path)
                except Exception:
                    pass
            return None

        self._tn = (getattr(self, '_tn', (0, 0))[0], getattr(self, '_tn', (0, 0))[1] + len(todo))
        if todo:
            self.busy.start('thumb', 'Đang nạp ảnh', self._tn[1])
            self.busy.step('thumb', self._tn[0])
        j = Job(work, todo)
        j.sig.progress.connect(self._set_thumb)
        self.pool.start(j)

    def _set_thumb(self, *_):
        # gắn ảnh nhỏ theo đúng ảnh (kể cả khi đã mở thư mục khác giữa chừng)
        while self._thumb_q:
            ph, a = self._thumb_q.pop(0)
            self._tn = (self._tn[0] + 1, self._tn[1])
            self.busy.step('thumb', self._tn[0])
            if self._tn[0] >= self._tn[1]:
                self._tn = (0, 0)
                self.busy.stop('thumb')
            if ph not in self.photos:
                continue
            it = self.list.item(self.photos.index(ph))
            if a is None:
                ph.thumb = False
                ph.bad = True
                it.setText('⚠ ' + os.path.basename(ph.path))
                it.setIcon(QIcon(bad_thumb()))
                it.setToolTip(tr('Không đọc được file này (hỏng hoặc không phải ảnh)') + '\n' + ph.path)
            else:
                ph.pix = QPixmap.fromImage(to_qimage(a))
                it.setIcon(QIcon(ph.pix))
                ph.thumb = True
                if getattr(ph, 'cull', None):
                    self._mark_item(self.photos.index(ph), ph)

    # ----- lọc ảnh AI -----
    CULL_MARK = {cull.PASS: '✓ ', cull.MAYBE: '? ', cull.REJECT: '✗ '}
    CULL_COLOR = {cull.PASS: '#5fd38d', cull.MAYBE: '#f0c05a', cull.REJECT: '#ff6b6b'}

    def _cull_bar(self):
        bar = QWidget()
        bar.setObjectName('cullbar')
        h = QHBoxLayout(bar)
        h.setContentsMargins(10, 4, 10, 2)
        h.setSpacing(8)
        self.b_cull = QPushButton('Lọc ảnh AI')
        self.b_cull.setIcon(icons.icon('wand'))
        self.b_cull.setToolTip('Chấm từng ảnh: nét / mờ, nhắm mắt, quá tối, cháy sáng; gom ảnh chụp liên tiếp và chọn tấm tốt nhất.\n'
                               'Chỉ đánh dấu, không xoá hay di chuyển ảnh nào.')
        self.b_cull.clicked.connect(self.run_cull)
        self.cull_filter = QComboBox()
        for t in ('Xem tất cả', 'Chỉ ảnh đạt', 'Chỉ ảnh cân nhắc', 'Chỉ ảnh loại'):
            self.cull_filter.addItem(t)
        self.cull_filter.setEnabled(False)
        self.cull_filter.currentIndexChanged.connect(self._apply_cull_filter)
        self.cull_info = TLabel('')
        # nút nhóm: bấm Đạt / Cân nhắc / Loại thì dải ảnh chỉ hiện nhóm đó
        self.cull_chips = []
        for i, (t, col) in enumerate((('Tất cả', '#cfcfcf'), ('Đạt', self.CULL_COLOR[cull.PASS]),
                                       ('Cân nhắc', self.CULL_COLOR[cull.MAYBE]), ('Loại', self.CULL_COLOR[cull.REJECT]))):
            c = QPushButton(t)
            c.setCheckable(True)
            c.setObjectName('cullchip')
            c.setStyleSheet(f'QPushButton#cullchip {{ color: {col}; padding: 4px 12px; border-radius: 12px; }}'
                            f'QPushButton#cullchip:checked {{ background: {col}; color: #151515; font-weight: 600; }}')
            c.setEnabled(False)
            c.clicked.connect(lambda _=False, k=i: self.cull_filter.setCurrentIndex(k))
            self.cull_chips.append(c)
        self.cull_filter.currentIndexChanged.connect(
            lambda k: [c.setChecked(j == k) for j, c in enumerate(self.cull_chips)])
        self.cull_chips[0].setChecked(True)
        self.cull_filter.hide()                 # thay bằng các nút nhóm, giữ lại cho phần còn lại của code
        self.b_cull_copy = QPushButton('Chép ảnh đạt ra thư mục…')
        self.b_cull_copy.setToolTip('Sao chép (không di chuyển) các ảnh đạt sang thư mục anh chọn')
        self.b_cull_copy.setEnabled(False)
        self.b_cull_copy.clicked.connect(self.copy_passed)
        h.addWidget(self.b_cull)
        h.addWidget(self.cull_filter)
        for c in self.cull_chips:
            h.addWidget(c)
        h.addWidget(self.cull_info)
        self.shot_lab = QLabel('')                  # thông số chụp của ảnh đang xem
        self.shot_lab.setObjectName('hint')
        self.shot_lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.shot_lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.shot_lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.shot_lab.setMinimumWidth(0)
        h.addWidget(self.shot_lab, 1)
        h.addWidget(self.b_cull_copy)
        return bar

    def run_cull(self):
        todo = [ph for ph in self.photos if not getattr(ph, 'bad', False)]
        if not todo:
            self.status.setText('Chưa có ảnh để lọc.')
            return
        dlg = QProgressDialog(tr('Đang lọc ảnh…'), tr('Dừng'), 0, len(todo), self)
        dlg.setWindowTitle(tr('Lọc ảnh AI'))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        self._cancel_cull = False
        dlg.canceled.connect(lambda: setattr(self, '_cancel_cull', True))
        self.b_cull.setEnabled(False)

        def work(sig, todo):
            lock = threading.Lock()
            count = [0]

            def one(ph):
                if self._cancel_cull:
                    return None
                try:
                    r = (ph, cull.features(ph.path))
                except Exception:
                    r = (ph, None)
                with lock:
                    count[0] += 1
                    sig.progress.emit(count[0], os.path.basename(ph.path))
                return r
            # đọc + đo ảnh song song; phần AI (dò mặt, tách mắt) vẫn lần lượt trên GPU nhờ khóa trong engine
            with ThreadPoolExecutor(4 if not perf.LOW else 2) as ex:
                feats = [r for r in ex.map(one, todo) if r is not None]
            return feats

        def done(feats):
            dlg.setValue(len(todo))
            dlg.close()
            self.b_cull.setEnabled(True)
            self._cull_done(feats)

        def fail(msg):
            dlg.close()
            self.b_cull.setEnabled(True)
            self.status.setText(tr('Lọc ảnh lỗi: ') + msg.strip().splitlines()[-1])

        j = Job(work, todo)
        j.sig.progress.connect(lambda i, name: (dlg.setValue(i), dlg.setLabelText(tr('Đang lọc ảnh…') + f'\n{name}')))
        j.sig.done.connect(done)
        j.sig.fail.connect(fail)
        self.pool.start(j)

    def _cull_done(self, feats):
        items = []
        for ph in self.photos:
            if getattr(ph, 'bad', False):
                ph.cull = (cull.REJECT, 0.0, ['không đọc được'])
        for ph, f in feats:
            if f is None:
                ph.cull = (cull.REJECT, 0.0, ['không đọc được'])
                continue
            v, sc, why = cull.judge(f)
            ph.cull = (v, sc, why)
            items.append((ph, f, sc))
        # ảnh chụp liên tiếp gần giống nhau: giữ tấm điểm cao nhất, các tấm còn lại chuyển sang "cân nhắc"
        idx = {id(ph): (ph, f, sc) for ph, f, sc in items}
        for g in cull.group_duplicates([(id(ph), f, sc) for ph, f, sc in items]):
            if len(g) < 2:
                continue
            ranked = sorted(g, key=lambda k: -idx[k][2])
            best = idx[ranked[0]][0]
            for k in ranked[1:]:
                ph = idx[k][0]
                v, sc, why = ph.cull
                if v == cull.PASS:
                    ph.cull = (cull.MAYBE, sc, why + [f'trùng loạt chụp, tấm tốt hơn: {os.path.basename(best.path)}'])
        for i, ph in enumerate(self.photos):
            self._mark_item(i, ph)
        self._update_cull_info()
        self.cull_filter.setEnabled(True)
        self.b_cull_copy.setEnabled(True)
        self._apply_cull_filter()

    def _mark_item(self, i, ph):
        it = self.list.item(i)
        if it is None or ph.cull is None:
            return
        v, sc, why = ph.cull
        name = os.path.basename(ph.path)
        it.setText(self.CULL_MARK[v] + name)
        pix = getattr(ph, 'pix', None)
        if pix is not None and not pix.isNull():
            # huy hiệu màu ở góc ảnh nhỏ: xanh đạt, vàng cân nhắc, đỏ loại
            pm = QPixmap(pix)
            pt = QPainter(pm)
            pt.setRenderHint(QPainter.Antialiasing)
            r = max(9, pm.height() // 7)
            pt.setPen(QPen(QColor(20, 20, 20), 2))
            pt.setBrush(QColor(self.CULL_COLOR[v]))
            pt.drawEllipse(QRectF(pm.width() - 2 * r - 4, 4, 2 * r, 2 * r))
            pt.setPen(QPen(QColor(20, 20, 20), max(2, r // 4)))
            f = pt.font()
            f.setBold(True)
            f.setPixelSize(int(r * 1.4))
            pt.setFont(f)
            pt.drawText(QRectF(pm.width() - 2 * r - 4, 4, 2 * r, 2 * r), Qt.AlignCenter, self.CULL_MARK[v].strip())
            pt.end()
            it.setIcon(QIcon(pm))
        head = {cull.PASS: tr('Đạt'), cull.MAYBE: tr('Cân nhắc'), cull.REJECT: tr('Loại')}[v]
        it.setToolTip(f'{head} · {round(sc)}/100' + ('\n' + '\n'.join(tr(w) for w in why) if why else '') + '\n' + ph.path)

    def _update_cull_info(self):
        n = {cull.PASS: 0, cull.MAYBE: 0, cull.REJECT: 0}
        for ph in self.photos:
            if ph.cull:
                n[ph.cull[0]] += 1
        tot = len(self.photos)
        for c, (t, k) in zip(self.cull_chips, (('Tất cả', tot), ('Đạt', n[cull.PASS]), ('Cân nhắc', n[cull.MAYBE]),
                                                ('Loại', n[cull.REJECT]))):
            c.setText(f'{tr(t)} {k}')
            c.setEnabled(True)
        self.cull_info.setText('')

    def _apply_cull_filter(self, *_):
        want = {0: None, 1: cull.PASS, 2: cull.MAYBE, 3: cull.REJECT}[self.cull_filter.currentIndex()]
        first = None
        for i, ph in enumerate(self.photos):
            show = want is None or (ph.cull is not None and ph.cull[0] == want)
            self.list.setRowHidden(i, not show)
            if show and first is None:
                first = i
        cur = self.list.currentRow()
        if first is not None and (cur < 0 or self.list.isRowHidden(cur)):
            self.list.setCurrentRow(first)

    def visible_photos(self):
        return [ph for i, ph in enumerate(self.photos) if not self.list.isRowHidden(i)]

    def copy_passed(self):
        good = [ph for ph in self.photos if ph.cull and ph.cull[0] == cull.PASS]
        if not good:
            self.status.setText('Chưa có ảnh đạt để chép.')
            return
        d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục để chép ảnh đạt'))
        if not d:
            return
        import shutil
        n, errs = 0, 0
        for ph in good:
            dst = os.path.join(d, os.path.basename(ph.path))
            try:
                if os.path.exists(dst) and os.path.samefile(dst, ph.path):
                    continue
                if os.path.exists(dst):                       # không ghi đè file đã có
                    b, e = os.path.splitext(dst)
                    k = 2
                    while os.path.exists(f'{b}_{k}{e}'):
                        k += 1
                    dst = f'{b}_{k}{e}'
                shutil.copy2(ph.path, dst)
                n += 1
            except OSError:
                errs += 1
        self.status.setText(f'Đã chép {n} ảnh đạt' + (f' ({errs} ảnh lỗi)' if errs else '') + f' vào {d}')
        _open_path(d)

    # ----- chọn ảnh -----
    def toggle_welcome(self):
        """Nút ⌂: mở trang chào; bấm lần nữa (khi đã có ảnh) quay lại ảnh đang sửa."""
        if self.center.currentWidget() is self.welcome and self.photos:
            self.center.setCurrentWidget(self.viewer)
        else:
            self.center.setCurrentWidget(self.welcome)

    def select(self, row):
        if row < 0 or row >= len(self.photos):
            return
        self.center.setCurrentWidget(self.viewer)
        self.cur = self.photos[row]
        if self.cur.params is None:
            self.cur.params = inherit(self.base_params)
            self._reset_rect(self.cur.params)
        self._sync_sliders()
        self._show_shot_info()
        self.viewer.set_images(None, None, keep_view=False)
        self.status.setText(f'Đang phân tích {os.path.basename(self.cur.path)}…')
        self.request(immediate=True)

    def _show_shot_info(self):
        ph = self.cur
        if ph is None:
            self.shot_lab.setText('')
            return
        if not hasattr(ph, 'shot'):
            ph.shot = imageio.shot_info(ph.path)
        txt, d = ph.shot
        self.shot_lab.setText(('📷 ' + txt) if txt else '')
        iso = d.get('iso')
        try:
            high = iso is not None and int(iso) >= 3200
        except (TypeError, ValueError):
            high = False
        self.shot_lab.setToolTip(os.path.basename(ph.path) + '\n' + txt + ('\n' + tr('ISO cao: nên tăng Khử nhiễu (mục Chi tiết).') if high else ''))
        self.shot_lab.setStyleSheet('color: #f0a050;' if high else '')

    def _sync_sliders(self):
        for k, w in self.sliders.items():
            w.set(self.cur.params[k])
        f = self.cur.params.get('bg_file') or ''
        self.bg_lab.setText(os.path.basename(f) if f else 'chưa chọn ảnh nền')
        self._show_lut()
        self._show_donor()
        self.wm_edit.setText(self.cur.params.get('wm_text') or '')
        lg = self.cur.params.get('wm_logo') or ''
        self.logo_lab.setText(('Logo: ' + os.path.basename(lg)) if lg else 'chưa chọn logo (đang dùng chữ)')
        self._sync_crop()

    # ----- cắt ảnh / watermark -----
    def _reset_rect(self, p):
        for k in geometry.CROP_KEYS:
            p[k] = SPECS[k][2]

    def _sync_crop(self):
        if self.cur is None:
            return
        p = self.cur.params
        rv = geometry.ratio_value(p)
        self.viewer.ratio = rv
        if self.cur.preview is not None:
            H, W = self.cur.preview.shape[:2]
            self.viewer.crop = geometry.rect_of(p, W, H)
        else:
            self.viewer.crop = tuple(p[k] / 1000 for k in geometry.CROP_KEYS)
        self.viewer.update()

    def _crop_on(self):
        i = self.tabs.currentIndex()
        return 0 <= i < len(self.tab_names) and self.tab_names[i] == 'Cắt'

    def on_tab(self, i):
        self.viewer.crop_mode = self._crop_on()
        self.viewer.grid = self.grid_box.currentIndex() if self.viewer.crop_mode else 0
        if self.viewer.crop_mode:
            self.viewer.zoom = None
        self._sync_crop()
        self.request(immediate=True)

    def set_grid(self, i):
        self.viewer.grid = i if self.viewer.crop_mode else 0
        self.viewer.update()

    def on_crop(self, x, y, w, h):
        if self.cur is None:
            return
        self._snapshot()
        for k, v in zip(geometry.CROP_KEYS, (x, y, w, h)):
            self.cur.params[k] = int(round(max(0.0, min(1.0, v)) * 1000))
        self.cur.params['crop_w'] = max(1, self.cur.params['crop_w'])
        self.cur.params['crop_h'] = max(1, self.cur.params['crop_h'])

    def crop_full(self):
        if self.cur is None:
            return
        self._snapshot()
        self._fit_ratio()
        self.request(immediate=True)

    def _fit_ratio(self):
        p = self.cur.params
        rv = geometry.ratio_value(p)
        if self.cur.preview is not None:
            H, W = self.cur.preview.shape[:2]
            r = geometry.fit_rect((0, 0, 1, 1), rv, W, H)
        else:
            r = (0, 0, 1, 1)
        for k, v in zip(geometry.CROP_KEYS, r):
            p[k] = int(round(v * 1000))
        p['crop_w'], p['crop_h'] = max(1, p['crop_w']), max(1, p['crop_h'])
        self._sync_crop()

    def on_wm_text(self, t):
        if self.cur is None:
            return
        self.cur.params['wm_text'] = t
        if t.strip() and not self.cur.params.get('wm_on'):
            self.cur.params['wm_on'] = 1
            self.sliders['wm_on'].set(1)
        self.base_params = dict(self.cur.params)
        self.request()

    def pick_logo(self):
        if self.cur is None:
            return
        f, _ = QFileDialog.getOpenFileName(self, tr('Chọn logo'), '', tr('Ảnh (*.png *.PNG *.jpg *.jpeg *.webp *.tif *.tiff)'))
        if not f:
            return
        self._snapshot()
        self.cur.params['wm_logo'] = f
        self.cur.params['wm_on'] = 1
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)

    def clear_logo(self):
        if self.cur is None:
            return
        self._snapshot()
        self.cur.params['wm_logo'] = ''
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)

    # ----- mở mắt -----
    def _show_donor(self):
        if self.cur is None or not hasattr(self, 'oe_lab'):
            return
        f = self.cur.params.get('eye_donor') or ''
        self.oe_lab.setText((tr('Lấy mắt từ: ') + os.path.basename(f)) if f and self.cur.params.get('open_eyes') else '')

    def auto_open_eyes(self):
        ph = self.cur
        if ph is None or ph.preview is None:
            return
        others = [x for x in self.photos if x is not ph and not getattr(x, 'bad', False)]
        if not others:
            self._oe_reset()
            self.status.setText('Cần thêm ảnh cùng loạt chụp (mắt mở) trong danh sách, hoặc bấm "Chọn ảnh lấy mắt…".')
            return
        self._find_donor(ph, None)

    def _oe_reset(self):
        """Tự tìm (do kéo thanh) không thành: trả thanh Mở mắt về 0 cho khỏi lửng."""
        if getattr(self, '_oe_slider', False) and self.cur is not None and not self.cur.params.get('eye_donor'):
            self.cur.params['open_eyes'] = 0
            self.sliders['open_eyes'].set(0)
            self.base_params = dict(self.cur.params)
        self._oe_slider = False

    def pick_eye_donor(self):
        ph = self.cur
        if ph is None or ph.preview is None:
            return
        exts = ' '.join('*' + e for e in sorted(imageio.IMG_EXT))
        f, _ = QFileDialog.getOpenFileName(self, tr('Chọn ảnh có mắt mở của cùng người'), os.path.dirname(ph.path),
                                           tr(f'Ảnh ({exts} {exts.upper()})'))
        if f:
            self._find_donor(ph, [f])

    def _find_donor(self, ph, files):
        self.oe_btn.setEnabled(False)
        self.oe_pick.setEnabled(False)
        self.status.setText('Đang tìm ảnh có mắt mở trong cùng loạt chụp…')
        others = [x.path for x in self.photos if x is not ph and not getattr(x, 'bad', False)]

        manual = files is not None

        def work(sig, ph, files):
            if ph.analysis is None:
                ph.analysis = Analysis(ph.preview)
            if files is None:
                t0 = cull._time(ph.path)
                idx = {p: i for i, p in enumerate(x.path for x in self.photos)}
                me = idx.get(ph.path, 0)
                # gần nhất theo giờ chụp, rồi theo thứ tự trong danh sách; xét tối đa 12 ảnh
                files = sorted(others, key=lambda p: (abs(cull._time(p) - t0), abs(idx.get(p, 0) - me)))[:12]
            cache = {}

            def load_small(path):
                if path not in cache:
                    a, _ = imageio.load(path, PREVIEW)
                    cache[path] = Analysis(a)
                return cache[path]
            return ph, openeyes.find_donor(ph.path, ph.analysis, files, load_small), manual

        def fail(m):
            self.oe_btn.setEnabled(True)
            self.oe_pick.setEnabled(True)
            self._oe_reset()
            self.status.setText('Không mở mắt được cho ảnh này.')
        j = Job(work, ph, files)
        j.sig.done.connect(self._donor_done)
        j.sig.fail.connect(fail)
        self.pool.start(j)

    def _donor_done(self, res):
        self.oe_btn.setEnabled(True)
        self.oe_pick.setEnabled(True)
        ph, (path, n), manual = res
        from_slider = getattr(self, '_oe_slider', False)
        if ph is not self.cur:
            self._oe_slider = False
            return
        if not ph.analysis.faces or not path:
            self._oe_reset()
            if not ph.analysis.faces:
                self.status.setText('Ảnh này không có khuôn mặt để mở mắt.')
            elif manual:
                self.status.setText('Ảnh vừa chọn không dùng được: khác người, tư thế đầu khác nhiều, hoặc mắt chưa mở rõ. '
                                    'Hãy chọn tấm chụp liền trước / liền sau.')
            else:
                self.status.setText('Không tìm thấy ảnh có mắt mở của người này với tư thế đầu gần giống. '
                                    'Bấm "Chọn ảnh lấy mắt…" để tự chọn ảnh khác.')
            return
        self._oe_slider = False
        if not from_slider:                  # kéo thanh thì đã lưu bước hoàn tác lúc kéo
            self._snapshot()
        p = ph.params
        p['eye_donor'] = path
        if not p.get('open_eyes'):
            p['open_eyes'] = 100
        self.base_params = dict(p)
        self._sync_sliders()
        self._note = tr(f'Đã mở mắt bằng đôi mắt từ ảnh {os.path.basename(path)}. Ctrl+Z để hoàn tác.')
        self.status.setText(self._note)
        self.request(immediate=True)

    def auto_even(self):
        ph = self.cur
        if ph is None or ph.preview is None:
            return
        self.even_btn.setEnabled(False)
        self.status.setText('Đang dò phông nền…')

        def work(sig, ph):
            if ph.analysis is None:
                ph.analysis = Analysis(ph.preview)
            return ph, background.studio_score(ph.analysis)
        j = Job(work, ph)
        j.sig.done.connect(self._even_done)
        j.sig.fail.connect(lambda m: (self.even_btn.setEnabled(True),
                                      self.status.setText('Không dò được phông của ảnh này.')))
        self.pool.start(j)

    def _even_done(self, res):
        self.even_btn.setEnabled(True)
        ph, sc = res
        if ph is not self.cur:
            return
        if sc < 0.35:
            self.status.setText('Nền ảnh này không phải phông studio trơn (cảnh ngoài trời, phòng có đồ đạc) nên BeSe không tự '
                                'cân. Nếu vẫn muốn, kéo thanh "Cân phông" bằng tay.')
            return
        self._snapshot()
        p = ph.params
        p['bg_even'] = int(round(50 + 30 * sc))
        if p.get('bg_mode'):
            p['bg_mode'] = 0                      # cân phông dùng cho nền gốc
        self.base_params = dict(p)
        self._sync_sliders()
        self.request(immediate=True)
        self._note = tr(f'Đã cân phông (mức {p["bg_even"]}): phông đều sáng, đều màu, sạch nếp và vết bẩn. '
                        'Kéo thanh "Cân phông" để chỉnh thêm, Ctrl+Z để hoàn tác.')
        self.status.setText(f'Đã cân phông (mức {p["bg_even"]}): phông đều sáng, đều màu, sạch nếp và vết bẩn. '
                            'Kéo thanh "Cân phông" để chỉnh thêm, Ctrl+Z để hoàn tác.')

    def pick_bg(self):
        if self.cur is None:
            return
        exts = ' '.join('*' + e for e in sorted(imageio.IMG_EXT))
        f, _ = QFileDialog.getOpenFileName(self, tr('Chọn ảnh nền'), '', tr(f'Ảnh ({exts} {exts.upper()})'))
        if not f:
            return
        self._snapshot()
        self.cur.params['bg_file'] = f
        self.cur.params['bg_mode'] = len(CHOICES['bg_mode']) - 1
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)

    def pick_lut(self):
        if self.cur is None:
            return
        f, _ = QFileDialog.getOpenFileName(self, tr('Chọn file LUT'), '', tr('LUT 3D (*.cube *.CUBE)'))
        if not f:
            if self.cur.params.get('look') == looks.LUT_INDEX and not self.cur.params.get('lut_file'):
                self.cur.params['look'] = 0
                self._sync_sliders()
            return
        try:
            looks.load_cube(f)
        except Exception:
            QMessageBox.warning(self, tr('Nạp LUT'), tr('File LUT này không đọc được (cần file .cube dạng 3D).'))
            return
        self._snapshot()
        self.cur.params['lut_file'] = f
        self.cur.params['look'] = looks.LUT_INDEX
        if not self.cur.params.get('look_amt'):
            self.cur.params['look_amt'] = 100
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)

    def _show_lut(self):
        if self.cur is None or not hasattr(self, 'lut_lab'):
            return
        f = self.cur.params.get('lut_file') or ''
        self.lut_lab.setText(os.path.basename(f) if f and self.cur.params.get('look') == looks.LUT_INDEX else '')

    # ----- thay đổi tham số -----
    # ----- hoàn tác -----
    def _snapshot(self):
        if self.cur is not None:
            self._undo.append((self.cur, dict(self.cur.params)))
            del self._undo[:-100]
            self._redo.clear()

    def _restore(self, src, dst):
        if not src:
            return
        ph, params = src.pop()
        dst.append((ph, dict(ph.params)))
        ph.params = params
        if ph is not self.cur:
            self.list.setCurrentRow(self.photos.index(ph))
        self.base_params = dict(params)
        self._sync_sliders()
        self.request(immediate=True)

    def undo(self):
        self._restore(self._undo, self._redo)

    def redo(self):
        self._restore(self._redo, self._undo)

    # ----- sáng / màu -----
    def _apply_params(self, upd, msg):
        if self.cur is None or self.cur.preview is None:
            return
        self._snapshot()
        self.cur.params.update(upd)
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)
        self.status.setText(msg)

    def toggle_pick(self, on):
        self.viewer.pick_mode = on
        self.viewer.setCursor(Qt.CrossCursor if on else Qt.ArrowCursor)
        if on:
            self.status.setText('Chấm vào chỗ lẽ ra màu trắng hoặc xám (áo trắng, tường, phông xám) để cân trắng. '
                                'Chấm được nhiều lần; Esc để thôi.')

    def on_pick(self, u, v):
        img = self.viewer.before
        if img is None:
            return
        x, y = int(u * (img.width() - 1)), int(v * (img.height() - 1))
        r = max(3, min(img.width(), img.height()) // 250)          # vùng mẫu ~ 0,8% cạnh ảnh
        cols = []
        for dy in range(-r, r + 1, max(1, r // 4)):
            for dx in range(-r, r + 1, max(1, r // 4)):
                xx, yy = min(max(x + dx, 0), img.width() - 1), min(max(y + dy, 0), img.height() - 1)
                c = img.pixelColor(xx, yy)
                cols.append((c.redF(), c.greenF(), c.blueF()))
        c = np.median(np.array(cols), 0)                           # trung vị: không bị vân vải / nhiễu kéo lệch
        mx, mn = float(c.max()), float(c.min())
        if mx > 0.97:
            self.status.setText('Chỗ này cháy trắng, không còn màu để cân. Chấm vào chỗ trắng / xám còn chi tiết (hơi tối hơn).')
            return
        if mx < 0.06:
            self.status.setText('Chỗ này quá tối. Chấm vào chỗ trắng hoặc xám sáng hơn.')
            return
        ph = self.cur
        an = ph.analysis if ph is not None else None
        if an is not None and an.faces and ph.preview is not None:
            sc = ph.preview.shape[1] / an.size[1]
            px, py = u * ph.preview.shape[1], v * ph.preview.shape[0]
            for f in an.faces:
                fx, fy, fw, fh = [z * sc for z in f['box']]
                if fx <= px <= fx + fw and fy <= py <= fy + fh:
                    self.status.setText('Chỗ này là da mặt, không dùng làm điểm trắng được. Chấm vào áo trắng, tường, phông xám.')
                    return
        if (mx - mn) / mx > 0.4:
            self.status.setText('Chỗ này có màu đậm (da, áo màu…), không phải trắng / xám. Chấm vào tường, áo trắng, phông xám.')
            return
        t, ti = develop.wb_from_color(c)
        msg = tr(f'Đã cân trắng theo điểm chấm: nhiệt độ {t}, sắc {ti}. '
                 'Chấm chỗ khác để thử lại; bấm lại nút hoặc Esc để thôi chấm. Ctrl+Z để hoàn tác.')
        self._apply_params({'temp': t, 'tint': ti}, msg)
        self._note = msg                                   # giữ câu báo sau khi vẽ xong

    def auto_wb(self):
        self.auto_group('Cân bằng trắng')

    def auto_light(self):
        self.auto_group('Ánh sáng')

    # ----- nút ✦ tự động trên từng mục, nút ⇉ đồng bộ -----
    def _card_tools(self, box, title):
        if title in autoedit.AUTO_GROUPS:
            b = QToolButton()
            b.setText('✦ ' + tr('Tự động'))
            b.setObjectName('cardbtn')
            b.setToolTip(tr('Tự động chỉnh riêng mục này cho ảnh đang xem') + f' ({tr(title)})')
            b.clicked.connect(lambda _=False, t=title: self.auto_group(t))
            box.head.addWidget(b)
        if title in SYNC_KEYS:
            b = QToolButton()
            b.setText('⇉')
            b.setObjectName('cardbtn')
            b.setToolTip(tr('Đồng bộ mục này sang ảnh khác') + f' ({tr(title)})')
            b.clicked.connect(lambda _=False, t=title: self.sync_dialog([t]))
            box.head.addWidget(b)

    def auto_group(self, title):
        ph = self.cur
        if ph is None or ph.preview is None:
            self.status.setText('Mở một ảnh trước rồi bấm tự động.')
            return
        if title == 'Nền':
            self.auto_even()
            return
        if self._auto_busy:
            return
        self._auto_busy = True
        self.status.setText(f'Đang tự chỉnh mục {tr(title)}…')

        def work(sig, ph, title):
            if ph.analysis is None:
                ph.analysis = Analysis(ph.preview)
            q = dict(ph.params)
            q['_raw'] = os.path.splitext(ph.path)[1].lower() in imageio.RAW_EXT
            if not hasattr(ph, 'shot'):
                ph.shot = imageio.shot_info(ph.path)
            q['_iso'] = ph.shot[1].get('iso')
            return (ph, title) + tuple(autoedit.group_auto(title, ph.preview, q, ph.analysis))

        def done(res):
            self._auto_busy = False
            ph, title, upd, msg = res
            if ph is not self.cur:
                return
            if not upd:
                self.status.setText(tr(msg))
                return
            txt = tr(msg) + ' ' + tr('Ctrl+Z để hoàn tác.')
            self._apply_params(upd, txt)
            self._note = txt                                     # giữ câu báo sau khi vẽ xong
            if title == 'Cắt ảnh':
                self._sync_crop()

        def fail(m):
            self._auto_busy = False
            self._failed(m)
        j = Job(work, ph, title)
        j.sig.done.connect(done)
        j.sig.fail.connect(fail)
        self.pool.start(j)

    def sync_dialog(self, pre=None):
        if self.cur is None:
            return
        sel = [self.photos[self.list.row(it)] for it in self.list.selectedItems()]
        sel = [ph for ph in sel if ph is not self.cur and not getattr(ph, 'bad', False)]
        others = [ph for ph in self.photos if ph is not self.cur and not getattr(ph, 'bad', False)]
        if not others:
            self.status.setText('Chỉ có một ảnh, không có ảnh nào để đồng bộ.')
            return
        d = QDialog(self)
        d.setWindowTitle(tr('Đồng bộ thông số'))
        d.setMinimumWidth(560)
        v = QVBoxLayout(d)
        v.setContentsMargins(22, 18, 22, 14)
        h = QLabel(tr('Chép thông số của ảnh đang xem sang ảnh khác. Chọn các mục cần đồng bộ:'))
        h.setWordWrap(True)
        v.addWidget(h)
        g = QGridLayout()
        boxes = {}
        r = 0
        for tname, gnames in self.TABS:
            items = [t for t in gnames if t in SYNC_KEYS]
            if not items:
                continue
            lab = QLabel(tr(tname))
            lab.setObjectName('cardtitle')
            g.addWidget(lab, r, 0, 1, 3)
            r += 1
            for i, t in enumerate(items):
                cb = QCheckBox(tr(t))
                cb.setChecked(t in pre if pre else t not in ('Cắt ảnh', 'Watermark', 'Nắn mặt', 'Nắn dáng'))
                boxes[t] = cb
                g.addWidget(cb, r + i // 3, i % 3)
            r += (len(items) + 2) // 3
        sc = QScrollArea()
        inner = QWidget()
        inner.setLayout(g)
        sc.setWidget(inner)
        sc.setWidgetResizable(True)
        sc.setMinimumHeight(330)
        v.addWidget(sc, 1)
        rowb = QHBoxLayout()
        ball = QPushButton(tr('Chọn hết'))
        bnone = QPushButton(tr('Bỏ hết'))
        ball.clicked.connect(lambda: [c.setChecked(True) for c in boxes.values()])
        bnone.clicked.connect(lambda: [c.setChecked(False) for c in boxes.values()])
        rowb.addWidget(ball); rowb.addWidget(bnone); rowb.addStretch(1)
        v.addLayout(rowb)
        to_all = QRadioButton(tr('Sang tất cả ảnh') + f' ({len(others)})')
        to_sel = QRadioButton(tr('Sang các ảnh đang chọn ở dải dưới') + f' ({len(sel)})')
        to_sel.setEnabled(bool(sel))
        (to_sel if sel else to_all).setChecked(True)
        v.addWidget(to_all)
        v.addWidget(to_sel)
        hint = QLabel(tr('Mẹo: giữ Ctrl hoặc Shift rồi bấm ảnh ở dải dưới để chọn nhiều ảnh. Mở mắt và khung cắt riêng của từng ảnh không bị chép.'))
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        v.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr('Đồng bộ'))
        bb.button(QDialogButtonBox.Cancel).setText(tr('Hủy'))
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if d.exec() != QDialog.Accepted:
            return
        groups = [t for t, c in boxes.items() if c.isChecked()]
        targets = sel if to_sel.isChecked() else others
        n = self.sync_groups(groups, targets)
        if n:
            self.status.setText(f'Đã đồng bộ {len(groups)} mục sang {n} ảnh.')

    def sync_groups(self, groups, targets):
        keys = [k for t in groups for k in SYNC_KEYS.get(t, ())]
        if not keys or not targets:
            self.status.setText('Chưa chọn mục nào để đồng bộ.')
            return 0
        for ph in targets:
            if ph.params is None:
                ph.params = inherit(self.base_params)
                self._reset_rect(ph.params)
            for k in keys:
                ph.params[k] = self.cur.params[k]
        return len(targets)

    def reset_develop(self):
        d = default_params()
        self._apply_params({k: d[k] for k in develop.KEYS}, 'Đã đặt lại toàn bộ sáng và màu về 0.')

    def on_beme_level(self, i):
        cfg = load_config()
        cfg['beme_level'] = i
        save_config(cfg)
        ph = self.cur
        if ph is not None and getattr(ph, 'beme_keys', None):
            self.auto_tone()                         # tính lại theo mức mới (Ctrl+Z về mức cũ)
        else:
            self.status.setText(tr('Mức BeSe: ') + tr(self.beme_lv.currentText().split(': ')[-1]) + '.')

    def auto_tone(self):
        ph = self.cur
        if ph is None or ph.preview is None or self._auto_busy:
            return
        self._auto_busy = True
        self.status.setText('BeSe đang tự chỉnh…')

        lv = self.beme_lv.currentIndex()
        prev = set(getattr(ph, 'beme_keys', ()))

        def work(sig, ph):
            if ph.analysis is None:
                ph.analysis = Analysis(ph.preview)
            q0 = dict(ph.params)
            q = dict(q0)
            q['_raw'] = os.path.splitext(ph.path)[1].lower() in imageio.RAW_EXT
            if not hasattr(ph, 'shot'):
                ph.shot = imageio.shot_info(ph.path)
            q['_iso'] = ph.shot[1].get('iso')
            q = beme_auto(ph.preview, q, ph.analysis)
            f = BEME_LEVELS[lv]
            return ph, {k: int(round(v * f)) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
                        for k, v in q.items() if not k.startswith('_') and (q0.get(k) != v or k in prev)}

        def done(res):
            self._auto_busy = False
            ph, upd = res
            if ph is not self.cur:
                return
            self._snapshot()
            ph.params.update(upd)                    # chỉ đổi các thanh BeSe chỉnh, giữ thao tác anh vừa kéo trong lúc chờ
            ph.beme_keys = set(upd) | getattr(ph, 'beme_keys', set())
            self.base_params = dict(ph.params)
            self._sync_sliders()
            self.request(immediate=True)
            self._note = tr('BeSe đã tự chỉnh da, mắt và màu. Kéo thêm tùy ý, Ctrl+Z để hoàn tác.')
            self.status.setText(self._note)

        def fail(m):
            self._auto_busy = False
            self._failed(m)
        j = Job(work, ph)
        j.sig.done.connect(done)
        j.sig.fail.connect(fail)
        self.pool.start(j)

    def on_param(self, k, v):
        if self.cur is None:
            return
        now = time.time()
        if now - self._last_edit > 0.7:
            self._snapshot()
        self._last_edit = now
        self.cur.params[k] = v
        if k == 'crop_ratio':
            self._fit_ratio()
        if k == 'look':
            if v == looks.LUT_INDEX and not self.cur.params.get('lut_file'):
                self.base_params = dict(self.cur.params)
                QTimer.singleShot(0, self.pick_lut)
                return
            if v and not self.cur.params.get('look_amt'):        # chọn bộ màu mà độ đậm đang 0 thì đặt sẵn 80
                self.cur.params['look_amt'] = 80
                self.sliders['look_amt'].set(80)
        self._show_lut()
        self._show_donor()
        if k == 'open_eyes' and v and not self.cur.params.get('eye_donor'):
            self.base_params = dict(self.cur.params)
            self._oe_slider = True
            QTimer.singleShot(0, self.auto_open_eyes)            # kéo thanh mà chưa có ảnh lấy mắt: tự tìm
            return
        self.base_params = dict(self.cur.params)
        self.request(fast=True)

    def restore_original(self):
        """Nút "Khôi phục gốc" cạnh ✦ BeSe: bỏ mọi chỉnh sửa (sáng, màu, da, nắn, nền, cắt, logo) của ảnh đang xem."""
        if self.cur is None:
            return
        self.reset_params()
        msg = tr('Đã khôi phục ảnh gốc. Bấm Ctrl+Z nếu muốn lấy lại chỉnh sửa.')
        QTimer.singleShot(1500, lambda: self.status.setText(msg))   # sau khi vẽ lại xong

    def reset_params(self):
        if self.cur is None:
            return
        self._snapshot()
        self.cur.params = default_params()
        self.base_params = dict(self.cur.params)
        self._sync_sliders()
        self.request(immediate=True)

    def sync_all(self):            # áp toàn bộ (giữ cho tương thích; nút trên giao diện dùng sync_dialog)
        if self.cur is None:
            return
        for ph in self.photos:
            own = {k: ph.params[k] for k in geometry.CROP_KEYS + OWN_KEYS if k in ph.params} \
                if ph.params and ph is not self.cur else None
            ph.params = dict(self.cur.params) if ph is self.cur else inherit(self.cur.params)
            if ph is not self.cur:
                if own:
                    ph.params.update(own)
                else:
                    self._reset_rect(ph.params)
        self.status.setText(f'Đã áp cài đặt hiện tại cho {len(self.photos)} ảnh')

    def set_mode(self, i):
        self.viewer.mode = ['after', 'before', 'split'][i]
        self.viewer.setFocus()
        self.viewer.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Backslash and not e.isAutoRepeat():
            self.viewer.peek = True
            self.viewer.update()
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Backslash and not e.isAutoRepeat():
            self.viewer.peek = False
            self.viewer.update()
        else:
            super().keyReleaseEvent(e)

    # ----- dựng ảnh xem trước -----
    def request(self, immediate=False, fast=False):
        if fast and not self._crop_on():
            self._fast = True
            self.timer.start(0)
            self.settle.start(350)
            return
        self._fast = False
        self.timer.start(0 if immediate else 120)

    def render_now(self):
        if self.cur is None:
            return
        if self._busy:
            self._pending = True
            return
        self._busy = True
        self._gen += 1
        ph, params, gen = self.cur, dict(self.cur.params), self._gen
        crop_mode = self._crop_on()
        fast = self._fast and not crop_mode

        def work(sig, ph, params):
            t0 = time.time()

            def nr_prog(k, n):
                sig.progress.emit(k, tr('Đang khử nhiễu AI: ') + f'{k * 100 // n}%')
            if ph.preview is None:
                try:
                    ph.preview, m = imageio.load(ph.path, PREVIEW)
                except Exception:
                    raise UserError(f'Không mở được {os.path.basename(ph.path)}: file hỏng hoặc không phải ảnh.')
                ph.raw_note = m.get('raw_fallback', False)
                fw = imageio.full_size(ph.path)
                ph.native = (fw / max(ph.preview.shape[:2])) if fw else 1.0
            if ph.analysis is None:
                ph.analysis = Analysis(ph.preview)
            if needs_person(params) and ph.analysis._person is None:
                sig.progress.emit(0, 'Đang tách người khỏi nền (lần đầu mỗi ảnh, khoảng 6 giây)…')
                ph.analysis.person()
            if crop_mode:
                out = geometry.straighten(render(ph.preview, ph.analysis, params, geom=False), params)
                before = geometry.straighten(ph.preview, params)
            elif fast:
                if ph.small is None:
                    h, w = ph.preview.shape[:2]
                    f = FAST / max(h, w)
                    ph.small = cv2.resize(ph.preview, (max(8, round(w * f)), max(8, round(h * f))), interpolation=cv2.INTER_AREA)
                before = geometry.apply(ph.preview, params)
                out = render(ph.small, ph.analysis, params, cache=ph.cache_small, progress=nr_prog)
                out = cv2.resize(out, (before.shape[1], before.shape[0]), interpolation=cv2.INTER_LINEAR)
            else:
                out = render(ph.preview, ph.analysis, params, cache=ph.cache, progress=nr_prog)
                before = geometry.apply(ph.preview, params)
            return ph, gen, out, time.time() - t0, before, fast

        j = Job(work, ph, params)
        self.busy.start('render', 'Đang xử lý ảnh…' if ph.preview is not None else 'Đang đọc và phân tích ảnh…')
        j.sig.progress.connect(lambda i, m: (self.status.setText(m), self.busy.step('render', 0, m) if m else None))
        j.sig.done.connect(self._rendered)
        j.sig.fail.connect(self._failed)
        self.pool.start(j)

    def _rendered(self, res):
        ph, gen, out, dt, before, fast_res = res
        self._busy = False
        self.busy.stop('render')
        if ph is self.cur:
            self._sync_crop()
            before = to_qimage(before)
            self.viewer.set_images(before, to_qimage(out))
            self.viewer.native = getattr(ph, 'native', 1.0)
            if not fast_res:
                self.hi_timer.start(120)
                self._prefetch_full(ph)
            n = len(ph.analysis.faces)
            self.status.setText(f'{os.path.basename(ph.path)} · {n} khuôn mặt · {dt:.2f}s · {AI.get().device}'
                                + ('' if n else ' · không có mặt người: chỉ chỉnh màu')
                                + (' · RAW của máy ảnh quá mới, đang dùng ảnh JPEG nhúng trong file'
                                   if getattr(ph, 'raw_note', False) else ''))
            if getattr(self, '_note', None) and not fast_res:
                self.status.setText(self._note)          # thông báo của thao tác vừa bấm (vd. cân phông) hiện sau khi vẽ xong
                self._note = None
            if getattr(ph, 'raw_note', False) and not getattr(self, '_raw_warned', False):
                self._raw_warned = True
                self.raw_help()
        if self._pending:
            self._pending = False
            self.render_now()

    _full_lock = threading.Lock()

    def _ensure_full(self, ph):
        """Đọc ảnh gốc độ phân giải đầy đủ (RAW mất vài giây); chỉ giữ của ảnh đang xem cho đỡ tốn RAM."""
        with self._full_lock:
            for o in self.photos:
                if o is not ph and o.full is not None:
                    denoise_ai.forget(o.full)
                    o.full, o.cache_full = None, {}
            if ph.full is None:
                ph.full, _ = imageio.load(ph.path, perf.HIRES)

    def _prefetch_full(self, ph):
        """Đọc sẵn ảnh gốc ở nền ngay sau khi ảnh xem trước hiện ra, để phóng to là nét ngay."""
        if perf.LOW or ph.full is not None or getattr(ph, '_prefetching', False):
            return
        ph._prefetching = True

        def work(sig, ph):
            try:
                if ph is self.cur:
                    self._ensure_full(ph)
            finally:
                ph._prefetching = False
            return ph
        j = Job(work, ph)
        j.sig.done.connect(lambda ph: None)
        j.sig.fail.connect(lambda m: None)              # lỗi đọc sẽ được báo khi phóng to
        self.pool.start(j)

    def render_hi(self):
        """Đang phóng to hơn độ nét ảnh xem trước: dựng toàn ảnh ở độ phân giải gốc (chạy nền) rồi vẽ đè."""
        v, ph = self.viewer, self.cur
        if ph is None or v.after is None or v.hi is not None or self._crop_on() or self._fast:
            return
        if v._scale() <= 1.05 or getattr(ph, 'native', 1.0) <= 1.05:
            return
        if self._hi_busy:
            self.hi_timer.start(300)
            return
        self._hi_busy = True
        self._hi_gen += 1
        params, gen = dict(ph.params), self._hi_gen
        self.status.setText('Đang dựng ảnh nét để phóng to…')

        def work(sig, ph, params):
            t0 = time.time()
            self._ensure_full(ph)
            out = render(ph.full, ph.analysis, params, cache=ph.cache_full,
                         progress=lambda k, n: sig.progress.emit(k, tr('Khử nhiễu AI ảnh gốc để phóng to: ') + f'{k * 100 // n}%'))
            before = geometry.apply(ph.full, params)
            return ph, gen, params, to_qimage(before), to_qimage(out), time.time() - t0

        j = Job(work, ph, params)
        j.sig.progress.connect(lambda i, m: self.status.setText(m) if ph is self.cur else None)
        j.sig.done.connect(self._hi_done)
        j.sig.fail.connect(lambda m: (setattr(self, '_hi_busy', False), self._failed(m)))
        self.pool.start(j)

    def _hi_done(self, res):
        ph, gen, params, before, after, dt = res
        self._hi_busy = False
        if ph is self.cur and params == ph.params and self.viewer.after is not None:
            self.viewer.hi = (before, after)
            self.viewer.update()
            self.status.setText(f'Ảnh nét 100% · {before.width()}x{before.height()} · {dt:.1f}s')
        elif ph is self.cur:
            self.hi_timer.start(250)

    def _failed(self, msg):
        self._busy = False
        self.busy.stop('render')
        if 'UserError: ' in msg:                       # lỗi của file ảnh: báo gọn cho người dùng
            self.status.setText(msg.strip().splitlines()[-1].split('UserError: ', 1)[1])
            if self.cur is not None and self.cur.preview is None:
                self.viewer.set_images(None, None)
            return
        self.status.setText('Lỗi: ' + msg.strip().splitlines()[-1])
        print(msg, file=sys.stderr)

    # ----- preset -----
    def refresh_presets(self):
        self.preset.clear()
        self.preset.addItem(tr('— chọn —'))
        self.preset.addItem(tr('Mặc định'))
        names = set()
        for d in dict.fromkeys((PRESET_DIR, USER_PRESET_DIR)):
            if os.path.isdir(d):
                names |= {f for f in os.listdir(d) if f.endswith('.json')}
        for f in sorted(names):
            self.preset.addItem(tr(f[:-5]), f[:-5])             # tên hiển thị dịch, data giữ tên file

    def apply_preset(self, i):
        name = self.preset.itemData(i) or self.preset.itemText(i)
        if self.cur is None or i == 0:
            return
        if i == 1:
            p = default_params()
        else:
            try:
                up = os.path.join(USER_PRESET_DIR, name + '.json')
                with open(up if os.path.exists(up) else os.path.join(PRESET_DIR, name + '.json'), encoding='utf-8') as f:
                    data = json.load(f)
                if not isinstance(data, dict):
                    raise ValueError
                p = clean_params(data)
            except Exception:
                self.status.setText(f'Không đọc được preset "{name}" (file hỏng hoặc đã bị xóa).')
                self.preset.blockSignals(True)
                self.preset.setCurrentIndex(0)
                self.preset.blockSignals(False)
                return
        self._snapshot()
        for k in geometry.CROP_KEYS + OWN_KEYS:
            p[k] = self.cur.params.get(k, p[k])
        self.cur.params = p
        self.base_params = dict(p)
        self._sync_sliders()
        self.request(immediate=True)

    def save_preset(self):
        if self.cur is None:
            return
        name, ok = QInputDialog.getText(self, tr('Lưu preset'), tr('Tên preset:'))
        if ok and name.strip():
            safe = ''.join(c for c in name.strip() if c not in '\\/:*?"<>|' and ord(c) >= 32).strip(' .')
            if not safe or safe.split('.')[0].upper() in ('CON', 'PRN', 'AUX', 'NUL') or \
                    re.fullmatch(r'(COM|LPT)\d', safe.split('.')[0].upper()):
                QMessageBox.warning(self, tr('Lưu preset'), tr('Tên preset không hợp lệ, hãy đặt tên khác.'))
                return
            f = os.path.join(USER_PRESET_DIR, safe + '.json')
            if os.path.exists(f) and QMessageBox.question(
                    self, tr('Lưu preset'), tr(f'Preset "{safe}" đã có. Ghi đè?')) != QMessageBox.Yes:
                return
            data = {k: v for k, v in self.cur.params.items() if k not in geometry.CROP_KEYS and k not in OWN_KEYS}
            try:
                os.makedirs(USER_PRESET_DIR, exist_ok=True)
                with open(f, 'w', encoding='utf-8') as fh:
                    json.dump(data, fh, ensure_ascii=False, indent=1)
            except OSError:
                QMessageBox.warning(self, tr('Lưu preset'), tr('Không lưu được preset (thư mục không cho ghi).'))
                return
            self.refresh_presets()
            self.preset.blockSignals(True)
            self.preset.setCurrentIndex(max(0, self.preset.findData(safe)))
            self.preset.blockSignals(False)
            self.status.setText(f'Đã lưu preset "{safe}".')

    # ----- xuất -----
    def export_one(self):
        if self.cur:
            self._export([self.cur])

    def _fill_dest(self, folder):
        self.dest.blockSignals(True)
        self.dest.clear()
        self.dest.addItem('📁 ' + tr('Lưu vào: BeSe'), '')
        self.dest.setItemData(0, tr('Thư mục con BeSe nằm cạnh ảnh gốc'), Qt.ToolTipRole)
        if folder:
            self.dest.addItem('📁 ' + tr('Lưu vào: ') + (os.path.basename(folder.rstrip('\\/')) or folder), folder)
            self.dest.setItemData(1, folder, Qt.ToolTipRole)
        self.dest.addItem('📂 ' + tr('Chọn nơi lưu khác…'), '*')
        self.dest.setToolTip(tr('Nơi lưu ảnh xuất: ') + (folder or tr('thư mục con BeSe nằm cạnh ảnh gốc')))
        self.dest.setCurrentIndex(1 if folder else 0)
        self.dest.blockSignals(False)

    def on_dest(self, i):
        if self.dest.itemData(i) == '*':
            cfg = load_config()
            d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục lưu ảnh xuất'), cfg.get('out_dir', ''))
            cfg['out_dir'] = d or cfg.get('out_dir', '')
            save_config(cfg)
            self._fill_dest(cfg['out_dir'])
        else:
            cfg = load_config()
            cfg['out_dir'] = self.dest.itemData(i) or ''
            save_config(cfg)
            self._fill_dest(cfg['out_dir'])
        self.status.setText(f'Lưu vào: {load_config()["out_dir"] or "BeSe"}')

    def export_all(self):
        # đang lọc (chỉ xem ảnh đạt / cân nhắc...) thì chỉ xuất những ảnh đang hiện
        ph = self.visible_photos() if self.cull_filter.currentIndex() else list(self.photos)
        if ph:
            self._export(ph)

    def _export(self, photos):
        fmt = 'tif' if self.fmt.currentIndex() == 1 else 'jpg'
        out_dir = self.dest.currentData() or None
        if out_dir == '*':
            out_dir = None
        for ph in photos:
            if ph.params is None:
                ph.params = inherit(self.base_params)
        dlg = QProgressDialog(tr('Đang xuất…'), tr('Dừng'), 0, len(photos), self)
        dlg.setWindowTitle(tr('Xuất ảnh'))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        self._cancel = False
        dlg.canceled.connect(lambda: setattr(self, '_cancel', True))

        def work(sig, photos, fmt):
            done, times, errs = [], [], []
            lock = threading.Lock()
            count = [0]

            def one(ph):
                if self._cancel:
                    return
                sig.progress.emit(count[0], os.path.basename(ph.path))
                t0 = time.time()
                err = None
                try:
                    if getattr(ph, 'bad', False):
                        raise UserError('file hỏng hoặc không phải ảnh')
                    if ph.preview is None:
                        ph.preview, _ = imageio.load(ph.path, PREVIEW)
                    if ph.analysis is None:
                        ph.analysis = Analysis(ph.preview, need_person=needs_person(ph.params))
                    full, meta = imageio.load(ph.path)
                    nm = os.path.basename(ph.path)
                    out = render(full, ph.analysis, ph.params,
                                 progress=lambda k, n: sig.progress.emit(count[0], f'{nm} · ' + tr('khử nhiễu AI') + f' {k * 100 // n}%'))
                    del full
                    dst = imageio.save(out, imageio.output_path(ph.path, fmt, out_dir), meta, fmt, src=ph.path)
                    with lock:
                        done.append(dst)
                        times.append(time.time() - t0)
                        self._save_settings(ph)
                except UserError as ex:
                    err = f'{os.path.basename(ph.path)}: {ex}'
                except (OSError, ValueError) as ex:
                    if isinstance(ex, PermissionError):
                        err = f'{os.path.basename(ph.path)}: không ghi được vào thư mục xuất (thiếu quyền)'
                    elif getattr(ex, 'errno', None) == 28:
                        err = f'{os.path.basename(ph.path)}: ổ đĩa đầy'
                    else:
                        err = f'{os.path.basename(ph.path)}: file hỏng hoặc không đọc được'
                except MemoryError:
                    err = f'{os.path.basename(ph.path)}: thiếu RAM, hãy đóng bớt phần mềm khác rồi xuất lại'
                except Exception as ex:
                    err = f'{os.path.basename(ph.path)}: {ex}'
                with lock:
                    if err:
                        errs.append(err)
                    count[0] += 1
                    sig.progress.emit(count[0], os.path.basename(ph.path))

            # xuất 2 ảnh cùng lúc (máy đủ RAM): trong lúc một ảnh đang đọc/ghi file, ảnh kia vẫn tính -> nhanh ~25-30%
            n = perf.EXPORT_JOBS if len(photos) > 1 else 1
            if n > 1:
                with ThreadPoolExecutor(n) as ex:
                    list(ex.map(one, photos))
            else:
                for ph in photos:
                    one(ph)
            sig.progress.emit(len(photos), '')
            return done, times, errs

        j = Job(work, photos, fmt)
        j.sig.progress.connect(lambda i, n: (dlg.setValue(i), dlg.setLabelText(tr(f'Đang xuất {n}…' if n else 'Xong'))))
        j.sig.done.connect(lambda r: self._exported(r, dlg))
        j.sig.fail.connect(lambda m: (dlg.close(), self._failed(m)))
        self.pool.start(j)

    def _save_settings(self, ph):
        # nhớ thông số đã chỉnh (thư mục riêng của BePro, không ghi vào thư mục ảnh); lỗi thì bỏ qua, không hỏng việc xuất
        try:
            os.makedirs(MEMO_DIR, exist_ok=True)
            self._write_settings(memo_file(os.path.dirname(ph.path)), ph)
        except Exception:
            pass

    def _write_settings(self, f, ph):
        data = {}
        if os.path.exists(f):
            try:
                data = json.load(open(f, encoding='utf-8'))
            except Exception:
                pass
        data[os.path.basename(ph.path)] = ph.params
        json.dump(data, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    def _exported(self, res, dlg):
        done, times, errs = res
        dlg.close()
        if not done and not errs:
            return
        avg = sum(times) / len(times) if times else 0
        msg = f'Đã xuất {len(done)} ảnh (trung bình {avg:.1f}s/ảnh).'
        if done:
            msg += f'\nThư mục: {os.path.dirname(done[0])}'
        if errs:
            msg += '\n\nLỗi:\n' + '\n'.join(errs[:10])
        self.status.setText(msg.splitlines()[0] + (f'  ·  {os.path.dirname(done[0])}' if done else ''))
        # xuất xong tự mở thư mục chứa ảnh để xem ngay
        for d in list(dict.fromkeys(os.path.dirname(x) for x in done))[:3]:
            _open_path(d)
        if errs:
            QMessageBox.warning(self, tr('Xuất ảnh'), tr(msg))

    def settings(self):
        from engine import perf as P
        cfg = load_config()
        d = QDialog(self)
        d.setWindowTitle(tr('Cài đặt'))
        d.setMinimumWidth(520)
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 16)
        g = QGridLayout()
        g.addWidget(QLabel(tr('Ngôn ngữ')), 0, 0)
        from engine.i18n import LANGS
        lang = QComboBox()
        lang.addItems([n for _, n in LANGS])
        lang.setCurrentIndex(max(0, [c for c, _ in LANGS].index(cfg['lang']) if cfg['lang'] in dict(LANGS) else 0))
        g.addWidget(lang, 0, 1)
        g.addWidget(QLabel(tr('Hiệu năng')), 1, 0)
        perf = QComboBox()
        perf.addItems([tr('Tự động theo máy'), tr('Máy mạnh (nét nhất)'), tr('Máy yếu (nhẹ, nhanh)')])
        perf.setCurrentIndex({'auto': 0, 'high': 1, 'low': 2}.get(cfg['perf'], 0))
        g.addWidget(perf, 1, 1)
        v.addLayout(g)
        hw = P.detect()
        info = QLabel(f"<b>{tr('Máy của bạn')}:</b> {hw['cores']} CPU · {hw['ram']:.0f} GB RAM · "
                      f"{'GPU ' + __import__('engine.he_may', fromlist=['x']).GPU_NAME if hw['gpu'] else 'CPU only'} · "
                      f"{tr('Hiệu năng')}: {'Máy yếu (nhẹ, nhanh)' if P.LOW else 'Máy mạnh (nét nhất)'}")
        info.setText(tr(info.text()) if LANG != 'en' else info.text().replace('Máy yếu (nhẹ, nhanh)', 'Low-end').replace('Máy mạnh (nét nhất)', 'Powerful'))
        info.setWordWrap(True)
        v.addWidget(info)
        h = QLabel(tr('Máy yếu: ảnh xem trước nhỏ hơn, tách nền bằng mô hình nhẹ, dùng ít luồng xử lý hơn. Ảnh xuất vẫn đủ độ phân giải gốc.'))
        h.setObjectName('hint')
        h.setWordWrap(True)
        v.addWidget(h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr('Lưu'))
        bb.button(QDialogButtonBox.Cancel).setText(tr('Hủy'))
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if d.exec() != QDialog.Accepted:
            return
        new = {**cfg, 'lang': LANGS[lang.currentIndex()][0], 'perf': ['auto', 'high', 'low'][perf.currentIndex()]}
        if new == cfg:
            return
        save_config(new)
        m = QMessageBox(self)
        m.setWindowTitle('BeSe')
        m.setText(tr('Cần mở lại BeSe để áp dụng ngôn ngữ / hiệu năng mới.'))
        b_re = m.addButton(tr('Mở lại BeSe ngay'), QMessageBox.AcceptRole)
        m.addButton(tr('Để sau'), QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is b_re:
            from PySide6.QtCore import QProcess
            from engine.he_may import restart_args
            exe, args = restart_args()
            QProcess.startDetached(exe, args if getattr(sys, 'frozen', False) else [os.path.abspath(__file__)])
            QApplication.quit()

    def raw_help(self):
        m = QMessageBox(self)
        m.setWindowTitle(tr('Đọc RAW máy ảnh mới'))
        m.setText(tr('<b>Ảnh này là RAW của máy ảnh quá mới</b> (vd. Sony A7 V) mà bộ đọc RAW tích hợp chưa hỗ trợ, '
                  'nên BeSe đang tạm dùng ảnh JPEG nhúng trong file.<br><br>'
                  'Cài <b>Adobe DNG Converter</b> (miễn phí, chạy offline) một lần, BeSe sẽ tự dùng nó để đọc RAW đầy đủ. '
                  'Cài xong mở lại ảnh là được.'))
        b_open = m.addButton(tr('Mở trang tải của Adobe'), QMessageBox.AcceptRole)
        m.addButton(tr('Để sau'), QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is b_open:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl('https://helpx.adobe.com/camera-raw/desktop/dng-and-file-formats/adobe-dng-converter.html'))

    def about(self):
        d = QDialog(self)
        d.setWindowTitle(tr('Giới thiệu BeSe'))
        d.setMinimumWidth(620)
        v = QVBoxLayout(d)
        v.setContentsMargins(28, 24, 28, 18)
        v.setSpacing(12)
        head = QHBoxLayout()
        if os.path.exists(LOGO):
            lg = QLabel()
            lg.setPixmap(QPixmap(LOGO).scaled(112, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            head.addWidget(lg)
            head.addSpacing(14)
        t = QLabel('<div style="font-size:30pt;font-weight:800;color:#ff7fb5">BeSe</div>'
                   f'<div style="font-size:13pt;color:#ddd">{tr("Sửa ảnh chân dung AI, chạy offline")}</div>'
                   f'<div style="color:#999;margin-top:4px">{tr("Phiên bản ") + VERSION}</div>')
        head.addWidget(t, 1)
        v.addLayout(head)
        body = QLabel(ABOUT_EN + raw_line() + ABOUT_EN_TAIL if LANG != 'vi' else 
            '<p style="font-size:12pt"><b>Phát triển bởi Lưu Thành Đạt</b></p>'
            '<p>BeSe giúp các bạn retouch chân dung nhanh mà da vẫn thật:</p>'
            '<ul style="margin-left:-20px">'
            '<li>Xóa mụn, làm mịn da mà vẫn giữ lỗ chân lông</li>'
            '<li>Xóa tóc con vắt qua mặt</li>'
            '<li>Lọc ảnh AI (JPEG, RAW): chấm nét / mờ, nhắm mắt, quá tối, cháy sáng, gom ảnh chụp liên tiếp</li>'
            '<li>Mở mắt cho ảnh nhắm mắt: lấy đôi mắt mở từ tấm liền kề cùng loạt chụp</li>'
            '<li>Mắt sáng, trắng răng, chỉnh màu môi; tóc bóng mượt, đổi tông tóc</li>'
            '<li>Nắn mặt (thon mặt, V-line, mắt to, mũi gọn) và nắn dáng (eo, bóp bụng, chân dài, tăng chiều cao)</li>'
            '<li>12 bộ màu có sẵn, nạp LUT .cube; thêm ánh nắng</li>'
            '<li>Tự cân phông studio: đều sáng, đều màu, sạch nếp nhăn và vết bẩn</li>'
            '<li>Làm mờ nền hoặc thay nền trắng, xám, đen, ảnh tự chọn</li>'
            '<li>Chỉnh sáng, màu kiểu phòng tối: cân trắng chấm điểm, vùng sáng/tối, đường cong, HSL 8 màu, chỉnh màu 3 vùng, khử ám mờ, làm nét, khử nhiễu</li>'
            '<li>Đọc RAW 16-bit của hầu hết máy ảnh, giữ chi tiết vùng cháy và vùng tối; đọc cả ảnh HEIC của iPhone</li>'
            '<li>Cắt ảnh theo tỉ lệ, xoay thẳng, lưới bố cục</li>'
            '<li>Chèn logo hoặc chữ ký (watermark)</li>'
            '<li>Nút <b>✦ BeSe</b>: một chạm tự chỉnh da, mắt và màu</li>'
            '</ul>'
            '<p><b>Riêng tư:</b> mọi xử lý chạy ngay trên máy, không cần mạng, ảnh không gửi đi đâu. '
            'Ảnh gốc không bao giờ bị ghi đè; ảnh xuất nằm trong thư mục con BeSe. '
            'BeSe không có tài khoản, không thu thập thông tin cá nhân, không theo dõi cách dùng.</p>'
            '<p><b>Dùng AI có trách nhiệm:</b> không dùng BeSe để làm giả, mạo danh, bôi nhọ người khác, '
            'tạo ảnh đồi trụy hay nội dung pháp luật cấm. Mở mắt, nắn mặt, nắn dáng chỉ dùng cho ảnh của người đã đồng ý chụp.</p>'
            + raw_line() +
            '<p><b>Liên hệ:</b> luuthanhdat.org · 0936 606 063 · thanhdatluu@gmail.com</p>'
            '<p style="color:#999;font-size:10pt"><b>Mã nguồn mở được dùng:</b> YuNet (OpenCV Zoo, MIT) nhận mặt · '
            'Face parsing ResNet34 (MIT) tách vùng mặt · BiRefNet lite (MIT) tách người · '
            'RTMPose (OpenMMLab, Apache-2.0) nhận dáng · SCUNet (Kai Zhang và cộng sự, ETH Zürich, Apache-2.0) khử nhiễu AI · ONNX Runtime (MIT) · OpenCV (Apache-2.0) · '
            'LibRaw (LGPL) và rawpy (MIT) đọc RAW · Qt for Python / PySide6 (LGPL) · NumPy, Pillow · pi-heif (BSD), libheif và libde265 (LGPL) đọc HEIC. Xin cảm ơn các tác giả. Chi tiết: nút "Giấy phép bên thứ ba".</p>'
            '<p style="color:#888;font-size:10pt">© 2026 Lưu Thành Đạt. Bảo lưu mọi quyền.</p>')
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sa = QScrollArea()                               # nội dung dài: cuộn, không tràn khỏi màn hình
        sa.setWidget(body)
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scr = self.screen().availableGeometry() if self.screen() else None
        sa.setMinimumHeight(min(560, int(scr.height() * 0.6)) if scr else 560)
        d.resize(700, min(900, int(scr.height() * 0.9)) if scr else 900)
        v.addWidget(sa, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.button(QDialogButtonBox.Ok).setText(tr('Đóng'))
        bb.accepted.connect(d.accept)
        lic = os.path.join(APP_DIR, 'licenses')
        for name, f in (('Điều khoản sử dụng', 'DIEU-KHOAN-SU-DUNG.txt'), ('Giấy phép bên thứ ba', 'THIRD-PARTY-NOTICES.txt')):
            if os.path.exists(os.path.join(lic, f)):
                b = bb.addButton(tr(name), QDialogButtonBox.ActionRole)
                b.setToolTip(tr('Mở file') + ' ' + f)
                b.clicked.connect(lambda _=False, f=f: _open_path(os.path.join(lic, f)))
        v.addWidget(bb)
        d.exec()

    def show_text(self, title, text):
        """Hộp chữ dài (hướng dẫn…): có thanh cuộn, luôn vừa màn hình."""
        d = QDialog(self)
        d.setWindowTitle(title)
        v = QVBoxLayout(d)
        v.setContentsMargins(22, 18, 22, 14)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.PlainText)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lab.setStyleSheet('font-size: 12pt; line-height: 140%; padding-right: 10px;')
        sa = QScrollArea()
        sa.setWidget(lab)
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(sa, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.button(QDialogButtonBox.Ok).setText(tr('Đóng'))
        bb.accepted.connect(d.accept)
        v.addWidget(bb)
        scr = self.screen().availableGeometry() if self.screen() else None
        d.resize(min(820, int(scr.width() * 0.9)) if scr else 820, min(860, int(scr.height() * 0.85)) if scr else 760)
        d.exec()

    def help(self):
        self.show_text(tr('BeSe · Hướng dẫn'), HELP_EN if LANG != 'vi' else (
            'BeSe — phần mềm sửa ảnh AI chạy offline. Phát triển bởi Lưu Thành Đạt.\n\n'
            '• Mở thư mục (Ctrl+O) hoặc kéo thả ảnh/thư mục vào cửa sổ.\n'
            '• Kéo thanh trượt bên phải; bấm đúp tên thanh trượt để về mặc định.\n'
            '• Giữ phím \\ để xem nhanh ảnh gốc; chọn "Chia đôi" để kéo vạch so sánh.\n'
            '• Lăn chuột để phóng to, kéo để di chuyển, bấm đúp để về vừa khung.\n'
            '• Ảnh mới mở sẽ nhận cài đặt của ảnh vừa chỉnh. "Áp cho tất cả ảnh" để đồng bộ cả loạt.\n'
            '• ↺ Khôi phục gốc (Ctrl+Shift+R): bỏ mọi chỉnh sửa của ảnh đang xem; Ctrl+Z để lấy lại.\n'
            '• Lưu preset theo gu riêng ở ô Preset.\n'
            '• Xuất ảnh vào thư mục con BeSe cạnh ảnh gốc. Ảnh gốc không bao giờ bị ghi đè.\n'
            '• Nắn mặt / Nắn dáng: kéo nhẹ tay, 20–40 là tự nhiên. "Chân dài" chỉ có tác dụng với ảnh toàn thân thấy rõ bàn chân.\n'
            '• Lọc ảnh AI (dưới khung xem): chấm cả thư mục, ✓ đạt · ? cân nhắc · ✗ loại (rê chuột lên ảnh để xem lý do). '
            'Chọn "Chỉ ảnh đạt" rồi "Xuất tất cả" là chỉ xuất ảnh đạt; "Chép ảnh đạt ra thư mục…" chỉ sao chép, không xoá ảnh nào.\n'
            '• Màu: chọn bộ màu (Phim Nhật, Hàn Quốc sáng, Cưới pastel…) hoặc nạp LUT .cube; "Ánh nắng" thêm nắng chiếu xiên.\n'
            '• Mở mắt (tab Da → Mắt · Miệng): bấm "👁 Mở mắt tự động", BeSe tìm tấm chụp liền trước / liền sau có mắt mở, '
            'cùng tư thế đầu và nét mặt, rồi ghép đôi mắt đó. Không có tấm đủ giống thì BeSe từ chối chứ không ghép bừa. '
            'Mở cả thư mục loạt chụp để BeSe có ảnh mà tìm.\n'
            '• Da → Tóc: tóc bóng mượt, màu tóc đen sâu hoặc nâu sáng. Nắn dáng: bóp bụng, tăng chiều cao (ảnh toàn thân).\n'
            '• Nền: "✦ Tự cân phông" làm phông studio đều sáng, đều màu, sạch nếp và vết bẩn (thanh "Cân phông" để chỉnh mức).\n'
            '• Nền: làm mờ, chỉnh sáng/màu nền, hoặc thay nền trắng / xám studio / đen / ảnh tự chọn. Lần đầu mỗi ảnh mất khoảng 6 giây để tách người.\n'
            '• Cắt: tab Cắt hiện khung, kéo để dời/đổi cỡ, chọn tỉ lệ 1:1, 4:5, 2:3, 9:16, 16:9…; có lưới một phần ba, đường chéo.\n'
            '• Logo: chèn chữ hoặc logo PNG, chọn vị trí, cỡ, độ đậm. Chỉ in vào ảnh xuất.\n'
            '• Tab Sáng / Màu: chấm điểm trắng (W), phơi sáng, vùng sáng/tối, điểm trắng/đen, đường cong, HSL, chỉnh màu 3 vùng.\n'
            '• Cài đặt (bánh răng): đổi Tiếng Việt / English, chế độ máy yếu.\n'
            '• Mọi xử lý chạy trên máy (GPU qua DirectML), không cần mạng.'))


def qss_text():
    return QSS.replace('CHECKMARK', os.path.join(APP_DIR, 'assets', 'check.png').replace(os.sep, '/'))


def ui_fonts():
    """Phông giao diện theo hệ điều hành + ngôn ngữ (có phông dự phòng cho chữ Trung, Nhật, Hàn, Thái)."""
    if sys.platform == 'darwin':
        base = ['SF Pro Text', 'Helvetica Neue']
        cjk = {'zh': ['PingFang SC'], 'ja': ['Hiragino Sans'], 'ko': ['Apple SD Gothic Neo'], 'th': ['Thonburi']}
        rest = ['PingFang SC', 'Hiragino Sans', 'Apple SD Gothic Neo', 'Thonburi']
    else:
        base = ['Segoe UI']
        cjk = {'zh': ['Microsoft YaHei UI'], 'ja': ['Yu Gothic UI', 'Meiryo UI'], 'ko': ['Malgun Gothic'],
               'th': ['Leelawadee UI']}
        rest = ['Microsoft YaHei UI', 'Yu Gothic UI', 'Malgun Gothic', 'Leelawadee UI']
    return cjk.get(LANG, []) + base + [x for x in rest if x not in cjk.get(LANG, [])]


def style(app, name='BeSe'):
    """Giao diện tối + bộ màu của phần mềm (BeSe hồng, BeMe cam, BePro đỏ mận…)."""
    from engine import theme
    app.setStyle('Fusion')
    pal = app.palette()
    for role, c in [(pal.ColorRole.Window, (37, 37, 40)), (pal.ColorRole.Base, (30, 30, 32)),
                    (pal.ColorRole.AlternateBase, (45, 45, 48)), (pal.ColorRole.Button, (50, 50, 54)),
                    (pal.ColorRole.Text, (225, 225, 225)), (pal.ColorRole.WindowText, (225, 225, 225)),
                    (pal.ColorRole.ButtonText, (225, 225, 225)), (pal.ColorRole.Highlight, (214, 140, 60)),
                    (pal.ColorRole.HighlightedText, (20, 20, 20))]:
        pal.setColor(role, QColor(*c))
    app.setPalette(pal)
    f = app.font()
    f.setFamilies(ui_fonts())
    f.setPointSize(12)
    app.setFont(f)
    pal.setColor(pal.ColorRole.Highlight, QColor(theme.HILITE.get(name, '#d9862f')))
    app.setPalette(pal)
    app.setStyleSheet(theme.recolor(qss_text(), name))
    ACCENT[0] = theme.color(name if name != 'BePro' else 'BeSe')


QSS = '''
QWidget { font-size: 12pt; }
QWidget#top { background: #1d1d20; border-bottom: 1px solid #333; }
QWidget#side { background: #26262a; }
QWidget#rail { background: #1f1f22; border-right: 1px solid #333; }
QToolButton { background: transparent; color: #9a9a9a; border: none; border-radius: 10px; font-size: 10pt; padding: 4px; }
QToolButton:hover { background: #2e2e33; color: #fff; }
QToolButton:checked { background: #33302b; color: #f0a050; }
QPushButton { background: #3a3a40; border: 1px solid #4a4a52; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #46464e; border-color: #f0a050; }
QPushButton:pressed { background: #2e2e33; }
QPushButton#accent { background: #d9862f; color: #111; font-weight: 600; border: none; }
QPushButton#accent:hover { background: #f0a050; }
QComboBox { background: #33333a; border: 1px solid #4a4a52; border-radius: 8px; padding: 6px 10px; min-height: 22px; }
QComboBox QAbstractItemView { background: #2b2b30; selection-background-color: #d9862f; selection-color: #111; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; color: #aaa; padding: 9px 9px; font-size: 12pt; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: #fff; border-bottom: 3px solid #f0a050; }
QTabBar::tab:hover { color: #fff; }
QGroupBox { border: 1px solid #3a3a40; border-radius: 10px; margin-top: 16px; padding: 10px 8px 6px 8px; font-weight: 600; }
QGroupBox#card { margin-top: 6px; padding: 8px 8px 6px 8px; background: #2a2a2e; }
QLabel#cardtitle { color: #f0a050; font-weight: 700; font-size: 12pt; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 2px solid #8a8a8a; border-radius: 4px; background: #1e1e22; }
QCheckBox::indicator:hover { border-color: #f0a050; }
QCheckBox::indicator:checked { background: #d9862f; border-color: #f0a050; image: url(CHECKMARK); }
QToolButton#cardbtn { color: #f0a050; background: #2a2622; border: 1px solid #4a3a2a; border-radius: 8px; padding: 2px 8px; font-size: 10pt; }
QToolButton#cardbtn:hover { background: #3a2f24; color: #ffd08a; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #f0a050; }
QSlider::groove:horizontal { height: 6px; background: #45454c; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #d9862f; border-radius: 3px; }
QSlider::handle:horizontal { background: #f2f2f2; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; }
QSlider::handle:horizontal:hover { background: #ffffff; border: 2px solid #f0a050; }
QScrollArea { border: none; background: transparent; }
QListWidget#film { background: #1a1a1c; border: none; border-top: 1px solid #333; font-size: 10pt; }
QListWidget#film::item { color: #bbb; border-radius: 8px; padding: 4px; }
QListWidget#film::item:selected { background: #d9862f; color: #111; }
QLabel#hint { color: #9a9a9a; font-size: 10.5pt; }
QStatusBar { background: #1d1d20; color: #ccc; }
QStatusBar QLabel { padding: 3px 8px; font-size: 11pt; }
QToolTip { background: #26262b; color: #eeeeee; border: 1px solid #f0a050; border-radius: 6px; padding: 7px 9px; font-size: 11pt; }
QScrollBar:vertical { width: 10px; background: transparent; }
QScrollBar::handle:vertical { background: #4a4a52; border-radius: 5px; min-height: 30px; }
QScrollBar:horizontal { height: 10px; background: transparent; }
QScrollBar::handle:horizontal { background: #4a4a52; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
'''


def raw_line():
    try:
        lr, exe = imageio.raw_support()
    except Exception:
        return ''
    if LANG != 'vi':
        return (f'<p><b>RAW:</b> LibRaw {lr} (Sony, Canon, Nikon, Fujifilm, Panasonic, Olympus, Pentax, Leica, DJI, DNG…) · '
                f'Adobe DNG Converter: {"installed, used automatically for very new cameras (e.g. Sony A7 V)" if exe else "not installed (needed for very new cameras such as Sony A7 V)"}.</p>')
    dng = ('Adobe DNG Converter: đã cài, tự dùng cho máy ảnh mới (vd. Sony A7 V)' if exe
           else 'Adobe DNG Converter: chưa cài (cần cho máy ảnh quá mới như Sony A7 V)')
    return (f'<p><b>Đọc RAW:</b> LibRaw {lr} (Sony, Canon, Nikon, Fujifilm, Panasonic, Olympus, Pentax, Leica, DJI, DNG…) · '
            f'{dng}.</p>')


def translate_tree(root):
    """Dịch toàn bộ chữ trên giao diện đã dựng (nhãn, nút, gợi ý, ô chọn) sang ngôn ngữ đang chọn."""
    for w in root.findChildren(QWidget):
        if isinstance(w, QLabel) and w.text() and '<' not in w.text():
            w.setText(tr(w.text()))
        elif isinstance(w, QLabel) and '</span> ' in w.text():          # nhãn HSL có chấm màu
            a, b = w.text().split('</span> ', 1)
            w.setText(a + '</span> ' + tr(b))
        elif isinstance(w, QPushButton) and w.text():
            w.setText(tr(w.text()))
        elif isinstance(w, QLineEdit) and w.placeholderText():
            w.setPlaceholderText(tr(w.placeholderText()))
        elif isinstance(w, QComboBox) and w.objectName() != 'presets':
            for i in range(w.count()):
                w.setItemText(i, tr(w.itemText(i)))
        if w.toolTip():
            t = w.toolTip()
            if tr(t) != t:                                        # dịch nguyên câu trước
                w.setToolTip(tr(t))
                continue
            m = re.match(r'^(.*?)( \([^\n]+\))?$', t, re.S)       # gợi ý nhiều dòng cũng dịch được
            w.setToolTip(tr(m.group(1)) + (m.group(2) or '') if m else tr(t))


ABOUT_EN = (
    '<p style="font-size:12pt"><b>Developed by Lưu Thành Đạt</b></p>'
    '<p>BeSe helps you retouch portraits quickly while skin stays real:</p>'
    '<ul style="margin-left:-20px">'
    '<li>Remove blemishes, smooth skin while keeping pores</li>'
    '<li>Remove flyaway hair across the face</li>'
    '<li>AI culling (JPEG, RAW): sharp / blurry, closed eyes, too dark, blown highlights, burst grouping</li>'
    '<li>Open closed eyes using the open eyes from the neighbouring shot of the same burst</li>'
    '<li>Brighter eyes, whiter teeth, lip color; glossy hair, hair tone</li>'
    '<li>Face shaping (slim face, V-line, bigger eyes, slimmer nose) and body shaping (waist, belly, legs, height)</li>'
    '<li>12 built-in color looks, .cube LUT import; sunlight effect</li>'
    '<li>Auto even studio backdrop: even light and colour, no wrinkles or stains</li>'
    '<li>Blur or replace the background (white, gray, black, your own image)</li>'
    '<li>Darkroom-style light and color: white balance picker, highlights/shadows, tone curve, 8-color HSL, '
    'color grading, dehaze, sharpening, noise reduction</li>'
    '<li>16-bit RAW from most cameras, keeping highlight and shadow detail; iPhone HEIC too</li>'
    '<li>Crop by ratio, straighten, composition grids</li>'
    '<li>Logo or signature watermark</li>'
    '<li><b>✦ BeSe</b> button: one-tap skin, eyes and color</li>'
    '</ul>'
    '<p><b>Privacy:</b> everything runs on your computer, no internet needed, photos never leave the machine. No account, no personal data collection, no usage tracking. '
    'Originals are never overwritten; exports go to the BeSe subfolder.</p>')
ABOUT_EN_TAIL = (
    '<p><b>Responsible AI use:</b> do not use BeSe to fake, impersonate or defame anyone, or to create pornographic '
    'or otherwise illegal content. Open eyes, face and body shaping are only for photos of people who agreed to be photographed.</p>'
    '<p><b>Contact:</b> luuthanhdat.org · 0936 606 063 · thanhdatluu@gmail.com</p>'
    '<p style="color:#999;font-size:10pt"><b>Open-source components:</b> YuNet (OpenCV Zoo, MIT) face detection · '
    'Face parsing ResNet34 (MIT) · BiRefNet lite (MIT) person segmentation · '
    'RTMPose (OpenMMLab, Apache-2.0) pose · SCUNet (Kai Zhang et al., ETH Zürich, Apache-2.0) AI denoise · ONNX Runtime (MIT) · OpenCV (Apache-2.0) · '
    'LibRaw (LGPL) and rawpy (MIT) RAW decoding · Qt for Python / PySide6 (LGPL) · NumPy, Pillow · pi-heif (BSD), libheif and libde265 (LGPL) HEIC decoding. Thanks to all authors. Details: "Third-party licences" button.</p>'
    '<p style="color:#888;font-size:10pt">© 2026 Lưu Thành Đạt. All rights reserved.</p>')
HELP_EN = (
    'BeSe — offline AI photo retouching. Developed by Lưu Thành Đạt.\n\n'
    '• Open a folder (Ctrl+O) or drag photos/folders into the window.\n'
    '• ↺ Restore original (Ctrl+Shift+R): removes every edit of the current photo; Ctrl+Z brings them back.\n'
    '• Drag the sliders on the right; double-click a slider name to reset it.\n'
    '• Hold \\ to peek at the original; choose "Split" to compare with a divider.\n'
    '• Scroll to zoom, drag to pan, double-click to fit.\n'
    '• Newly opened photos inherit the last settings. "Apply to all" syncs the whole batch.\n'
    '• Save your own looks in the Preset box.\n'
    '• Light / Color tabs: white balance picker (W), exposure, highlights/shadows, whites/blacks, curve, HSL, color grading.\n'
    '• Exports go to the BeSe subfolder next to the originals, which are never overwritten.\n'
    '• Shape: go gently, 20–40 looks natural. "Longer legs" only works on full-body photos.\n'
    '• AI culling (below the viewer): rates the whole folder, ✓ keep · ? maybe · ✗ reject (hover a photo for the reason). '
    'Choose "Keepers only" then "Export all" to export just the keepers; "Copy keepers to folder…" only copies, nothing is deleted.\n'
    '• Color: pick a look (Japanese film, Bright Korean, Wedding pastel…) or load a .cube LUT; "Sunlight" adds slanted sun rays.\n'
    '• Open eyes (Skin → Eyes · Mouth): click "👁 Auto open eyes"; BeSe finds the shot right before / after with open eyes, '
    'the same head pose and expression, and blends those eyes in. If no shot is close enough, BeSe refuses instead of guessing. '
    'Open the whole burst folder so BeSe has shots to choose from.\n'
    '• Skin → Hair: glossy hair, deep black or light brown tone. Body: slim belly, increase height (full-body photos).\n'
    '• Background: "✦ Auto even backdrop" evens a studio backdrop and removes wrinkles and stains (fine-tune with the slider).\n'
    '• Background: blur, adjust, or replace with white / studio gray / black / your own image.\n'
    '• Crop: drag the frame, choose 1:1, 4:5, 2:3, 9:16, 16:9…; thirds and diagonal grids.\n'
    '• Logo: add text or a PNG logo; only printed on exported photos.\n'
    '• Settings (gear): language and low-end PC mode.\n'
    '• Everything runs locally (GPU via DirectML), no internet needed.')


def main():
    app = QApplication(sys.argv)
    style(app)
    if os.path.exists(ICON):
        app.setWindowIcon(QIcon(ICON))
    try:                                  # để thanh tác vụ Windows hiện logo BeSe thay vì logo Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LuuThanhDat.BeSe')
    except Exception:
        pass
    w = Main()
    from apps.welcome import show_fit
    show_fit(w)

    def on_error(t, v, tb):
        # lỗi bất ngờ: không làm sập app, ghi nhật ký để sửa, báo nhẹ ở thanh trạng thái
        try:
            with open(os.path.join(USER_DIR, 'beme_log.txt'), 'a', encoding='utf-8') as f:
                f.write(time.strftime('\n[%Y-%m-%d %H:%M:%S]\n') + ''.join(traceback.format_exception(t, v, tb)))
            w.status.setText('Có lỗi nhỏ, BeSe đã ghi vào beme_log.txt. Bạn cứ tiếp tục làm việc.')
        except Exception:
            pass
    sys.excepthook = on_error
    if len(sys.argv) > 1:
        p = sys.argv[1]
        if os.path.isdir(p):
            w.add_paths(list_dir(p), replace=True)
        else:
            w.add_paths(sys.argv[1:])
    from engine.he_may import on_file_open
    on_file_open(app, lambda ps: w.add_paths(list_dir(ps[0]), replace=True) if len(ps) == 1 and os.path.isdir(ps[0])
                 else w.add_paths(ps))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
