"""BeWe: Xem trước khung video timelapse trước khi xuất.

Chạy thử ngay trên ảnh nhỏ đã dò mắt: khung cắt giống hệt lúc dựng video (dùng chung timelapse.frame_boxes).
Người dùng nới / siết cỡ khung, xem bản ngang hoặc bản dọc, xem cả ảnh gốc kèm khung cắt, rồi bấm "Dùng khung này".
"""
import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QRadioButton, QSizePolicy,
                               QSlider, QVBoxLayout, QWidget)

from engine import timelapse
from engine.i18n import tr


def _u8(a):
    if a.dtype == np.uint8:
        return np.ascontiguousarray(a)
    return np.ascontiguousarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))


def _qimg(u8):
    h, w = u8.shape[:2]
    return QImage(u8.data, w, h, w * 3, QImage.Format_RGB888).copy()


MIN_TRIM = 8             # đoạn xuất ít nhất 8 ảnh (dưới 1 giây ở 12 ảnh/giây thì không thành video)


POS_W = 230                                            # bề ngang chữ "Ảnh 3/48 · …" cạnh thanh chạy


class _TrimBar(QWidget):
    """Thanh chặn đầu / cuối: phần xanh là đoạn sẽ xuất, phần sọc xám bị chặn bỏ. Hai tay nắm vuông ở hai đầu: kéo
    để chặn (vừa kéo vừa hiện đúng ảnh ở mốc đó). Bấm vào chỗ khác trên thanh: nhảy tới ảnh đó. Vạch trắng: ảnh đang xem."""
    HW = 14                                            # cỡ tay nắm vuông

    def __init__(self, owner):
        super().__init__()
        self.o = owner
        self.setFixedHeight(26)
        self.setMouseTracking(True)
        self.drag = None
        self.setToolTip(tr('Kéo 2 ô vuông ở hai đầu để chặn đầu / cuối chuỗi out nét: chỉ đoạn xanh được đưa vào video.'))

    def _x(self, i):
        o, m = self.o, self.HW / 2
        return m + (i / max(1, o.n - 1)) * (self.width() - 2 * m)

    def _i(self, x):
        o, m = self.o, self.HW / 2
        return int(round((x - m) / max(1.0, self.width() - 2 * m) * (o.n - 1)))

    def paintEvent(self, e):
        o = self.o
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, H = self.width(), self.height()
        ty, th = 8, 10
        p.fillRect(0, ty, w, th, QColor('#3a3a3a'))
        p.setPen(QPen(QColor('#555'), 1))
        for x in range(-th, w, 6):                    # sọc chéo: phần bị chặn
            p.drawLine(x, ty + th, x + th, ty)
        a, b = self._x(o.ta), self._x(o.tb)
        p.fillRect(int(a), ty, max(2, int(b - a)), th, QColor('#6fbf4a'))
        c = self._x(o.i)                               # ảnh đang xem
        p.fillRect(int(c) - 1, 2, 3, H - 4, QColor('#ffffff'))
        for k, x in (('a', a), ('b', b)):
            hot = self.drag == k
            p.setPen(QPen(QColor('#ffffff'), 1.5))
            p.setBrush(QColor('#ffd23c' if hot else '#e8e8e8'))
            p.drawRect(int(x - self.HW / 2), (H - self.HW - 6) // 2, self.HW, self.HW + 6)
            p.setPen(QPen(QColor('#333'), 1.5))
            gx = int(x)
            p.drawLine(gx - 2, H // 2 - 4, gx - 2, H // 2 + 4)
            p.drawLine(gx + 2, H // 2 - 4, gx + 2, H // 2 + 4)
        p.end()

    def _which(self, x):
        a, b = self._x(self.o.ta), self._x(self.o.tb)
        da, db = abs(x - a), abs(x - b)
        if min(da, db) > self.HW:
            return None
        if da == db:                                   # hai tay nắm chồng nhau: kéo về phía nào thì lấy tay đó
            return 'a' if x <= a else 'b'
        return 'a' if da < db else 'b'

    def mousePressEvent(self, e):
        x = e.position().x()
        self.drag = self._which(x)
        if self.drag is None:
            self.o.pos.setValue(max(0, min(self.o.n - 1, self._i(x))))
        self.update()

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self.drag is None:
            self.setCursor(Qt.SizeHorCursor if self._which(x) else Qt.PointingHandCursor)
            return
        o = self.o
        i = max(0, min(o.n - 1, self._i(x)))
        lim = min(MIN_TRIM, o.n) - 1
        if self.drag == 'a':
            i = min(i, o.tb - lim)
            if i != o.ta:
                o.set_trim(i, None, quiet=True)
        else:
            i = max(i, o.ta + lim)
            if i != o.tb:
                o.set_trim(None, i, quiet=True)
        o.pos.setValue(i)                              # vừa kéo vừa xem đúng ảnh ở mốc chặn

    def mouseReleaseEvent(self, e):
        if self.drag and self.o.on_trim:
            self.o.on_trim()
        self.drag = None
        self.update()


class XemTruoc(QDialog):
    # kết quả khi duyệt nhiều video: exec() trả về một trong các số này
    CANCEL_ALL, USE, SKIP, USE_REST = 0, 1, 2, 3

    def __init__(self, parent, small, eye, lost, B, lock, zoom_pct, sug_pct, fixed, per_sec, want_h, want_v,
                 batch=None, embedded=False, src_w=None, pins=None, on_pick=None, on_redo=None, trim=None,
                 on_trim=None, edge=True):
        """batch: (tên video, thứ tự, tổng số) khi duyệt lần lượt các video đã tích trước khi dựng hàng loạt.
        embedded: nằm trong cửa sổ Duyệt các video (không có hàng nút riêng).
        pins: {chỉ số ảnh: (x, y) 0..1} điểm mắt khách đã chấm. on_pick(i, x, y): khách bấm vào mắt thật (x, y 0..1,
        None = xoá điểm ảnh i). on_redo(): dò lại video theo các điểm đã chấm.
        trim: (ảnh đầu, ảnh cuối) đoạn sẽ xuất (chặn bỏ đầu / cuối out nét). on_trim(): báo đổi đoạn."""
        super().__init__(parent)
        if embedded:
            self.setWindowFlags(Qt.Widget)
        self.batch = batch
        self.setWindowTitle(tr('Xem trước khung video') +
                            (f' · {batch[0]} ({batch[1]}/{batch[2]})' if batch else ''))
        self.small = [_u8(a) for a in small]
        self.eye, self.lost, self.B, self.lock = eye, set(lost), B, lock
        self.sug = sug_pct
        self.src_w, self.want_h, self.want_v = src_w, want_h, want_v
        self.sh, self.sw = self.small[0].shape[:2]
        self.n = len(self.small)
        self.i = 0
        self.CH = self.CV = None
        self.pins = dict(pins or {})
        self.on_pick, self.on_redo, self.on_trim = on_pick, on_redo, on_trim
        self.ta, self.tb = trim if trim else (0, len(small) - 1)
        self.ta, self.tb = max(0, min(self.ta, len(small) - 1)), max(0, min(self.tb, len(small) - 1))

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.r_h = QRadioButton(tr('Bản ngang 16:9'))
        self.r_v = QRadioButton(tr('Bản dọc 9:16'))
        self.r_h.setEnabled(want_h or not want_v)
        self.r_v.setEnabled(want_v)
        (self.r_h if (want_h or not want_v) else self.r_v).setChecked(True)
        self.k_full = QCheckBox(tr('Hiện cả ảnh gốc (khung cắt màu vàng)'))
        for w in (self.r_h, self.r_v):
            w.toggled.connect(lambda on: on and self.CH is not None and self.recompute())
            top.addWidget(w)
        top.addStretch(1)
        top.addWidget(self.k_full)
        self.k_full.toggled.connect(lambda _: self.show_frame())
        v.addLayout(top)

        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(640, 400)
        self.view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.view.setStyleSheet('background:#111')
        self.view.mousePressEvent = self._click
        v.addWidget(self.view, 1)

        if on_pick and lock:                          # máy bám nhầm (bóng dưới nước, con khác…): khách chấm lại mắt
            fx = QHBoxLayout()
            self.k_pick = QPushButton('🎯 ' + tr('Sửa điểm mắt'))
            self.k_pick.setCheckable(True)
            self.k_pick.setToolTip(tr('Máy bám nhầm (vd bóng con chim dưới nước): bật nút này, kéo tới ảnh bị nhầm, '
                                      'bấm vào MẮT con chim thật. Chấm vài ảnh rồi bấm Dò lại.'))
            self.k_pick.toggled.connect(self._pick_mode)
            fx.addWidget(self.k_pick)
            self.b_unpin = QPushButton(tr('Xoá điểm ảnh này'))
            self.b_unpin.clicked.connect(self._unpin)
            fx.addWidget(self.b_unpin)
            self.b_redo = QPushButton('↻ ' + tr('Dò lại theo điểm đã chấm'))
            self.b_redo.clicked.connect(lambda: self.on_redo and self.on_redo())
            fx.addWidget(self.b_redo)
            self.lb_pins = QLabel('')
            self.lb_pins.setObjectName('hint')
            fx.addWidget(self.lb_pins, 1)
            v.addLayout(fx)
            self._pins_ui()

        play = QHBoxLayout()
        self.b_play = QPushButton('▶')
        self.b_play.setFixedWidth(48)
        self.b_play.setToolTip(tr('Chạy thử theo nhịp ảnh / giây đã chọn'))
        self.b_play.clicked.connect(self.toggle_play)
        play.addWidget(self.b_play)
        self.b_prev = QPushButton('|◀')
        self.b_prev.setFixedWidth(40)
        self.b_prev.setToolTip(tr('Ảnh trước (phím ←)'))
        self.b_prev.setAutoRepeat(True)
        self.b_prev.clicked.connect(lambda: self.step(-1))
        self.b_next = QPushButton('▶|')
        self.b_next.setFixedWidth(40)
        self.b_next.setToolTip(tr('Ảnh tiếp theo (phím →)'))
        self.b_next.setAutoRepeat(True)
        self.b_next.clicked.connect(lambda: self.step(1))
        play.addWidget(self.b_prev)
        play.addWidget(self.b_next)
        for b in (self.b_play, self.b_prev, self.b_next):
            b.setFocusPolicy(Qt.NoFocus)              # phím ← → luôn là sang ảnh, không nhảy giữa các nút
        self.setFocusPolicy(Qt.StrongFocus)
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setRange(0, self.n - 1)
        self.pos.valueChanged.connect(self._seek)
        play.addWidget(self.pos, 1)
        self.lb_pos = QLabel('')
        self.lb_pos.setFixedWidth(POS_W)               # rộng cố định: chữ dài ra không làm thanh chạy co lại
        self.lb_pos.setWordWrap(True)
        play.addWidget(self.lb_pos)
        v.addLayout(play)
        tb = QHBoxLayout()                             # thanh chặn thẳng hàng với thanh chạy
        self.tbar = _TrimBar(self)
        tb.addSpacing(48 + 40 + 40 + 2 * play.spacing() + 2)
        tb.addWidget(self.tbar, 1)
        tb.addSpacing(POS_W + play.spacing() + 2)
        v.addLayout(tb)

        cut = QHBoxLayout()                            # chặn đầu / cuối: chỉ xuất đoạn giữa hai mốc
        self.b_ta = QPushButton('⟦ ' + tr('Đặt đầu ở ảnh này'))
        self.b_ta.setToolTip(tr('Đầu chuỗi out nét: kéo tới ảnh nét đầu tiên rồi bấm. Ảnh trước đó không đưa vào video.'))
        self.b_ta.clicked.connect(lambda: self.set_trim(self.i, None))
        self.b_tb = QPushButton(tr('Đặt cuối ở ảnh này') + ' ⟧')
        self.b_tb.setToolTip(tr('Cuối chuỗi out nét: kéo tới ảnh nét cuối cùng rồi bấm. Ảnh sau đó không đưa vào video.'))
        self.b_tb.clicked.connect(lambda: self.set_trim(None, self.i))
        self.b_tclr = QPushButton(tr('Bỏ chặn'))
        self.b_tclr.clicked.connect(lambda: self.set_trim(0, self.n - 1))
        self.lb_trim = QLabel('')
        self.lb_trim.setObjectName('hint')
        for w in (self.b_ta, self.b_tb, self.b_tclr):
            cut.addWidget(w)
        cut.addWidget(self.lb_trim, 1)
        v.addLayout(cut)
        self._trim_ui()

        z = QHBoxLayout()
        z.addWidget(QLabel(tr('Cỡ khung quanh con vật (%)')))
        self.zoom = QSlider(Qt.Horizontal)
        zmin = int(np.ceil(timelapse.min_zoom(src_w, want_h, want_v) * 100)) if src_w else 15
        self.zoom.setRange(max(15, zmin), 100)       # nhỏ hơn nữa thì video phải phóng to quá mức -> mờ
        self.zoom.setValue(int(zoom_pct))
        self.zoom.setToolTip(tr('Phần trăm bề ngang ảnh gốc. Nhỏ: con vật to, cận. Lớn: thấy nhiều cảnh xung quanh.'))
        self.zoom.valueChanged.connect(self.recompute)
        z.addWidget(self.zoom, 1)
        self.lb_zoom = QLabel('')
        self.lb_zoom.setMinimumWidth(48)
        z.addWidget(self.lb_zoom)
        b_sug = QPushButton(tr('Về đề xuất') + (f' {sug_pct}%' if sug_pct else ''))
        b_sug.setEnabled(bool(sug_pct))
        b_sug.clicked.connect(lambda: self.zoom.setValue(int(sug_pct)))
        z.addWidget(b_sug)
        v.addLayout(z)

        self.k_fixed = QCheckBox(tr('Giữ cỡ khung cố định (không tự zoom vào khi con vật sát mép ảnh)'))
        self.k_fixed.setToolTip(tr('Bỏ chọn: con vật sát mép thì BeWe zoom vào dần để mắt vẫn giữa khung, và khung co '
                                   'giãn theo cỡ con vật. Chọn: khung giữ nguyên cỡ, chỉ trượt theo con vật, '
                                   'hình thoáng hơn nhưng mắt có lúc lệch tâm.'))
        self.k_fixed.setChecked(bool(fixed))
        self.k_fixed.toggled.connect(lambda _: self.recompute())
        v.addWidget(self.k_fixed)
        self.k_edge = QCheckBox(tr('Bù viền khi con vật sát mép ảnh (khung ra ngoài mép, phần thiếu lấp nền mờ)'))
        self.k_edge.setToolTip(tr('Con vật bay sát mép ảnh gốc: khung vẫn đưa con vật vào giữa, phần ngoài mép ảnh được '
                                  'lấp bằng nền làm mờ. Bỏ chọn: khung dừng ở mép ảnh, con vật lệch về phía mép.'))
        self.k_edge.setChecked(bool(edge))
        self.k_edge.toggled.connect(lambda _: self.recompute())
        v.addWidget(self.k_edge)
        if not lock:                                  # không khoá mắt: video giữ nguyên khung ảnh gốc
            self.zoom.setValue(100)
            for w in (self.zoom, b_sug, self.k_fixed, self.k_edge):
                w.setEnabled(False)
        self.lb_info = QLabel('')
        self.lb_info.setObjectName('hint')
        self.lb_info.setWordWrap(True)
        v.addWidget(self.lb_info)

        bt = QHBoxLayout()
        if embedded:
            bt = None
        elif batch:
            head = QLabel(f'<b>{batch[0]}</b> · ' + tr('duyệt') + f' {batch[1]}/{batch[2]}')
            bt.addWidget(head)
        if bt is not None:
            self._buttons(bt, batch)
            v.addLayout(bt)

        self.timer = QTimer(self)
        self.timer.setInterval(int(1000 / max(1, per_sec)))
        self.timer.timeout.connect(self._tick)
        if not embedded:
            self.resize(1100, 820)
        self.recompute()

    def _buttons(self, bt, batch):
        bt.addStretch(1)
        if batch:
            b_cancel = QPushButton(tr('Hủy tất cả'))
            b_cancel.clicked.connect(lambda: self.done(self.CANCEL_ALL))
            b_skip = QPushButton(tr('Bỏ video này'))
            b_skip.clicked.connect(lambda: self.done(self.SKIP))
            bt.addWidget(b_cancel)
            bt.addWidget(b_skip)
            if batch[1] < batch[2]:
                b_rest = QPushButton(tr('Dùng khung này cho các video còn lại'))
                b_rest.setToolTip(tr('Không duyệt từng video nữa: các video còn lại dùng cùng cỡ khung và lựa chọn này'))
                b_rest.clicked.connect(lambda: self.done(self.USE_REST))
                bt.addWidget(b_rest)
            b_ok = QPushButton(tr('Duyệt, sang video tiếp') if batch[1] < batch[2] else tr('Duyệt, bắt đầu dựng'))
        else:
            b_cancel = QPushButton(tr('Hủy'))
            b_cancel.clicked.connect(self.reject)
            bt.addWidget(b_cancel)
            b_ok = QPushButton(tr('Dùng khung này'))
        b_ok.setDefault(True)
        b_ok.clicked.connect(lambda: self.done(self.USE))
        bt.addWidget(b_ok)

    # ---------- chặn đầu / cuối ----------
    def trim(self):
        """(ảnh đầu, ảnh cuối) nếu có chặn, None nếu xuất cả chuỗi."""
        return None if (self.ta, self.tb) == (0, self.n - 1) else (self.ta, self.tb)

    def trim_len(self):
        return self.tb - self.ta + 1

    def set_trim(self, a, b, quiet=False):
        """quiet: đang kéo tay nắm, chỉ vẽ lại (báo on_trim khi thả chuột)."""
        a = self.ta if a is None else int(a)
        b = self.tb if b is None else int(b)
        if b - a + 1 < min(MIN_TRIM, self.n):          # quá ngắn hoặc đầu nằm sau cuối: không nhận
            self.lb_trim.setText('⚠ ' + tr('Đoạn xuất phải có ít nhất') + f' {min(MIN_TRIM, self.n)} ' + tr('ảnh') +
                                 ' (' + tr('mốc đầu phải trước mốc cuối') + ')')
            return
        self.ta, self.tb = a, b
        self._trim_ui()
        self.show_frame()
        if self.on_trim and not quiet:
            self.on_trim()

    def _trim_ui(self):
        k = self.trim_len()
        if self.trim():
            self.lb_trim.setText(tr('Xuất ảnh') + f' {self.ta + 1}–{self.tb + 1} ({k} ' + tr('ảnh') + ', ' +
                                 tr('bỏ') + f' {self.n - k})')
        else:
            self.lb_trim.setText(tr('Xuất cả chuỗi') + f' ({self.n} ' + tr('ảnh') + ')')
        self.b_tclr.setEnabled(bool(self.trim()))
        self.tbar.update()

    # ---------- sửa điểm mắt ----------
    def _pick_mode(self, on):
        if on:
            if self.timer.isActive():
                self.toggle_play()
            self.k_full.setChecked(True)              # phải thấy cả ảnh gốc mới bấm được vào con chim thật
            self.view.setCursor(Qt.CrossCursor)
        else:
            self.view.unsetCursor()
        self._pins_ui()

    def _pins_ui(self):
        if not hasattr(self, 'lb_pins'):
            return
        n = len(self.pins)
        on = self.k_pick.isChecked()
        self.b_unpin.setEnabled(self.i in self.pins)
        self.b_redo.setEnabled(n > 0)
        self.lb_pins.setText((tr('Bấm vào MẮT con chim thật trên ảnh. ') if on else '') +
                             (tr('Đã chấm') + f' {n} ' + tr('ảnh') if n else ''))

    def _img_xy(self, e):
        """Toạ độ bấm trên khung hình -> (x, y) 0..1 của ảnh (khi đang hiện cả ảnh gốc)."""
        pm = self.view.pixmap()
        if pm is None or pm.isNull():
            return None
        pw, ph = pm.width(), pm.height()
        ox, oy = (self.view.width() - pw) / 2, (self.view.height() - ph) / 2
        p = e.position() if hasattr(e, 'position') else e.pos()
        x, y = (p.x() - ox) / pw, (p.y() - oy) / ph
        return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None

    def _click(self, e):
        self.setFocus()
        if not (hasattr(self, 'k_pick') and self.k_pick.isChecked() and self.k_full.isChecked()):
            return
        xy = self._img_xy(e)
        if xy is None:
            return
        self.pins[self.i] = xy
        self.on_pick(self.i, *xy)
        self._follow()

    def _follow(self):
        """Khung đi theo điểm vừa chấm NGAY (ảnh đang xem), rồi tự dò lại cả video sau khi khách ngừng bấm."""
        self.eye = np.array(self.eye, np.float64)
        for i, (x, y) in self.pins.items():
            if 0 <= i < self.n:
                self.eye[i] = (x * self.sw, y * self.sh)
        self.recompute()
        self._pins_ui()
        if self.on_redo:
            if not hasattr(self, '_redo_t'):
                self._redo_t = QTimer(self)
                self._redo_t.setSingleShot(True)
                self._redo_t.timeout.connect(self.on_redo)
            self._redo_t.start(700)
            self.lb_pins.setText(tr('Đang dò lại theo điểm mắt đã chấm…'))

    def _unpin(self):
        if self.i in self.pins:
            self.pins.pop(self.i)
            self.on_pick(self.i, None, None)
            self._follow()

    def hideEvent(self, e):
        self.timer.stop()
        self.b_play.setText('▶')
        super().hideEvent(e)

    # ---------- kết quả ----------
    def zoom_pct(self):
        return self.zoom.value()

    def fixed(self):
        return self.k_fixed.isChecked()

    def edge(self):
        return self.k_edge.isChecked()

    # ---------- tính khung ----------
    def recompute(self, *_):
        z = self.zoom.value()
        self.lb_zoom.setText(f'{z}%')
        self.CH, self.CV = timelapse.frame_boxes(self.eye, self.sw, self.sh, z / 100, self.B, self.lock,
                                                 True, True, self.k_fixed.isChecked(), self.src_w,
                                                 eye_mode=bool(self.pins), lost=sorted(self.lost),
                                                 edge=self.k_edge.isChecked())
        # khung nhỏ nhất so với khung đặt: cho biết BeWe đã phải zoom vào bao nhiêu ở đoạn con vật sát mép
        base = z / 100 * self.sw
        fixed = self.k_fixed.isChecked()
        k = timelapse.bird_scale(self.B, self.n) if (self.lock and not fixed) else np.ones(self.n)
        # so với khung ĐÁNG LẼ có ở từng ảnh (đã tính cỡ con vật), không so với cỡ đặt: con vật nhỏ đi thì khung
        # nhỏ theo là bình thường, không phải "zoom vào vì sát mép"
        tight = float((self.CH[:, 2] / (base * k)).min()) if base else 1
        msg = tr('Khung ngang rộng ') + f'{int(base)}' + tr(' điểm ảnh trên ảnh xem trước.')
        if self.lock and self.B is not None and not self.pins:
            _, w = timelapse.aim_points(self.eye, self.B, base * k, 16 / 9)
            if float(np.mean(w)) < 0.5:
                msg += ' ' + tr('Con vật nhỏ trong khung: BeWe canh GIỮA CON VẬT (mắt quá nhỏ, canh mắt dễ lệch).')
        if tight < 0.97:
            msg += ' ' + tr('Có đoạn BeWe phải zoom vào tới ') + f'{int(round(100 / tight))}%' + \
                   tr(' để giữ mắt giữa khung (con vật sát mép). Thấy chặt quá: nới cỡ khung hoặc chọn Giữ cỡ khung cố định.')
        ne = timelapse.edge_count(self.eye, self.CH if self.r_h.isChecked() else self.CV, self.sw, self.sh)
        if ne:                                        # chim sát mép ảnh gốc: khung không dời thêm được -> mắt lệch
            msg += ' ⚠ ' + tr('Có') + f' {ne} ' + tr('ảnh mắt lệch tâm vì con vật sát mép ảnh gốc (ngoài mép không còn hình '
                                                       'để dời khung).')
        if self.src_w:                                # độ phóng to khi xuất: càng lớn càng mờ
            s = self.src_w / self.sw
            ups = []
            if self.want_h:
                ups.append(tr('ngang 4K') + f' ×{3840 / (self.CH[:, 2].min() * s):.1f}')
            if self.want_v:
                ups.append(tr('dọc') + f' ×{1080 / (self.CV[:, 2].min() * s):.1f}')
            msg += ' ' + tr('Phóng to khi xuất (lúc cận nhất): ') + ', '.join(ups) + '.'
        self.lb_info.setText(msg)
        self.show_frame()

    # ---------- chạy thử ----------
    def toggle_play(self):
        if self.timer.isActive():
            self.timer.stop()
            self.b_play.setText('▶')
        else:
            if self.i >= self.tb or self.i < self.ta:     # chạy thử chỉ trong đoạn sẽ xuất
                self.pos.setValue(self.ta)
            self.timer.start()
            self.b_play.setText('⏸')

    def step(self, d):
        """Sang ảnh trước / sau (dừng chạy thử nếu đang chạy)."""
        if self.timer.isActive():
            self.toggle_play()
        self.pos.setValue(max(0, min(self.n - 1, self.i + d)))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Right, Qt.Key_Left):
            self.step(1 if e.key() == Qt.Key_Right else -1)
            return
        if e.key() == Qt.Key_Space:
            self.toggle_play()
            return
        super().keyPressEvent(e)

    def _tick(self):
        if self.i >= self.tb or self.i < self.ta:
            self.pos.setValue(self.ta)
        else:
            self.pos.setValue(self.i + 1)

    def _seek(self, i):
        self.i = int(i)
        self.show_frame()
        if hasattr(self, 'tbar'):
            self.tbar.update()

    def show_frame(self):
        if self.CH is None:
            return
        horiz = self.r_h.isChecked()
        C = self.CH if horiz else self.CV
        im = self.small[self.i]
        x, y, w, h = C[self.i]
        if self.k_full.isChecked():
            qi = _qimg(im)
            p = QPainter(qi)
            p.setRenderHint(QPainter.Antialiasing)
            dim = QColor(0, 0, 0, 140)
            W, H = self.sw, self.sh
            p.fillRect(0, 0, W, int(y), dim)
            p.fillRect(0, int(y + h), W, H - int(y + h), dim)
            p.fillRect(0, int(y), int(x), int(h), dim)
            p.fillRect(int(x + w), int(y), W - int(x + w), int(h), dim)
            p.setPen(QPen(QColor('#ffd23c'), max(2, W // 400)))
            p.drawRect(int(x), int(y), int(w), int(h))
            ex, ey = self.eye[self.i]
            p.drawEllipse(int(ex) - 6, int(ey) - 6, 12, 12)
            if self.i in self.pins:                   # điểm mắt khách chấm: chấm xanh lá
                px, py = self.pins[self.i]
                r = max(7, W // 120)
                p.setPen(QPen(QColor('#5dff7a'), max(2, W // 300)))
                p.drawEllipse(int(px * W) - r, int(py * H) - r, 2 * r, 2 * r)
                p.drawLine(int(px * W) - 2 * r, int(py * H), int(px * W) - r, int(py * H))
                p.drawLine(int(px * W) + r, int(py * H), int(px * W) + 2 * r, int(py * H))
            p.end()
        else:
            ow = 640 if horiz else 360
            oh = 360 if horiz else 640
            s = max(1.0, self.view.height() / oh)
            ow, oh = int(ow * s), int(oh * s)
            qi = _qimg(timelapse.cut(im, C[self.i], ow, oh, None if self.B is None else self.B[self.i]))
        pm = QPixmap.fromImage(qi).scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._trim_mark(pm)
        self.view.setPixmap(pm)
        lost = ' · ' + tr('mất dấu (nội suy)') if self.i in self.lost else ''
        pin = ' · ' + tr('đã chấm mắt') if self.i in self.pins else ''
        out = ' · ' + tr('bị chặn, không xuất') if not (self.ta <= self.i <= self.tb) else ''
        self.lb_pos.setText(tr('Ảnh ') + f'{self.i + 1}/{self.n}' + lost + pin + out)
        if hasattr(self, 'b_unpin'):
            self.b_unpin.setEnabled(self.i in self.pins)

    def _trim_mark(self, pm):
        """Đồ hoạ trên khung xem: ảnh bị chặn phủ tối + chữ; ảnh đúng mốc đầu / cuối có nhãn ⟦ ĐẦU / CUỐI ⟧."""
        a, b, i = self.ta, self.tb, self.i
        if not self.trim() or a < i < b:
            return
        from PySide6.QtGui import QFont
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = pm.width(), pm.height()
        f = QFont()
        f.setPixelSize(max(14, H // 18))
        f.setBold(True)
        p.setFont(f)
        if i < a or i > b:
            p.fillRect(0, 0, W, H, QColor(0, 0, 0, 150))
            p.setPen(QPen(QColor(255, 90, 90, 200), max(3, W // 150)))
            p.drawLine(0, 0, W, H)
            p.drawLine(W, 0, 0, H)
            p.setPen(QColor('#ffffff'))
            p.drawText(pm.rect(), Qt.AlignCenter, '✂ ' + tr('bị chặn, không xuất'))
        else:
            txt = '⟦ ' + tr('Đầu video') if i == a else tr('Cuối video') + ' ⟧'
            p.setPen(QPen(QColor('#6fbf4a'), max(4, W // 120)))
            x = 2 if i == a else W - 2
            p.drawLine(x, 0, x, H)
            fm = p.fontMetrics()
            tw, th = fm.horizontalAdvance(txt) + 20, fm.height() + 10
            rx = 10 if i == a else W - tw - 10
            p.fillRect(rx, 10, tw, th, QColor(40, 120, 30, 220))
            p.setPen(QColor('#ffffff'))
            p.drawText(rx, 10, tw, th, Qt.AlignCenter, txt)
        p.end()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.show_frame()

    def done(self, r):
        self.timer.stop()
        super().done(r)
