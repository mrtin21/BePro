"""BeMe · maket bộ ảnh dự thi (thuộc bộ BePro, phát triển bởi Lưu Thành Đạt).

Thả ảnh đơn vào → chọn ảnh chính, sắp thứ tự ảnh phụ → điền tiêu đề, mô tả, tác giả → BeMe tự đưa ra
phương án tối ưu (xem thêm các phương án khác bằng ◀ ▶) → xuất JPG / PDF đúng khổ in.
Ảnh của tác giả không bị cắt, không bị sửa; ảnh gốc không bao giờ bị ghi đè.
"""
import os
import sys

import numpy as np
from PIL import Image
from PySide6.QtCore import QSize, Qt, QThreadPool, QTimer
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import imageio                       # noqa: E402
from engine.i18n import tr                       # noqa: E402
from apps import maket                           # noqa: E402

PREV = 1400                                      # cạnh dài ảnh dùng để xem trước
DPI = [('300 dpi (in đẹp)', 300), ('200 dpi', 200), ('150 dpi (gửi qua mạng)', 150)]
ONLINE_SIDE = [('Cạnh dài 2000 px', 2000), ('Cạnh dài 2500 px', 2500), ('Cạnh dài 3000 px', 3000),
               ('Cạnh dài 3840 px', 3840), ('Giữ nguyên cỡ', 0)]
ONLINE_MB = [('Tối đa 1 MB', 1.0), ('Tối đa 2 MB', 2.0), ('Tối đa 3 MB', 3.0), ('Tối đa 5 MB', 5.0), ('Không giới hạn', 0)]


def _slug(s):
    import re
    import unicodedata
    t = unicodedata.normalize('NFD', s or '')
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn').replace('đ', 'd').replace('Đ', 'D')
    t = re.sub(r'[^A-Za-z0-9]+', '-', t).strip('-')
    return t[:60] or 'bo-anh'


def save_online(rgb, path, side, mb):
    """Lưu JPG sRGB cạnh dài = side (0: giữ cỡ), hạ chất lượng dần cho vừa mb (0: không giới hạn)."""
    import io
    im = _pil(rgb)
    if side and max(im.size) > side:
        k = side / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    from engine.imageio import _SRGB_BYTES
    q = 95
    while True:
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=q, subsampling=0 if q >= 85 else 2, icc_profile=_SRGB_BYTES, optimize=True)
        if not mb or buf.tell() <= mb * 1e6 * 0.98 or q <= 60:
            break
        q -= 5
    with open(path, 'wb') as fh:
        fh.write(buf.getvalue())
    return q, buf.tell()


def _pil(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))


def _qpix(im):
    im = im.convert('RGB')
    q = QImage(im.tobytes(), im.width, im.height, im.width * 3, QImage.Format_RGB888)
    return QPixmap.fromImage(q.copy())


