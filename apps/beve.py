"""BeVe · xử lý video tự động (thuộc bộ BePro, phát triển bởi Lưu Thành Đạt). Không phải phần mềm dựng.

Thả video vào → gõ yêu cầu bằng lời ("cắt từ 0:10 đến 1:05, chống rung, xuất dọc tiktok") hoặc chọn tay
→ xem thử một khung trước / sau → Xuất. Chạy ffmpeg trên máy (engine/ffm.py, engine/beve_lenh.py).
Video xuất vào thư mục con "BeVe" cạnh video gốc; video gốc không bao giờ bị ghi đè.
Chống rung 2 lượt bằng vid.stab (dò chuyển động rồi làm mượt); máy không có vid.stab thì dùng deshake.
"""
import os
import shutil
import sys
import tempfile

import numpy as np
from PySide6.QtCore import QEvent, QSize, Qt, QThreadPool, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSlider, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from apps.khung import Canvas, fit_panel, to_qimage                  # noqa: E402
from engine import beve_khung as K, beve_lenh as L, beve_tro_ly as T, ffm   # noqa: E402
from engine.dieu_huong import VID_EXT                     # noqa: E402
from engine.i18n import tr                                # noqa: E402

DENOISE = ['Tắt', 'Nhẹ', 'Vừa', 'Mạnh (chậm)']
STAB = ['Tắt', 'Vừa', 'Mạnh']
SPEEDS = [0.25, 0.5, 1.0, 1.5, 2.0, 4.0, 8.0]
ROT = [0, 90, 180, 270]


class BeVeWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        from app import Job
        self.Job = Job
        self.pool = QThreadPool.globalInstance()
        self.setWindowTitle(tr('BeVe · xử lý video tự động · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        self.setAcceptDrops(True)
        self.files, self.info, self.cur = [], {}, -1
        self._cancel = False
        self._busy = False
        self._frame = None
        self._gen = 0
        self._ptimer = QTimer(self, singleShot=True, interval=350)
        self._ptimer.timeout.connect(self.preview)

        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(8, 8, 8, 8)
        h.setSpacing(8)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setIconSize(QSize(120, 68))
        self.list.setFixedWidth(330)
        from engine import theme
        self.list.setStyleSheet(f'QListWidget::item:selected {{ background: {theme.color("BeVe", 1)}; color: #111; }}')
        self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self.select)
        left.addWidget(self.list, 1)
        r = QHBoxLayout()
        for text, fn in (('⌂', self.toggle_welcome), ('＋ Video', self.open_files), ('Mở thư mục', self.open_folder),
                         ('Bỏ hết', self.clear)):
            b = QPushButton(tr(text))
            b.clicked.connect(fn)
            r.addWidget(b)
        left.addLayout(r)
        h.addLayout(left)

        self.center = QStackedWidget()
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(0, 0, 0, 0)
        self.canvas = Canvas()
        mv.addWidget(self.canvas, 1)
        tl = QHBoxLayout()
        self.tlab = QLabel('0:00')
        self.tslider = QSlider(Qt.Horizontal)
        self.tslider.setRange(0, 1000)
        self.tslider.setValue(100)
        self.tslider.valueChanged.connect(lambda _: self._ptimer.start())
        tl.addWidget(QLabel(tr('Khung xem thử')))
        tl.addWidget(self.tslider, 1)
        tl.addWidget(self.tlab)
        mv.addLayout(tl)
        bar = QHBoxLayout()
        self.b_orig = QPushButton(tr('Giữ để xem gốc'))
        self.b_orig.pressed.connect(lambda: self._show(True))
        self.b_orig.released.connect(lambda: self._show(False))
        b_play = QPushButton(tr('▶ Phát video gốc'))
        b_play.clicked.connect(self.play)
        self.status = QLabel('')
        self.status.setObjectName('hint')
        self.status.setWordWrap(True)
        for w in (self.b_orig, b_play):
            bar.addWidget(w)
        bar.addWidget(self.status, 1)
        mv.addLayout(bar)
        pr = QHBoxLayout()
        self.prog = QProgressBar()
        self.prog.setRange(0, 1000)
        self.prog.setTextVisible(False)
        self.prog.setFixedHeight(10)
        self.b_cancel = QPushButton(tr('Dừng'))
        self.b_cancel.clicked.connect(self.cancel)
        self.b_cancel.setEnabled(False)
        pr.addWidget(self.prog, 1)
        pr.addWidget(self.b_cancel)
        mv.addLayout(pr)
        from apps.tien_trinh import BusyBar
        from engine import theme as _th
        self.busy = BusyBar(_th.color('BeVe', 1))
        mv.addWidget(self.busy)
        from apps.welcome import Welcome
        self.welcome = Welcome('BeVe', [('＋ Mở video', self.open_files, True), ('Mở thư mục video', self.open_folder, False)])
        self.center.addWidget(self.welcome)
        self.center.addWidget(mid)
        self.mid = mid
        h.addWidget(self.center, 1)

        panel = QWidget()
        panel.setObjectName('side')
        v = QVBoxLayout(panel)
        v.setContentsMargins(12, 10, 12, 10)

        def sec(t):
            lab = QLabel(tr(t))
            lab.setStyleSheet('font-weight:700;font-size:12.5pt;margin-top:10px')
            v.addWidget(lab)
        sec('Trò chuyện với BeVe')
        self.chat = QTextBrowser()
        self.chat.setOpenLinks(False)
        self.chat.anchorClicked.connect(self._link)
        self.chat.setMinimumHeight(230)
        v.addWidget(self.chat)
        self.req = QPlainTextEdit()
        self.req.setPlaceholderText(tr('Nói BeVe cần làm gì, ví dụ: ghép 6 video này thành 1, chuyển cảnh mờ, rồi xuất dọc tiktok'))
        self.req.setFixedHeight(70)
        self.req.installEventFilter(self)
        v.addWidget(self.req)
        rr = QHBoxLayout()
        self.b_send = QPushButton(tr('Gửi ➤'))
        self.b_send.setObjectName('accent')
        self.b_send.setToolTip(tr('Enter để gửi, Shift+Enter để xuống dòng. BeVe đọc hiểu rồi tự làm.'))
        self.b_send.clicked.connect(self.send)
        self.got = QLabel('')
        self.got.setWordWrap(True)
        self.got.setObjectName('hint')
        rr.addWidget(self.got, 1)
        rr.addWidget(self.b_send)
        v.addLayout(rr)
        self._say('BeVe', tr('Chào bạn! Thả video vào rồi nói mình cần gì: ghép nhiều video thành 1, cắt đoạn, chống rung, '
                             'giảm nhiễu, xuất dọc TikTok, tắt tiếng, lấy tiếng MP3... Mình đọc hiểu rồi tự làm.'))
        self._engine_note()

        sec('Chỉnh tay')

        def combo(label, items, tip=''):
            v.addWidget(QLabel(tr(label)))
            c = QComboBox()
            for it in items:
                c.addItem(tr(it))
            if tip:
                c.setToolTip(tr(tip))
            c.currentIndexChanged.connect(lambda _: self._ptimer.start())
            v.addWidget(c)
            return c
        self.c_fmt = combo('Định dạng xuất', [n for _, n, _ in L.FORMATS])
        self.c_size = combo('Cỡ khung', [n for _, n in L.SIZES], 'Dọc / vuông: cắt giữa khung rồi đưa về cỡ chuẩn.')
        self.c_den = combo('Giảm nhiễu', DENOISE, 'Giảm hạt nhiễu khi quay thiếu sáng.')
        self.c_stab = combo('Chống rung', STAB, 'Dò chuyển động cả video rồi làm mượt; mép được phóng nhẹ cho kín khung.')
        self.c_speed = combo('Tốc độ', [f'×{s:g}' for s in SPEEDS])
        self.c_speed.setCurrentIndex(SPEEDS.index(1.0))
        self.c_rot = combo('Xoay', ['Không xoay', 'Xoay phải 90°', 'Xoay 180°', 'Xoay trái 90°'])
        cut = QHBoxLayout()
        cut.addWidget(QLabel(tr('Cắt từ')))
        self.e_from = QPlainTextEdit()
        self.e_to = QPlainTextEdit()
        for e, ph in ((self.e_from, '0:00'), (self.e_to, tr('hết'))):
            e.setFixedHeight(36)
            e.setPlaceholderText(ph)
            e.setTabChangesFocus(True)
        cut.addWidget(self.e_from)
        cut.addWidget(QLabel(tr('đến')))
        cut.addWidget(self.e_to)
        v.addLayout(cut)
        self.k_mute = QCheckBox(tr('Tắt tiếng'))
        self.k_loud = QCheckBox(tr('Chuẩn âm lượng -14 LUFS'))
        for k in (self.k_mute, self.k_loud):
            v.addWidget(k)
        sec('Làm đẹp người')
        self.sl = {}
        for key, label, tip in (('skin', 'Làm mịn da', 'AI tìm khuôn mặt từng khung, làm mịn da mặt và cổ, giữ lại vân da.'),
                                ('skin_light', 'Sáng da', 'Làm sáng vùng da mặt và cổ.'),
                                ('legs', 'Kéo dài chân', 'AI dò dáng người, kéo dài đoạn hông xuống bàn chân. '
                                                         'Giữ nguyên khung hình: chỉ co bớt khoảng trống trên đầu và dưới chân.')):
            row = QHBoxLayout()
            lab = QLabel(tr(label))
            lab.setToolTip(tr(tip))
            val = QLabel('0')
            val.setFixedWidth(30)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, 100)
            sl.setToolTip(tr(tip))
            sl.valueChanged.connect(lambda x, v=val: (v.setText(str(x)), self._ptimer.start()))
            row.addWidget(lab)
            row.addWidget(sl, 1)
            row.addWidget(val)
            v.addLayout(row)
            self.sl[key] = sl
        self.beauty_note = QLabel(tr('Mịn da và kéo chân xử lý từng khung nên xuất lâu hơn (khoảng 3-6 khung / giây với video Full HD).'))
        self.beauty_note.setWordWrap(True)
        self.beauty_note.setObjectName('hint')
        v.addWidget(self.beauty_note)
        self._extra = {'bright': 0, 'sat': 0, 'fps': 0, 'small': False}
        sec('Xuất')
        self.b_one = QPushButton(tr('Xuất video này'))
        self.b_one.clicked.connect(lambda: self.export(False))
        self.b_all = QPushButton(tr('Xuất tất cả'))
        self.b_all.setObjectName('accent')
        self.b_all.clicked.connect(lambda: self.export(True))
        v.addWidget(self.b_one)
        v.addWidget(self.b_all)
        if not ffm.available():
            lab = QLabel(tr('Không tìm thấy ffmpeg. Đặt ffmpeg.exe vào thư mục "ffmpeg" cạnh phần mềm.'))
            lab.setWordWrap(True)
            lab.setStyleSheet('color:#ff8080')
            v.addWidget(lab)
        v.addStretch(1)
        sc = QScrollArea()
        sc.setWidget(panel)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setFixedWidth(370)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        fit_panel(panel)
        h.addWidget(sc)
        self.setCentralWidget(root)
        self._stab_ok = None

    # ---------- danh sách ----------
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

    def open_files(self):
        exts = ' '.join('*' + e for e in sorted(VID_EXT))
        fs, _ = QFileDialog.getOpenFileNames(self, tr('Chọn video'), '', tr('Video') + f' ({exts} {exts.upper()})')
        if fs:
            self.add_paths(fs)

    def open_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục video'))
        if d:
            self.add_paths([d])

    def clear(self):
        if self._busy:
            return
        self.files, self.info, self.cur = [], {}, -1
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
        new = [p for p in new if os.path.isfile(p) and os.path.splitext(p)[1].lower() in VID_EXT and p not in self.files]
        if not new:
            self.status.setText(tr('Không có video nào đọc được ở đây.'))
            return
        start = len(self.files)
        for p in new:
            self.files.append(p)
            it = QListWidgetItem(os.path.basename(p))
            it.setToolTip(p)
            self.list.addItem(it)
        self.center.setCurrentWidget(self.mid)
        if self.cur < 0:
            self.list.setCurrentRow(start)

        def work(sig, items):
            out = {}
            for i, p in items:
                inf = ffm.probe(p)
                th = None
                if inf:
                    try:
                        th = ffm.frame(p, min(inf['duration'] * 0.1, 3), width=240)
                    except Exception:
                        pass
                out[i] = (p, inf, th)
                sig.progress.emit(i, '')
                self._tmp_info = out
            return out
        self._vn = getattr(self, '_vn', [0, 0])
        self._vn[1] += len(new)
        self.busy.start('info', 'Đang đọc video', self._vn[1])
        self.busy.step('info', self._vn[0])
        j = self.Job(work, list(enumerate(new, start)))
        j.sig.progress.connect(self._info_ready)
        j.sig.done.connect(lambda _: self._info_end())
        j.sig.fail.connect(lambda _: self._info_end())
        self.pool.start(j)

    def _info_end(self):
        if self._vn[0] >= self._vn[1]:
            self._vn = [0, 0]
            self.busy.stop('info')

    def _info_ready(self, i, _):
        self._vn[0] += 1
        self.busy.step('info', self._vn[0])
        rec = getattr(self, '_tmp_info', {}).get(i)
        if not rec:
            return
        p, inf, th = rec
        self.info[p] = inf
        it = self.list.item(i)
        if it is None:
            return
        if inf:
            mb = inf['size'] / 1e6
            it.setText(f'{os.path.basename(p)}\n{inf["width"]}×{inf["height"]} · {inf["fps"]:.0f} fps · '
                       f'{L.fmt_t(inf["duration"])} · {mb:.0f} MB')
        else:
            it.setText(os.path.basename(p) + '\n' + tr('không đọc được'))
        if th is not None:
            it.setIcon(QIcon(QPixmap.fromImage(to_qimage(th.astype(np.float32) / 255))))
        if i == self.cur:
            self._ptimer.start()

    def select(self, row):
        if 0 <= row < len(self.files):
            self.cur = row
            self._ptimer.start()

    def cur_path(self):
        return self.files[self.cur] if 0 <= self.cur < len(self.files) else None

    def play(self):
        p = self.cur_path()
        if p:
            from engine.he_may import open_path
            open_path(p)

    # ---------- thông số ----------
    def _t(self, e):
        t = e.toPlainText().strip()
        if not t:
            return None
        try:
            return L.tsec(L.plain(t))
        except Exception:
            return None

    def params(self):
        p = dict(L.DEFAULT)
        p['fmt'] = L.FORMATS[self.c_fmt.currentIndex()][0]
        p['size'] = L.SIZES[self.c_size.currentIndex()][0]
        p['denoise'] = self.c_den.currentIndex()
        p['stab'] = self.c_stab.currentIndex()
        p['speed'] = SPEEDS[self.c_speed.currentIndex()]
        p['rotate'] = ROT[self.c_rot.currentIndex()]
        p['start'], p['end'] = self._t(self.e_from), self._t(self.e_to)
        p['mute'], p['loud'] = self.k_mute.isChecked(), self.k_loud.isChecked()
        for k, sl in self.sl.items():
            p[k] = sl.value()
        p.update(self._extra)
        return p

    # ---------- trò chuyện ----------
    def eventFilter(self, obj, e):
        if obj is self.req and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and not e.modifiers() & Qt.ShiftModifier:
            self.send()
            return True
        return super().eventFilter(obj, e)

    def _say(self, who, html):
        me = who != 'BeVe'
        from engine import theme
        col = '#9fd3ff' if me else theme.color('BeVe', 1)
        name = tr('Bạn') if me else 'BeVe'
        self.chat.append(f'<p style="margin:6px 0"><b style="color:{col}">{name}:</b> {html}</p>')
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def _engine_note(self):
        def work(sig):
            m = T.model()
            if m:
                T.warm()
            return m
        j = self.Job(work)
        j.sig.done.connect(lambda m: self.got.setText(
            (tr('Đọc hiểu bằng AI trên máy') + f' ({m})') if m else
            tr('Đang hiểu theo từ khoá. Cài Ollama + mô hình qwen2.5 để BeVe hiểu câu nói tự do.')))
        self.pool.start(j)

    def _link(self, url):
        from engine.he_may import reveal
        reveal(url.toLocalFile())

    def send(self):
        text = self.req.toPlainText().strip()
        if not text:
            return
        if self._busy:
            self._say('BeVe', tr('Mình đang làm việc trước, bạn đợi xong hoặc bấm Dừng nhé.'))
            return
        import html as _h
        self._say('me', _h.escape(text).replace('\n', '<br>'))
        self.req.clear()
        self.b_send.setEnabled(False)
        self.busy.start('ai', 'BeVe đang đọc yêu cầu…')
        files = [(p, self.info.get(p)) for p in self.files]

        def work(sig, text, files, cur):
            return T.understand(text, files, cur)
        j = self.Job(work, text, files, self.cur)
        j.sig.done.connect(self._understood)
        j.sig.fail.connect(lambda m: (self.busy.stop('ai'), self.b_send.setEnabled(True),
                                      self._say('BeVe', tr('Lỗi: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _understood(self, res):
        self.busy.stop('ai')
        self.b_send.setEnabled(True)
        viec = res['viec']
        if res['tra_loi']:
            self._say('BeVe', res['tra_loi'])
        if not viec:
            if not res['tra_loi']:
                self._say('BeVe', tr('Mình chưa hiểu yêu cầu. Thử: ghép tất cả thành 1 video · cắt từ 0:10 đến 0:40 · '
                                     'chống rung · giảm nhiễu · xuất dọc tiktok · nhanh gấp 2 · tắt tiếng · lấy tiếng mp3.'))
            return
        if not self.files:
            self._say('BeVe', tr('Bạn thả video vào trước đã, rồi nhắn lại mình nhé.'))
            return
        self._say('BeVe', tr('Mình sẽ làm:') + '<br>' + '<br>'.join(T.describe(viec, tr)))
        last = next((v for v in reversed(viec) if v['loai'] == 'xu_ly'), None)
        if last:
            self._fill(last['p'], last['hieu'])
        self.run_plan(viec)

    def understand(self):
        inf = self.info.get(self.cur_path()) or {}
        p, got = L.parse(self.req.toPlainText(), inf.get('duration', 0))
        if got:
            self._fill(p, got)

    def _fill(self, p, got):
        keys = [k for k, *_ in L.FORMATS]
        if 'fmt' in p:
            self.c_fmt.setCurrentIndex(keys.index(p['fmt']))
        if 'size' in p:
            self.c_size.setCurrentIndex([k for k, _ in L.SIZES].index(p['size']))
        if 'denoise' in p:
            self.c_den.setCurrentIndex(p['denoise'])
        if 'stab' in p:
            self.c_stab.setCurrentIndex(p['stab'])
        if 'speed' in p:
            self.c_speed.setCurrentIndex(int(np.argmin([abs(np.log(s / p['speed'])) for s in SPEEDS])))
        if 'rotate' in p:
            self.c_rot.setCurrentIndex(ROT.index(p['rotate']))
        if p.get('start') is not None:
            self.e_from.setPlainText(L.fmt_t(p['start']))
        if 'end' in p:
            self.e_to.setPlainText(L.fmt_t(p['end']) if p['end'] is not None else '')
        if 'mute' in p:
            self.k_mute.setChecked(p['mute'])
        if 'loud' in p:
            self.k_loud.setChecked(p['loud'])
        for k, sl in self.sl.items():
            if k in p:
                sl.setValue(p[k])
        for k in self._extra:
            if k in p:
                self._extra[k] = p[k]
        def t(g):
            a, sep, b = g.partition(': ')
            return tr(a + sep) + tr(b) if sep else tr(g)
        self._ptimer.start()

    # ---------- xem thử ----------
    def preview(self):
        p = self.cur_path()
        inf = self.info.get(p)
        if not p or not inf:
            return
        t = inf['duration'] * self.tslider.value() / 1000
        self.tlab.setText(L.fmt_t(t))
        prm = self.params()
        vf = ','.join(L.video_filters(prm, preview=True)) or None
        self._gen += 1
        gen = self._gen

        def work(sig, p, t, vf, gen, prm):
            a = ffm.frame(p, t, None, 1280)
            b = ffm.frame(p, t, vf, 1280) if vf else a
            miss = False
            if K.active(prm):
                legs = None
                if prm.get('legs'):
                    info = K.leg_info(b)
                    legs = (lambda _t, i=info: i) if info else None
                    miss = info is None
                b = K.Processor(prm, legs)(b, 0)
            return gen, a, b, miss
        j = self.Job(work, p, t, vf, gen, prm)
        self.busy.start('prev', 'Đang tạo khung xem trước…')
        j.sig.done.connect(self._previewed)
        j.sig.fail.connect(lambda m: (self.busy.stop('prev'),
                                      self.status.setText(tr('Không lấy được khung hình: ') + m.strip().splitlines()[-1])))
        self.pool.start(j)

    def _previewed(self, res):
        gen, a, b, miss = res
        if gen != self._gen:
            return
        self.busy.stop('prev')
        self._frame = (to_qimage(a.astype(np.float32) / 255), to_qimage(b.astype(np.float32) / 255))
        self._show(False)
        prm = self.params()
        if prm['stab']:
            self.status.setText(tr('Chống rung chỉ thấy khi xuất (cần dò cả video).'))
        elif miss:
            self.status.setText(tr('Khung này không thấy người đứng đủ cả chân nên chưa kéo được. Thử kéo thanh Khung xem thử sang chỗ khác.'))

    def _show(self, orig):
        if self._frame:
            self.canvas.set_image(self._frame[0 if orig else 1])

    # ---------- xuất ----------
    def cancel(self):
        self._cancel = True

    def export(self, all_files):
        if self._busy or not self.files or not ffm.available():
            return
        items = list(self.files) if all_files else [self.cur_path()]
        p = self.params()
        if p['end'] is not None and p['start'] is not None and p['end'] <= p['start']:
            self.status.setText(tr('Điểm cắt cuối phải sau điểm đầu.'))
            return
        self._busy, self._cancel = True, False
        self.b_one.setEnabled(False)
        self.b_all.setEnabled(False)
        self.b_cancel.setEnabled(True)
        if self._stab_ok is None:
            self._stab_ok = ffm.has_filter('vidstabdetect')

        def work(sig, items, p, stab_ok):
            done, fails = [], []
            for k, src in enumerate(items):
                if self._cancel:
                    break
                try:
                    dst = self._process(src, p, stab_ok, lambda x, t: sig.progress.emit(
                        int((k + x) / len(items) * 1000), f'{k + 1}/{len(items)} · {os.path.basename(src)}' + t))
                    if dst:
                        done.append(dst)
                except Exception as e:
                    fails.append(f'{os.path.basename(src)}: {str(e).strip().splitlines()[-1] if str(e).strip() else "lỗi"}')
            return done, fails
        j = self.Job(work, items, p, self._stab_ok)
        j.sig.progress.connect(lambda x, s: (self.prog.setValue(x), self.status.setText(tr('Đang xuất ') + s)))
        j.sig.done.connect(self._exported)
        j.sig.fail.connect(lambda m: self._exported(([], [m.strip().splitlines()[-1]])))
        self.pool.start(j)

    def _process(self, src, p, stab_ok, prog_cb, dst=None):
        """Xử lý một video theo thông số p. prog_cb(0..1, chữ bước). Trả đường dẫn file ra (None nếu dừng)."""
        inf = ffm.probe(src)
        if not inf:
            raise RuntimeError(tr('không đọc được'))
        if p['fmt'] == 'mp3' and not inf['audio']:
            raise RuntimeError(tr('video không có tiếng'))
        dur = L.out_duration(p, inf['duration'])
        dst = dst or L.out_path(src, p['fmt'])
        tmp = tempfile.mkdtemp(prefix='beve_')
        stab_file = None
        do_stab = bool(p['stab'] and stab_ok and p['fmt'] != 'mp3')
        beauty = K.active(p) and p['fmt'] != 'mp3'
        do_legs = beauty and p.get('legs')
        steps = ([('stab', 1.0)] if do_stab else []) + ([('legs', 0.4)] if do_legs else []) + \
            [('main', 4.0 if beauty else 1.0)]
        wsum = sum(w for _, w in steps)
        names = {'stab': tr(' · dò rung'), 'legs': tr(' · dò dáng người'), 'main': ''}

        def prog(x, step='main'):
            before = sum(w for n_, w in steps[:[n_ for n_, _ in steps].index(step)])
            prog_cb((before + x * dict(steps)[step]) / wsum, names[step])
        try:
            if do_stab:
                vf = L.video_filters(dict(p, stab=0, denoise=0), part='pre')
                sh = 10 if p['stab'] == 2 else 6
                vf.append(f'vidstabdetect=shakiness={sh}:accuracy=12:result=beve.trf')
                cmd = [ffm.ffmpeg(), '-y']
                if p.get('start'):
                    cmd += ['-ss', f'{p["start"]:.3f}']
                if p.get('end') is not None:
                    cmd += ['-to', f'{p["end"]:.3f}']
                cmd += ['-i', src, '-vf', ','.join(vf), '-an', '-f', 'null', '-']
                code, err = ffm.run(cmd, dur * p.get('speed', 1.0), lambda x: prog(x, 'stab'),
                                    lambda: self._cancel, cwd=tmp)
                if code != 0 and not self._cancel:
                    raise RuntimeError(err)
                stab_file = 'beve.trf'
            t0 = p.get('start') or 0.0
            t1 = p.get('end')
            if beauty:
                legs = None
                if do_legs:
                    pre_vf = ','.join(L.video_filters(dict(p, stab=0, denoise=0), part='pre')) or None
                    legs = K.analyse_legs(src, t0, t1 if t1 is not None else inf['duration'], pre_vf,
                                          lambda x: prog(x, 'legs'), lambda: self._cancel)
                vf_pre, post, dims = L.build_pipe(src, dst, p, inf, stab_file if stab_ok else None)
                code, err = K.run_pipe(ffm.ffmpeg(), src, dst, p, inf, vf_pre, post, dims, inf['fps'] or 30,
                                       t0, t1, lambda x: prog(x, 'main'), lambda: self._cancel, legs, cwd=tmp)
            else:
                cmd = L.build(ffm.ffmpeg(), src, dst, p, stab_file if stab_ok else None, inf['audio'])
                code, err = ffm.run(cmd, dur, lambda x: prog(x, 'main'), lambda: self._cancel, cwd=tmp)
            if self._cancel:
                if os.path.exists(dst):
                    os.remove(dst)
                return None
            if code != 0:
                raise RuntimeError(err)
            return dst
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def run_plan(self, viec):
        """Làm lần lượt các việc trợ lý đã hiểu: ghép, xử lý (cả video vừa ghép)."""
        if self._busy or not ffm.available():
            return
        self._busy, self._cancel = True, False
        self.b_one.setEnabled(False)
        self.b_all.setEnabled(False)
        self.b_cancel.setEnabled(True)
        if self._stab_ok is None:
            self._stab_ok = ffm.has_filter('vidstabdetect')
        files = list(self.files)

        def work(sig, viec, files, stab_ok):
            done, fails = [], []
            merged, tmpd = None, None
            n = len(viec)
            try:
                for si, v in enumerate(viec):
                    if self._cancel:
                        break

                    def emit(x, t, si=si):
                        sig.progress.emit(int((si + x) / n * 1000), f'{si + 1}/{n} · ' + t)
                    if v['loai'] == 'ghep':
                        paths = T.merge_order([files[i] for i in v['video']], v['thu_tu'])
                        items = [(q, ffm.probe(q)) for q in paths]
                        bad = [os.path.basename(q) for q, i in items if not i]
                        if bad:
                            fails.append(tr('không đọc được') + ': ' + ', '.join(bad))
                            items = [(q, i) for q, i in items if i]
                        if len(items) < 2:
                            continue
                        final = T.merge_path([q for q, _ in items])
                        later = any(w['loai'] == 'xu_ly' and w['video'] == 'ket_qua' for w in viec[si + 1:])
                        if later:
                            tmpd = tempfile.mkdtemp(prefix='beve_ghep_')
                            dst = os.path.join(tmpd, 'ghep.mp4')
                        else:
                            dst = final
                        venc = ffm.video_args()
                        if '-pix_fmt' not in venc:
                            venc += ['-pix_fmt', 'yuv420p']
                        cmd, total = T.merge_cmd(ffm.ffmpeg(), items, dst, v['mo'], venc)
                        code, err = ffm.run(cmd, total, lambda x: emit(x, tr('đang ghép') + f' {len(items)} video'),
                                            lambda: self._cancel)
                        if self._cancel:
                            break
                        if code != 0:
                            fails.append(tr('Ghép lỗi: ') + (err.strip().splitlines()[-1] if err.strip() else ''))
                            break
                        merged = (dst, final)
                        if not later:
                            done.append(dst)
                    else:
                        p = dict(L.DEFAULT)
                        p.update(v['p'])
                        if v['video'] == 'ket_qua':
                            if not merged:
                                continue
                            ext = L.EXT.get(p['fmt'], 'mp4')
                            jobs = [(merged[0], os.path.splitext(merged[1])[0] + '.' + ext)]
                        else:
                            jobs = [(files[i], None) for i in v['video']]
                        for k, (src, dst) in enumerate(jobs):
                            if self._cancel:
                                break
                            try:
                                out = self._process(src, p, stab_ok, lambda x, t, k=k: emit(
                                    (k + x) / len(jobs), os.path.basename(dst or src) + t), dst)
                                if out:
                                    done.append(out)
                            except Exception as e:
                                fails.append(f'{os.path.basename(src)}: '
                                             f'{str(e).strip().splitlines()[-1] if str(e).strip() else "lỗi"}')
            finally:
                if tmpd:
                    shutil.rmtree(tmpd, ignore_errors=True)
            return done, fails
        j = self.Job(work, viec, files, self._stab_ok)
        j.sig.progress.connect(lambda x, s: (self.prog.setValue(x), self.status.setText(tr('Đang làm ') + s)))
        j.sig.done.connect(self._exported)
        j.sig.fail.connect(lambda m: self._exported(([], [m.strip().splitlines()[-1]])))
        self.pool.start(j)

    def _exported(self, res):
        done, fails = res
        self._busy = False
        self.b_one.setEnabled(True)
        self.b_all.setEnabled(True)
        self.b_cancel.setEnabled(False)
        self.prog.setValue(1000 if done and not fails else 0)
        msg = []
        if done:
            msg.append(tr('Đã xuất ') + f'{len(done)} ' + tr('file vào') + f' {os.path.dirname(done[0])}')
        if self._cancel:
            msg.append(tr('Đã dừng.'))
        if fails:
            msg.append(tr('Lỗi: ') + '; '.join(fails))
        self.status.setText(' · '.join(msg))
        if done or fails or self._cancel:
            from PySide6.QtCore import QUrl
            links = ''.join(f'<br>• <a href="{QUrl.fromLocalFile(d).toString()}">{os.path.basename(d)}</a>' for d in done)
            parts = ([tr('Xong rồi! Bấm tên file để mở thư mục chứa nó:') + links] if done else []) + \
                ([tr('Đã dừng.')] if self._cancel else []) + ([tr('Lỗi: ') + '; '.join(fails)] if fails else [])
            self._say('BeVe', '<br>'.join(parts))

    def closeEvent(self, e):
        self._cancel = True
        super().closeEvent(e)


def main():
    from PySide6.QtWidgets import QApplication
    import app
    qa = QApplication(sys.argv)
    app.style(qa, 'BeVe')
    w = BeVeWindow()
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
