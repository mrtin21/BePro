"""BeWe: cửa sổ DUYỆT CÁC VIDEO trước khi dựng hàng loạt.

Bên trái: danh sách các video đã chọn, mỗi dòng một ô tích "Duyệt" (dấu ✓). Bấm vào dòng nào thì bên phải hiện
xem trước của video đó (chạy thử, bản ngang / dọc, kéo cỡ khung, giữ cỡ khung cố định); mỗi video nhớ cỡ khung riêng.
Nút: "✓ Duyệt video này", "Dựng các video đã duyệt", "Duyệt và dựng ngay". Còn video chưa tích thì hỏi lại trước khi dựng.
"""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from engine.i18n import tr

TW, TH = 112, 63          # ảnh nhỏ đầu mỗi dòng (16:9)
KEEP = 4                 # giữ sẵn xem trước của 4 video (mỗi video vài trăm MB ảnh nhỏ), video khác dò lại
AHEAD = 3                # dò ngầm trước 3 video kế tiếp: bấm tới là duyệt được ngay


class DuyetVideo(QDialog):
    def __init__(self, parent, items, plan_job, opts):
        """items: [(chỉ số video, danh sách ảnh, chữ HTML của dòng)].
        plan_job(files, done(res), fail(msg)): dò mắt chạy nền ở phần mềm chính, res = (eye, lost, small, z, B).
        opts: lock, per_sec, want_h, want_v, zoom_pct, zoom_auto, fixed."""
        super().__init__(parent)
        self.setWindowTitle(tr('Duyệt các video trước khi dựng'))
        self.items, self.plan_job, self.o = items, plan_job, opts
        self.settings = {}           # chỉ số video -> dict(zoom_pct, fixed) người dùng đã chỉnh
        self.views = {}              # chỉ số video -> khung xem trước đang giữ
        self.order = []              # thứ tự mở gần đây (bỏ bớt khi quá KEEP)
        self.pending = set()
        self.again = set()           # video cần dò lại thêm lần nữa (khách chấm thêm trong lúc đang dò)
        self.bad = set()             # video dò lỗi: không dò ngầm lại (bấm vào thì dò lại)
        self.cur = None
        self.rows = []
        self.thumbs = []             # ảnh nhỏ đầu mỗi dòng
        self.cropped = set()         # dòng đã đổi ảnh nhỏ sang khung cắt thật

        root = QVBoxLayout(self)
        sp = QSplitter(Qt.Horizontal)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 6, 0)
        t = QLabel(tr('Bấm vào một video để xem trước và chỉnh khung. Duyệt video nào thì tích ✓ video đó.'))
        t.setWordWrap(True)
        t.setObjectName('hint')
        lv.addWidget(t)
        self.lst = QListWidget()
        self.lst.setSelectionMode(QListWidget.NoSelection)
        lv.addWidget(self.lst, 1)
        row = QHBoxLayout()
        for txt, on in (('Duyệt hết', True), ('Bỏ hết', False)):
            b = QPushButton(tr(txt))
            b.clicked.connect(lambda _=False, on=on: [cb.setChecked(on) for cb, *_ in self.rows])
            row.addWidget(b)
        lv.addLayout(row)
        sp.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(6, 0, 0, 0)
        self.head = QLabel('')
        self.head.setTextFormat(Qt.RichText)
        rv.addWidget(self.head)
        self.stack = QStackedWidget()
        self.wait = QLabel(tr('Đang dò mắt…'))
        self.wait.setAlignment(Qt.AlignCenter)
        self.wait.setMinimumSize(640, 460)
        self.wait.setStyleSheet('background:#111; color:#aaa; font-size:15px')
        self.stack.addWidget(self.wait)
        rv.addWidget(self.stack, 1)
        sp.addWidget(right)
        sp.setStretchFactor(0, 0)
        sp.setStretchFactor(1, 1)
        sp.setSizes([330, 900])
        root.addWidget(sp, 1)

        bt = QHBoxLayout()
        self.lb_n = QLabel('')
        bt.addWidget(self.lb_n)
        bt.addStretch(1)
        b_cancel = QPushButton(tr('Hủy'))
        b_cancel.clicked.connect(self.reject)
        self.b_one = QPushButton('✓ ' + tr('Duyệt video này'))
        self.b_one.setToolTip(tr('Tích ✓ video đang xem rồi chuyển sang video chưa duyệt kế tiếp'))
        self.b_one.clicked.connect(self.approve_current)
        self.b_build = QPushButton(tr('Dựng các video đã duyệt'))
        self.b_build.clicked.connect(self.build)
        self.b_now = QPushButton('▶ ' + tr('Duyệt và dựng ngay'))
        self.b_now.setDefault(True)
        self.b_now.setToolTip(tr('Tích ✓ video đang xem rồi dựng ngay các video đã duyệt'))
        self.b_now.clicked.connect(lambda: (self._check(self.cur, True), self.build()))
        for b in (b_cancel, self.b_one, self.b_build, self.b_now):
            bt.addWidget(b)
        root.addLayout(bt)

        self._fill()
        self.resize(1320, 860)
        if self.items:
            self.show_item(0)
            self._prefetch()

    # ---------- danh sách bên trái ----------
    def _fill(self):
        self._css = self.parent()._row_css('%s') if hasattr(self.parent(), '_row_css') else ''
        for k, (idx, files, html) in enumerate(self.items):
            fr = QFrame()
            fr.setObjectName('blkrow')
            h = QHBoxLayout(fr)
            h.setContentsMargins(8, 6, 8, 6)
            h.setSpacing(10)
            cb = QCheckBox(tr('Duyệt'))
            cb.setCursor(Qt.PointingHandCursor)
            cb.toggled.connect(lambda _: self._count())
            th = QLabel()                             # ảnh nhỏ: biết ngay video nào là cảnh nào
            th.setFixedSize(TW, TH)
            th.setAlignment(Qt.AlignCenter)
            th.setStyleSheet('background:#111; border-radius:4px')
            th.setCursor(Qt.PointingHandCursor)
            th.mousePressEvent = lambda e, k=k: self.show_item(k)
            lab = QLabel(html)
            lab.setWordWrap(True)
            lab.setTextFormat(Qt.RichText)
            lab.setCursor(Qt.PointingHandCursor)
            lab.mousePressEvent = lambda e, k=k: self.show_item(k)
            fr.mousePressEvent = lambda e, k=k: self.show_item(k)
            h.addWidget(cb, 0, Qt.AlignTop)
            h.addWidget(th, 0, Qt.AlignTop)
            h.addWidget(lab, 1)
            it = QListWidgetItem()
            self.lst.addItem(it)
            self.lst.setItemWidget(it, fr)
            it.setSizeHint(fr.sizeHint())
            self.rows.append((cb, lab, fr))
            self.thumbs.append(th)
        self._paint()
        self._count()
        self._load_thumbs()

    # ---------- ảnh nhỏ đầu dòng ----------
    @staticmethod
    def _pix(rgb):
        a = rgb if rgb.dtype == np.uint8 else (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
        a = np.ascontiguousarray(a[..., :3])
        h, w = a.shape[:2]
        q = QImage(a.data, w, h, w * 3, QImage.Format_RGB888).copy()
        return QPixmap.fromImage(q).scaled(TW, TH, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)

    def _load_thumbs(self):
        """Đọc nền ảnh GIỮA mỗi video (ảnh nhỏ nhúng trong JPG, rất nhanh), hiện dần lên đầu từng dòng."""
        p = self.parent()
        if not hasattr(p, 'Job') or not hasattr(p, 'pool'):
            return
        from engine import imageio
        got = {}

        def work(sig, items):
            for k, f in items:
                try:
                    got[k] = imageio.load_thumb(f, 240)
                except Exception:
                    continue
                sig.progress.emit(k, '')
            return True

        def ready(k, _):
            a = got.pop(k, None)
            if a is not None and k not in self.cropped and k < len(self.thumbs):
                self.thumbs[k].setPixmap(self._pix(a))
        items = [(k, fs[len(fs) // 2]) for k, (idx, fs, html) in enumerate(self.items)]
        j = p.Job(work, items)
        j.sig.progress.connect(ready)
        p.pool.start(j)

    def _thumb_crop(self, k, v):
        """Dò mắt xong: ảnh nhỏ đổi thành đúng KHUNG CẮT của video ở ảnh giữa (con vật giữa khung)."""
        try:
            from engine import timelapse
            i = v.n // 2
            im = timelapse.cut(v.small[i], v.CH[i], TW * 2, TH * 2, None if v.B is None else v.B[i])       # khung ngang 16:9 cho vừa ô
            self.thumbs[k].setPixmap(self._pix(im))
            self.cropped.add(k)
        except Exception:
            pass

    def _paint(self):
        for k, (cb, lab, fr) in enumerate(self.rows):
            bg = '#34452c' if k == self.cur else '#262626'
            fr.setStyleSheet(self._css.replace('%s', bg, 1) if self._css else '')

    def _count(self):
        n = sum(cb.isChecked() for cb, *_ in self.rows)
        txt = tr('Đã duyệt') + f' {n}/{len(self.rows)}'
        if n:                                         # báo trước thời gian dựng các video đã duyệt (theo tốc độ máy này)
            from engine import timelapse
            nimg = sum(self._nimg(k) for k, (cb, *_) in enumerate(self.rows) if cb.isChecked())
            est = timelapse.estimate(nimg, self.o.get('nout', 2), self.o.get('interp', False)) + 2 * (n - 1)
            f = getattr(self.parent(), 'fmt_secs', None)
            txt += ' · ' + tr('ước tính dựng') + ' ' + (f(est) if f else f'{int(est)} s')
        self.lb_n.setText(txt)
        self.b_build.setText(tr('Dựng các video đã duyệt') + f' ({n})')

    def _trim(self, k):
        v = self.views.get(k)
        return v.trim() if v is not None else (self.settings.get(k) or {}).get('trim')

    def _nimg(self, k):
        t = self._trim(k)
        return t[1] - t[0] + 1 if t else len(self.items[k][1])

    def _check(self, k, on=True):
        if k is not None and 0 <= k < len(self.rows):
            self.rows[k][0].setChecked(on)

    # ---------- xem trước bên phải ----------
    def _save_cur(self):
        if self.cur is not None and self.cur in self.views:
            v = self.views[self.cur]
            self.settings[self.cur] = dict(zoom_pct=v.zoom_pct(), fixed=v.fixed(), trim=v.trim(), edge=v.edge())

    def show_item(self, k):
        if not (0 <= k < len(self.items)):
            return
        self._save_cur()
        self.cur = k
        self._paint()
        idx, files, html = self.items[k]
        self.head.setText(html)
        if k in self.views:
            self.stack.setCurrentWidget(self.views[k])
            self.views[k].setFocus()
            self._touch(k)
            self._prefetch()
            return
        self.wait.setText(tr('Đang dò mắt…') + f'\nVideo {idx + 1} · {len(files)} ' + tr('ảnh'))
        self.stack.setCurrentWidget(self.wait)
        if k in self.pending:
            return
        self.bad.discard(k)
        self.pending.add(k)                           # video chưa dò: dò ngay (song song với video đang dò ngầm)
        self.plan_job(files, lambda res, k=k: self._planned(k, res), lambda m, k=k: self._failed(k, m))

    def _window(self):
        """Video đang xem và AHEAD video kế tiếp (theo thứ tự danh sách: video nét trước)."""
        n = len(self.items)
        c = self.cur or 0
        return [(c + j) % n for j in range(min(n, AHEAD + 1))]

    def _prefetch(self):
        """Dò mắt ngầm từng video một (không tranh máy với video đang xem): video kế tiếp chưa có xem trước."""
        if not self.isVisible() and self.views:
            return
        if self.pending:
            return
        for k in self._window():
            if k not in self.views and k not in self.pending and k not in self.bad:
                self.pending.add(k)
                self.plan_job(self.items[k][1], lambda res, k=k: self._planned(k, res),
                              lambda m, k=k: self._failed(k, m))
                return

    def _failed(self, k, m):
        self.pending.discard(k)
        self.bad.add(k)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(50, self._prefetch)
        msg = tr('Xem trước lỗi: ') + str(m).strip().splitlines()[-1]
        if self.cur == k:
            self.wait.setText(msg)
        v = self.views.get(k)                         # dò lại hỏng: báo ngay trên khung đang xem, không im lặng
        if v is not None and hasattr(v, 'lb_pins'):
            v.lb_pins.setText('⚠ ' + msg)
            v.b_redo.setEnabled(True)

    def _planned(self, k, res):
        from apps.xem_truoc import XemTruoc
        self.pending.discard(k)
        if not self.isVisible():
            return
        eye, lost, small, z, B, src_w = res
        o = self.o
        sug = int(round(z * 100)) if z else None
        st = self.settings.get(k)
        if st:
            zp, fx = st['zoom_pct'], st['fixed']
        else:
            zp = sug if (sug and o['zoom_auto']) else o['zoom_pct']
            fx = o['fixed']
        files = self.items[k][1]
        anc = getattr(self.parent(), 'anchors', None)
        pins = {i: tuple(anc[f]) for i, f in enumerate(files) if anc and f in anc}
        v = XemTruoc(self, small, eye, lost, B, o['lock'], zp, sug, fx, o['per_sec'], o['want_h'], o['want_v'],
                     embedded=True, src_w=src_w, pins=pins,
                     on_pick=(lambda i, x, y, k=k: self._pick(k, i, x, y)) if anc is not None else None,
                     on_redo=lambda k=k: self.redo(k), trim=(st or {}).get('trim'), on_trim=self._count,
                     edge=(st or {}).get('edge', True))
        old = self.views.pop(k, None)                 # dò lại: thay khung xem trước cũ
        if old is not None:
            v.pos.setValue(old.i)
            v.r_v.setChecked(old.r_v.isChecked())
            v.k_full.setChecked(old.k_full.isChecked())     # đang sửa điểm mắt thì vẫn ở chế độ sửa, xem cả ảnh gốc
            if hasattr(old, 'k_pick') and hasattr(v, 'k_pick'):
                v.k_pick.setChecked(old.k_pick.isChecked())
            self.stack.removeWidget(old)
            old.deleteLater()
        self.views[k] = v
        self.stack.addWidget(v)
        self._thumb_crop(k, v)
        self._touch(k)
        if self.cur == k:
            self.stack.setCurrentWidget(v)
            v.setFocus()                              # phím ← → sang ảnh trước / sau ngay
        from PySide6.QtCore import QTimer
        if k in self.again:
            self.again.discard(k)
            QTimer.singleShot(50, lambda k=k: self.redo(k))
            return
        QTimer.singleShot(50, self._prefetch)         # xong video này thì dò ngầm video kế tiếp

    # ---------- sửa điểm mắt (máy bám nhầm bóng dưới nước, con khác…) ----------
    def _pick(self, k, i, x, y):
        """Ghi điểm mắt khách chấm vào phần mềm chính (dùng chung cho Dò thử, dựng video, lần mở sau)."""
        p = self.parent()
        f = self.items[k][1][i]
        if x is None:
            p.anchors.pop(f, None)
        else:
            p.anchors[f] = (float(x), float(y))
        if hasattr(p, 'save_history'):
            p.save_history()
        if hasattr(p, '_mark'):
            p._mark()

    def redo(self, k):
        """Dò lại video k theo các điểm đã chấm; cỡ khung khách đã chỉnh vẫn giữ."""
        if k in self.pending:                         # đang dò dở: dò xong thì dò lại lần nữa theo điểm mới nhất
            self.again.add(k)
            return
        v = self.views.get(k)
        if v is not None:
            self.settings[k] = dict(zoom_pct=v.zoom_pct(), fixed=v.fixed(), trim=v.trim(), edge=v.edge())
            v.b_redo.setEnabled(False)
            v.lb_pins.setText(tr('Đang dò lại theo điểm mắt đã chấm…'))
        self.pending.add(k)
        self.plan_job(self.items[k][1], lambda res, k=k: self._planned(k, res), lambda m, k=k: self._failed(k, m))

    def _touch(self, k):
        if k in self.order:
            self.order.remove(k)
        self.order.append(k)
        keep = set(self._window())
        while len(self.order) > KEEP:                 # bỏ bớt xem trước cũ cho nhẹ RAM (cỡ khung đã nhớ riêng)
            far = [x for x in self.order if x not in keep]
            if not far:
                break
            old = far[0]
            self.order.remove(old)
            v = self.views.pop(old, None)
            if v is not None:
                self.settings[old] = dict(zoom_pct=v.zoom_pct(), fixed=v.fixed(), trim=v.trim(), edge=v.edge())
                self.stack.removeWidget(v)
                v.deleteLater()

    # ---------- nút ----------
    def approve_current(self):
        self._check(self.cur, True)
        n = len(self.rows)
        for j in list(range(self.cur + 1, n)) + list(range(0, self.cur)):
            if not self.rows[j][0].isChecked():
                self.show_item(j)
                return

    def build(self):
        ok = [k for k, (cb, *_) in enumerate(self.rows) if cb.isChecked()]
        if not ok:
            QMessageBox.information(self, 'BeWe', tr('Chưa duyệt video nào: tích ✓ vào video muốn dựng.'))
            return
        left = len(self.rows) - len(ok)
        if left:
            m = QMessageBox(self)
            m.setWindowTitle('BeWe')
            m.setIcon(QMessageBox.Question)
            m.setText(tr('Còn ') + f'{left} ' + tr('video chưa duyệt (chưa tích ✓).') + '\n' +
                      tr('Bạn có muốn dựng ngay') + f' {len(ok)} ' + tr('video đã duyệt không?'))
            b_yes = m.addButton(tr('Dựng ngay'), QMessageBox.AcceptRole)
            m.addButton(tr('Duyệt tiếp'), QMessageBox.RejectRole)
            m.exec()
            if m.clickedButton() is not b_yes:
                return
        self._save_cur()
        self.accept()

    def done(self, r):
        for v in self.views.values():
            v.timer.stop()
        super().done(r)

    def result_plans(self):
        """{chỉ số video: dict(zoom, fixed, trim, edge)} của các video đã tích; video chưa mở xem trước dùng cỡ mặc định.
        trim: (ảnh đầu, ảnh cuối) theo thứ tự tên ảnh, None = cả chuỗi."""
        o = self.o
        out = {}
        for k, (cb, *_) in enumerate(self.rows):
            if not cb.isChecked():
                continue
            idx = self.items[k][0]
            st = self.settings.get(k)
            if st:
                out[idx] = dict(zoom=st['zoom_pct'] / 100 if o['lock'] else None, fixed=st['fixed'], trim=st.get('trim'),
                                edge=st.get('edge', True))
            else:
                out[idx] = dict(zoom=None if o['zoom_auto'] else o['zoom_pct'] / 100, fixed=o['fixed'])
        return out