class Preview(QLabel):
    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(280, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._pix = None

    def set(self, pix):
        self._pix = pix
        self._fit()

    def resizeEvent(self, e):
        self._fit()
        super().resizeEvent(e)

    def _fit(self):
        if self._pix is None:
            self.setPixmap(QPixmap())
            return
        self.setPixmap(self._pix.scaled(self.width() - 20, self.height() - 20, Qt.KeepAspectRatio, Qt.SmoothTransformation))


class PhotoList(QListWidget):
    """Danh sách ảnh: kéo để đổi thứ tự, thả file từ ngoài vào để thêm."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setViewMode(QListWidget.IconMode)
        self.setIconSize(QSize(150, 110))
        self.setGridSize(QSize(170, 150))
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Snap)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setAcceptDrops(True)
        self.setWordWrap(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.owner.add_paths([u.toLocalFile() for u in e.mimeData().urls()])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)
            self.owner.order_changed()


class BeMeWindow(QMainWindow):
    MAX = 12

    def __init__(self):
        super().__init__()
        from app import Job                      # dùng chung cách chạy nền với BeSe
        self.Job = Job
        self.setWindowTitle(tr('BeMe · maket bộ ảnh dự thi · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        self.resize(1500, 920)
        self.setAcceptDrops(True)
        self.pool = QThreadPool.globalInstance()
        self.photos = {}                         # đường dẫn -> dict(prev=PIL, a=tỉ lệ)
        self.main_path = None
        self.lays, self.li = [], 0

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(10, 10, 10, 10)
        h.setSpacing(10)

        # cột trái: ảnh
        left = QVBoxLayout()
        lab = QLabel(tr('Ảnh của bộ (kéo để sắp thứ tự kể chuyện)'))
        lab.setObjectName('hint')
        left.addWidget(lab)
        self.list = PhotoList(self)
        self.list.setMinimumWidth(300)
        self.list.setMaximumWidth(420)
        left.addWidget(self.list, 1)
        r = QHBoxLayout()
        b_add = QPushButton(tr('＋ Thêm ảnh'))
        b_add.clicked.connect(self.pick_files)
        self.b_main = QPushButton(tr('★ Đặt làm ảnh chính'))
        self.b_main.clicked.connect(self.set_main)
        b_del = QPushButton(tr('Bỏ ảnh'))
        b_del.clicked.connect(self.remove)
        b_home = QPushButton('⌂')
        b_home.setToolTip(tr('Trang chào'))
        b_home.clicked.connect(self.toggle_welcome)
        for b in (b_home, b_add, self.b_main, b_del):
            r.addWidget(b)
        left.addLayout(r)
        self.count = QLabel('')
        self.count.setObjectName('hint')
        left.addWidget(self.count)
        h.addLayout(left, 0)

        # giữa: trang chào (chưa có ảnh) hoặc xem trước maket
        from apps.welcome import Welcome
        self.welcome = Welcome('BeMe', [('＋ Thêm ảnh của bộ ảnh', self.pick_files, True)])
        self.center = QStackedWidget()
        self.center.addWidget(self.welcome)
        mw = QWidget()
        mid = QVBoxLayout(mw)
        mid.setContentsMargins(0, 0, 0, 0)
        self.prev = Preview()
        self.prev.setText(tr('Thả 2–12 ảnh đơn của bộ ảnh vào đây.\nBeMe tự đưa ra maket tối ưu, ảnh không bị cắt.'))
        mid.addWidget(self.prev, 1)
        nav = QHBoxLayout()
        self.b_prev = QPushButton('◀')
        self.b_prev.clicked.connect(lambda: self.step(-1))
        self.lay_lab = QLabel('')
        self.lay_lab.setAlignment(Qt.AlignCenter)
        self.lay_lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_next = QPushButton('▶')
        self.b_next.clicked.connect(lambda: self.step(1))
        nav.addWidget(self.b_prev)
        nav.addWidget(self.lay_lab, 1)
        nav.addWidget(self.b_next)
        mid.addLayout(nav)
        self.center.addWidget(mw)
        h.addWidget(self.center, 1)

        # cột phải: nội dung + khổ + xuất
        right = QVBoxLayout()
        f = QFormLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText(tr('Tên bộ ảnh'))
        self.desc = QPlainTextEdit()
        self.desc.setPlaceholderText(tr('Mô tả ngắn: bộ ảnh kể chuyện gì, chụp ở đâu, khi nào…'))
        self.desc.setMaximumHeight(170)
        self.author = QLineEdit()
        self.author.setPlaceholderText(tr('Tác giả: …'))
        self.size = QComboBox()
        self.size.addItems([tr(s[0]) for s in maket.SIZES])
        self.bg = QComboBox()
        self.bg.addItems([tr(b[0]) for b in maket.BGS])
        self.dpi = QComboBox()
        self.dpi.addItems([tr(d[0]) for d in DPI])
        self.num = QCheckBox(tr('Đánh số ảnh'))
        self.num.setChecked(True)
        f.addRow(tr('Tiêu đề'), self.title)
        f.addRow(tr('Mô tả'), self.desc)
        f.addRow(tr('Tác giả'), self.author)
        f.addRow(tr('Khổ'), self.size)
        f.addRow(tr('Nền'), self.bg)
        f.addRow(tr('Độ nét in'), self.dpi)
        f.addRow('', self.num)
        right.addLayout(f)
        self.b_jpg = QPushButton(tr('Xuất maket JPG'))
        self.b_jpg.setObjectName('accent')
        self.b_jpg.clicked.connect(lambda: self.export('jpg'))
        self.b_pdf = QPushButton(tr('Xuất PDF'))
        self.b_pdf.clicked.connect(lambda: self.export('pdf'))
        right.addWidget(self.b_jpg)
        right.addWidget(self.b_pdf)
        lab = QLabel(tr('Nộp online (ảnh đơn)'))
        lab.setStyleSheet('font-weight:700;margin-top:12px')
        right.addWidget(lab)
        on = QHBoxLayout()
        self.on_side = QComboBox()
        for n, _ in ONLINE_SIDE:
            self.on_side.addItem(tr(n))
        self.on_side.setCurrentIndex(1)
        self.on_mb = QComboBox()
        for n, _ in ONLINE_MB:
            self.on_mb.addItem(tr(n))
        self.on_mb.setCurrentIndex(1)
        on.addWidget(self.on_side, 1)
        on.addWidget(self.on_mb, 1)
        right.addLayout(on)
        self.b_online = QPushButton(tr('Xuất ảnh nộp online'))
        self.b_online.setToolTip(tr('Mỗi ảnh một file JPG sRGB: đúng cạnh dài, không quá dung lượng chọn, '
                                    'tên file theo số thứ tự + tên bộ ảnh. Giữ nguyên tỉ lệ, không cắt ảnh.'))
        self.b_online.clicked.connect(self.export_online)
        right.addWidget(self.b_online)
        right.addStretch(1)
        self.status = QLabel('')
        self.status.setWordWrap(True)
        self.status.setObjectName('hint')
        right.addWidget(self.status)
        from apps.tien_trinh import BusyBar
        from engine import theme as _th
        self.busy = BusyBar(_th.color('BeMe', 1))
        right.addWidget(self.busy)
        rw = QWidget()
        rw.setLayout(right)
        rw.setMinimumWidth(290)
        rw.setMaximumWidth(360)
        h.addWidget(rw)
        self.setCentralWidget(root)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.relayout)
        for w in (self.title, self.author):
            w.textChanged.connect(lambda *_: self.timer.start(300))
        self.desc.textChanged.connect(lambda: self.timer.start(400))
        for w in (self.size, self.bg):
            w.currentIndexChanged.connect(lambda *_: self.relayout(reset=True))
        self.num.toggled.connect(lambda *_: self.redraw())
        self.list.itemDoubleClicked.connect(lambda *_: self.set_main())
        self._update_buttons()

    def toggle_welcome(self):
        if self.center.currentWidget() is self.welcome and self.lays:
            self.center.setCurrentIndex(1)
        else:
            self.center.setCurrentWidget(self.welcome)

    # ---------- ảnh ----------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.add_paths([u.toLocalFile() for u in e.mimeData().urls()])

    def pick_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, tr('Chọn ảnh của bộ ảnh'), '', tr('Ảnh') + ' (' + ' '.join('*' + e for e in sorted(imageio.IMG_EXT)) + ')')
        self.add_paths(fs)

    def add_paths(self, paths):
        files = []
        for p in paths:
            if os.path.isdir(p):
                files += sorted(os.path.join(p, f) for f in os.listdir(p) if os.path.splitext(f)[1].lower() in imageio.IMG_EXT)
            elif os.path.splitext(p)[1].lower() in imageio.IMG_EXT:
                files.append(p)
        files = [f for f in files if f not in self.photos]
        room = self.MAX - len(self.photos)
        if len(files) > room:
            QMessageBox.information(self, 'BeMe', tr('Một bộ ảnh dự thi tối đa 12 ảnh. BeMe chỉ thêm ') + f'{max(0, room)}' + tr(' ảnh đầu.'))
            files = files[:max(0, room)]
        if not files:
            return
        self.status.setText(tr('Đang đọc ảnh…'))

        def work(sig, files):
            out, bad = [], []
            for i, p in enumerate(files):
                try:
                    rgb, _ = imageio.load(p, PREV)
                    out.append((p, _pil(rgb)))
                except Exception:
                    bad.append(os.path.basename(p))
                sig.progress.emit(i + 1, os.path.basename(p))
            return out, bad
        j = self.Job(work, files)
        self.busy.start('load', 'Đang nạp ảnh', len(files))
        j.sig.progress.connect(lambda i, n: (self.busy.step('load', i), self.status.setText(tr('Đang đọc ảnh: ') + n)))
        j.sig.done.connect(lambda r: (self.busy.stop('load'), self._loaded(r)))
        j.sig.fail.connect(lambda m: (self.busy.stop('load'), self.status.setText(tr('Không đọc được ảnh.'))))
        self.pool.start(j)

    def _loaded(self, res):
        out, bad = res
        for p, im in out:
            if p in self.photos:
                continue
            self.photos[p] = dict(prev=im, a=im.width / im.height)
            it = QListWidgetItem(os.path.basename(p))
            it.setData(Qt.UserRole, p)
            self.list.addItem(it)
        if self.main_path is None and self.list.count():
            self.main_path = self._best_main()
        self._refresh_items()
        self.status.setText(tr('Không đọc được: ') + ', '.join(bad) if bad else '')
        self.relayout(reset=True)

    def _best_main(self):
        """Chưa chọn ảnh chính: gợi ý ảnh ngang to rõ nhất (ảnh đầu tiên nếu ngang bằng nhau)."""
        paths = self.order()
        return max(paths, key=lambda p: (min(self.photos[p]['a'], 1.6), -paths.index(p)))

    def order(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def order_changed(self):
        self._refresh_items()
        self.relayout(reset=True)

    def _refresh_items(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            p = it.data(Qt.UserRole)
            pix = _qpix(self.photos[p]['prev']).scaled(150, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if p == self.main_path:                # ảnh chính: viền vàng + ngôi sao
                c = QPixmap(pix.size())
                c.fill(Qt.transparent)
                pt = QPainter(c)
                pt.drawPixmap(0, 0, pix)
                pt.setPen(QPen(QColor('#f0b040'), 6))
                pt.drawRect(3, 3, pix.width() - 6, pix.height() - 6)
                pt.end()
                pix = c
            it.setIcon(QIcon(pix))
            it.setText(('★ ' + tr('Ảnh chính') + '\n' if p == self.main_path else '') + os.path.basename(p))
        n = self.list.count()
        self.count.setText(f'{n} ' + tr('ảnh') + (' · ' + tr('bấm đúp một ảnh để chọn làm ảnh chính') if n > 1 else ''))
        self._update_buttons()

    def set_main(self):
        it = self.list.currentItem()
        if it is None:
            return
        self.main_path = it.data(Qt.UserRole)
        self._refresh_items()
        self.relayout(reset=True)

    def remove(self):
        it = self.list.currentItem()
        if it is None:
            return
        p = it.data(Qt.UserRole)
        self.list.takeItem(self.list.row(it))
        self.photos.pop(p, None)
        if p == self.main_path:
            self.main_path = self._best_main() if self.list.count() else None
        self._refresh_items()
        self.relayout(reset=True)

    # ---------- bố cục ----------
    def _seq(self):
        o = self.order()
        if not o:
            return []
        m = self.main_path if self.main_path in o else o[0]
        return [m] + [p for p in o if p != m]

    def relayout(self, reset=False):
        seq = self._seq()
        self.center.setCurrentIndex(1 if seq else 0)
        if not seq:
            self.lays = []
            self.prev.set(None)
            self.prev.setText(tr('Thả 2–12 ảnh đơn của bộ ảnh vào đây.\nBeMe tự đưa ra maket tối ưu, ảnh không bị cắt.'))
            self.lay_lab.setText('')
            self._update_buttons()
            return
        s = maket.SIZES[self.size.currentIndex()]
        has_text = bool(self.title.text().strip() or self.desc.toPlainText().strip() or self.author.text().strip())
        old = self.lays[self.li]['name'] if self.lays and not reset else None
        self.lays = maket.layouts(self.photos[seq[0]]['a'], [self.photos[p]['a'] for p in seq[1:]], (s[1], s[2]), has_text)
        self.li = 0
        if old:                                   # gõ chữ: giữ phương án đang xem
            for i, l in enumerate(self.lays):
                if l['name'] == old:
                    self.li = i
        self.redraw()

    def step(self, d):
        if self.lays:
            self.li = (self.li + d) % len(self.lays)
            self.redraw()

    def _render(self, size_px, photos):
        return maket.render(self.lays[self.li], photos, size_px, self.title.text().strip(), self.desc.toPlainText().strip(),
                            self.author.text().strip(), self.bg.currentIndex(), self.num.isChecked())

    def redraw(self):
        if not self.lays:
            return
        lay = self.lays[self.li]
        W = 1600
        H = round(W * lay['H'] / lay['W'])
        im = self._render((W, H), [self.photos[p]['prev'] for p in self._seq()])
        self.prev.set(_qpix(im))
        self.lay_lab.setText(tr('Phương án') + f' {self.li + 1}/{len(self.lays)}' + (' · ' + tr('tối ưu nhất') if self.li == 0 else '')
                             + ' · ' + ', '.join(tr(x) for x in lay['name'].split(', ')))
        self._update_buttons()

    def _update_buttons(self):
        has = bool(self.lays)
        for b in (self.b_jpg, self.b_pdf):
            b.setEnabled(has)
        self.b_prev.setEnabled(len(self.lays) > 1)
        self.b_next.setEnabled(len(self.lays) > 1)
        self.b_main.setEnabled(self.list.count() > 1)

    # ---------- xuất ----------
    def export(self, fmt):
        if not self.lays:
            return
        seq = self._seq()
        name = (self.title.text().strip() or 'bo-anh').replace('/', '-').replace('\\', '-')
        d0 = os.path.join(os.path.dirname(seq[0]), 'BeMe')
        os.makedirs(d0, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(self, tr('Lưu maket'), os.path.join(d0, f'{name}_maket.{fmt}'),
                                              'JPG (*.jpg)' if fmt == 'jpg' else 'PDF (*.pdf)')
        if not path:
            return
        if os.path.normcase(os.path.abspath(path)) in {os.path.normcase(os.path.abspath(p)) for p in seq}:
            QMessageBox.warning(self, 'BeMe', tr('Không được lưu đè lên ảnh gốc. Hãy chọn tên khác.'))
            return
        s = maket.SIZES[self.size.currentIndex()]
        dpi = DPI[self.dpi.currentIndex()][1]
        W, H = round(s[1] / 25.4 * dpi), round(s[2] / 25.4 * dpi)
        lay = self.lays[self.li]
        args = (self.title.text().strip(), self.desc.toPlainText().strip(), self.author.text().strip(),
                self.bg.currentIndex(), self.num.isChecked())
        for b in (self.b_jpg, self.b_pdf):
            b.setEnabled(False)

        def work(sig, seq, lay, args):
            k = W / lay['W']
            cells = [lay['main']] + lay['sec']
            ims = []
            for i, (p, c) in enumerate(zip(seq, cells)):
                sig.progress.emit(i, os.path.basename(p))
                need = max(c[2], c[3]) * k * 1.05     # chỉ đọc đủ độ phân giải cần cho ô (đỡ tốn RAM)
                rgb, _ = imageio.load(p, int(need) + 2)
                ims.append(_pil(rgb))
            sig.progress.emit(len(seq), tr('đang ghép maket'))
            im = maket.render(lay, ims, (W, H), *args)
            if fmt == 'jpg':
                im.save(path, quality=95, dpi=(dpi, dpi), subsampling=0)
            else:
                im.save(path, 'PDF', resolution=dpi)
            return path
        j = self.Job(work, seq, lay, args)
        self.busy.start('export', 'Đang xuất maket', len(seq) + 1)
        j.sig.progress.connect(lambda i, n: (self.busy.step('export', i), self.status.setText(tr('Đang xuất: ') + n)))
        j.sig.done.connect(lambda r: (self.busy.stop('export'), self._exported(r)))
        j.sig.fail.connect(lambda m: (self.busy.stop('export'), self.status.setText(tr('Xuất không thành công: ') + m.strip().splitlines()[-1]), self._update_buttons()))
        self.pool.start(j)

    def export_online(self):
        seq = self._seq()
        if not seq:
            return
        side = ONLINE_SIDE[self.on_side.currentIndex()][1]
        mb = ONLINE_MB[self.on_mb.currentIndex()][1]
        name = _slug(self.title.text().strip())
        d = os.path.join(os.path.dirname(seq[0]), 'BeMe', name + '_nop-online')
        os.makedirs(d, exist_ok=True)
        self.b_online.setEnabled(False)

        def work(sig, seq):
            out = []
            for i, p in enumerate(seq):
                sig.progress.emit(i, os.path.basename(p))
                rgb, _ = imageio.load(p, side + 2 if side else None)
                dst = os.path.join(d, f'{i + 1:02d}_{name}.jpg')
                q, n = save_online(rgb, dst, side, mb)
                out.append((dst, q, n))
            return out
        j = self.Job(work, seq)
        self.busy.start('online', 'Đang xuất ảnh nộp online', len(seq))
        j.sig.progress.connect(lambda i, n: (self.busy.step('online', i), self.status.setText(tr('Đang xuất: ') + n)))

        def done(out):
            self.busy.stop('online')
            self.b_online.setEnabled(True)
            big = max(n for _, _, n in out) / 1e6
            self.status.setText(tr('Đã xuất ') + f'{len(out)} ' + tr('ảnh nộp online vào') + f' {d} · ' +
                                tr('file lớn nhất') + f' {big:.1f} MB')
            if not os.environ.get('BEME_NO_OPEN'):
                from engine.he_may import open_path
                open_path(d)
        j.sig.done.connect(done)
        j.sig.fail.connect(lambda m: (self.busy.stop('online'), self.b_online.setEnabled(True),
                                      self.status.setText(tr('Xuất không thành công: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _exported(self, path):
        self._update_buttons()
        self.status.setText(tr('Đã xuất maket: ') + path)
        if not os.environ.get('BEME_NO_OPEN'):
            from engine.he_may import open_path
            open_path(os.path.dirname(path))


def main():
    import app as beSe
    qa = QApplication(sys.argv)
    beSe.style(qa, 'BeMe')
    logo = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'logo_BeMe.png')
    if os.path.exists(logo):
        qa.setWindowIcon(QIcon(logo))
    w = BeMeWindow()
    from apps.welcome import show_fit
    show_fit(w)
    if len(sys.argv) > 1:
        w.add_paths(sys.argv[1:])
    from engine.he_may import on_file_open
    on_file_open(qa, w.add_paths)
    sys.exit(qa.exec())


if __name__ == '__main__':
    main()
