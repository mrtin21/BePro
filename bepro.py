"""BePro · bộ phần mềm ảnh và video AI chạy trên máy, phát triển bởi Lưu Thành Đạt.

Mở lên là trang chủ hỏi "Hôm nay bạn muốn làm gì?":
  - bấm một việc -> sang đúng phần mềm con;
  - hoặc thả một thư mục (ảnh / video) vào -> BePro tự đoán việc (engine/dieu_huong.py), mở phần mềm con
    và nạp sẵn file; đoán sai thì đổi app ngay trên thanh báo.
Thả thư mục lên biểu tượng BePro ngoài màn hình nền cũng được (đường dẫn đi vào sys.argv).
Mỗi phần mềm con chỉ nạp khi dùng lần đầu cho nhẹ máy.
  BeSe  sửa ảnh chân dung          BeMe  maket bộ ảnh dự thi
  BeWe  ảnh động vật hoang dã       BeLe  ảnh phong cảnh
  BeVe  video
"""
import os
import sys

from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP_DIR)
from engine.i18n import tr          # noqa: E402

ASSETS = os.path.join(APP_DIR, 'assets')
PLUM = '#d4567e'

# (tên, mô tả ngắn, màu chữ, câu hỏi việc trên trang chủ)
APPS = [
    ('BeSe', 'Sửa ảnh chân dung', '#ff8fbf', 'Sửa ảnh chân dung, cưới, kỷ yếu, sự kiện'),
    ('BeMe', 'Maket ảnh dự thi', '#ffb060', 'Dàn maket bộ ảnh dự thi'),
    ('BeWe', 'Động vật hoang dã', '#8fd46f', 'Ảnh chim, thú: khử nhiễu, timelapse khoá mắt'),
    ('BeLe', 'Ảnh phong cảnh', '#6fd2e8', 'Ảnh phong cảnh: trời, cứu sáng, khử nhiễu, ghép HDR, xoá vật thừa'),
    ('BeVe', 'Video', '#a99cff', 'Video: chống rung, mịn da, kéo chân, giảm nhiễu, đổi định dạng'),
]
META = {a[0]: a for a in APPS}


class DropZone(QFrame):
    """Ô lớn để thả thư mục; bấm vào để chọn thư mục."""

    def __init__(self, on_paths):
        super().__init__()
        self.on_paths = on_paths
        self.setObjectName('drop')
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self._style(False)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 22)
        a = QLabel(tr('Thả thư mục ảnh hoặc video vào đây'))
        a.setAlignment(Qt.AlignCenter)
        a.setStyleSheet('color:#ffffff;font-size:17pt;font-weight:700;background:transparent;border:none')
        b = QLabel(tr('BePro tự xem bên trong có gì rồi mở đúng phần mềm: ảnh người → BeSe, video → BeVe, '
                      'chim thú → BeWe, phong cảnh → BeLe. Hoặc bấm để chọn thư mục.'))
        b.setWordWrap(True)
        b.setAlignment(Qt.AlignCenter)
        b.setStyleSheet('color:#c9c9c9;font-size:11.5pt;background:transparent;border:none')
        self.status = QLabel('')
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setStyleSheet(f'color:{PLUM};font-size:12pt;font-weight:600;background:transparent;border:none')
        for w in (a, b, self.status):
            v.addWidget(w)

    def _style(self, hot):
        self.setStyleSheet('QFrame#drop { background: %s; border: 2px dashed %s; border-radius: 18px; }'
                           % ('#3a2030' if hot else '#262229', '#f2a6bf' if hot else PLUM))

    def mousePressEvent(self, e):
        d = QFileDialog.getExistingDirectory(self, tr('Chọn thư mục ảnh / video'))
        if d:
            self.on_paths([d])

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            self._style(True)
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._style(False)

    def dropEvent(self, e):
        self._style(False)
        self.on_paths([u.toLocalFile() for u in e.mimeData().urls()])


class Home(QScrollArea):
    """Trang chủ BePro: hỏi việc, chọn việc hoặc thả thư mục."""

    def __init__(self, shell):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName('home')
        body.setStyleSheet('QWidget#home { background: #1e1c1f; }')
        o = QVBoxLayout(body)
        o.setContentsMargins(40, 28, 40, 24)
        from engine.i18n import lang_box
        top = QHBoxLayout()
        top.addStretch(1)
        top.addWidget(lang_box())
        o.addLayout(top)
        o.addStretch(1)
        head = QHBoxLayout()
        head.addStretch(1)
        logo = QLabel()
        logo.setPixmap(QIcon(os.path.join(ASSETS, 'logo_BePro.png')).pixmap(96, 96))
        head.addWidget(logo)
        tv = QVBoxLayout()
        t = QLabel(f'<span style="font-size:32pt;font-weight:800;color:{PLUM}">BePro</span>')
        t.setTextFormat(Qt.RichText)
        q = QLabel(tr('Hôm nay bạn muốn làm gì?'))
        q.setStyleSheet('color:#f0f0f0;font-size:17pt;font-weight:600')
        by = QLabel(tr('Bộ phần mềm ảnh và video AI chạy trên máy · phát triển bởi Lưu Thành Đạt · luuthanhdat.org'))
        by.setStyleSheet('color:#8f8f8f;font-size:10.5pt')
        from apps.welcome import feedback_label
        for w in (t, q, by, feedback_label()):
            tv.addWidget(w)
        head.addSpacing(16)
        head.addLayout(tv)
        head.addStretch(1)
        o.addLayout(head)
        o.addSpacing(20)

        self.drop = DropZone(shell.route_paths)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        self.drop.setMaximumWidth(1100)
        wrap.addWidget(self.drop, 20)
        wrap.addStretch(1)
        o.addLayout(wrap)
        o.addSpacing(18)
        sub = QLabel(tr('hoặc chọn việc:'))
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet('color:#9a9a9a;font-size:11.5pt')
        o.addWidget(sub)
        o.addSpacing(6)

        grid = QGridLayout()
        grid.setSpacing(14)
        for i, (name, short, color, ask) in enumerate(APPS):
            b = QPushButton()
            b.setObjectName('task')
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(92)
            b.setIcon(QIcon(os.path.join(ASSETS, f'logo_{name}.png')))
            b.setIconSize(QSize(54, 54))
            b.setText(f'  {tr(ask)}\n  {name} · {tr(short)}')
            b.setStyleSheet('QPushButton#task { text-align:left; background:#28252a; color:#ededed; font-size:12.5pt;'
                            ' border:1px solid #3a343b; border-radius:14px; padding:12px 18px; }'
                            f'QPushButton#task:hover {{ border:2px solid {color}; background:#302b31; }}')
            b.setToolTip(f'{name} · {tr(short)}')
            b.clicked.connect(lambda _=False, n=name: shell.show_app(n))
            grid.addWidget(b, i // 2, i % 2)
        gw = QWidget()
        gw.setLayout(grid)
        gw.setMaximumWidth(1100)
        w2 = QHBoxLayout()
        w2.addStretch(1)
        w2.addWidget(gw, 20)
        w2.addStretch(1)
        o.addLayout(w2)
        o.addStretch(2)
        foot = QLabel(tr('Chạy hoàn toàn trên máy · ảnh không gửi đi đâu · ảnh gốc không bao giờ bị ghi đè'))
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet('color:#6f6f6f;font-size:10pt')
        o.addWidget(foot)
        self.setWidget(body)


class RouteBar(QFrame):
    """Thanh báo sau khi BePro tự chọn app: vì sao, và nút đổi sang app khác."""

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.setObjectName('routebar')
        self.setStyleSheet('QFrame#routebar { background:#3a2030; border-bottom:1px solid #5a2e40; }'
                           'QLabel { color:#f4dbe4; font-size:11pt; }'
                           'QPushButton { font-size:10.5pt; padding:3px 10px; border-radius:7px; }')
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 5, 10, 5)
        self.msg = QLabel('')
        from PySide6.QtWidgets import QSizePolicy
        self.msg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)     # chữ dài không kéo rộng cửa sổ
        h.addWidget(self.msg, 1)
        h.addWidget(QLabel(tr('Không đúng? Mở bằng:')))
        self.btns = {}
        for name, *_ in APPS:
            b = QPushButton(name)
            b.clicked.connect(lambda _=False, n=name: shell.open_with(n))
            h.addWidget(b)
            self.btns[name] = b
        x = QPushButton('✕')
        x.setToolTip(tr('Ẩn thanh này'))
        x.clicked.connect(self.hide)
        h.addWidget(x)
        self.hide()

    def show_for(self, app, reason):
        self.msg.setText(tr('BePro mở ') + app + ' · ' + reason)
        for n, b in self.btns.items():
            b.setVisible(n != app)
        self.show()


class BePro(QMainWindow):
    def __init__(self, start=None):
        super().__init__()
        self.setWindowTitle(tr('BePro · bộ phần mềm ảnh AI offline · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        self.resize(1680, 1000)
        self.setAcceptDrops(True)
        self.last = None                                # kết quả đoán gần nhất (để đổi app)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        rail = QWidget()
        rail.setObjectName('bepro_rail')
        rail.setFixedWidth(104)
        rail.setStyleSheet('QWidget#bepro_rail { background: #161618; border-right: 1px solid #2e2e32; }'
                           'QToolButton { color: #a0a0a0; border: none; border-radius: 12px; padding: 6px 2px; font-size: 10pt; }'
                           'QToolButton:hover { background: #26262a; color: #fff; }'
                           'QToolButton:checked { background: #3a2030; color: #fff; border-left: 3px solid #d4567e; }')
        rv = QVBoxLayout(rail)
        rv.setContentsMargins(8, 10, 8, 10)
        rv.setSpacing(6)
        self.group = QButtonGroup(self)
        self.pages, self.buttons = {}, {}

        def railbtn(name, text, tip, logo):
            b = QToolButton()
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIcon(QIcon(os.path.join(ASSETS, f'logo_{logo}.png')))
            b.setIconSize(QSize(46, 46))
            b.setText(text)
            b.setToolTip(tip)
            b.setFixedWidth(86)
            b.clicked.connect(lambda _=False, n=name: self.show_app(n))
            self.group.addButton(b)
            rv.addWidget(b, 0, Qt.AlignHCenter)
            self.buttons[name] = b
            return b
        railbtn('home', 'BePro', tr('Trang chủ BePro: chọn việc hoặc thả thư mục'), 'BePro')
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet('background:#2e2e32;margin:4px 6px')
        rv.addWidget(line)
        for name, sub, color, ask in APPS:
            railbtn(name, name, f'{name} · {tr(sub)}', name)
        rv.addStretch(1)

        right = QWidget()
        rvv = QVBoxLayout(right)
        rvv.setContentsMargins(0, 0, 0, 0)
        rvv.setSpacing(0)
        self.bar = RouteBar(self)
        rvv.addWidget(self.bar)
        self.stack = QStackedWidget()
        rvv.addWidget(self.stack, 1)
        self.home = Home(self)
        self.stack.addWidget(self.home)
        self.pages['home'] = self.home
        h.addWidget(rail)
        h.addWidget(right, 1)
        self.setCentralWidget(root)
        self.show_app(start or 'home')

    # ---------- phần mềm con ----------
    def _make(self, name):
        if name == 'BeSe':
            import app
            w = app.Main()
        elif name == 'BeMe':
            from apps.beme_dethi import BeMeWindow
            w = BeMeWindow()
        elif name == 'BeWe':
            from apps.bewe import BeWeWindow
            w = BeWeWindow()
        elif name == 'BeLe':
            from apps.bele import BeLeWindow
            w = BeLeWindow()
        else:
            from apps.beve import BeVeWindow
            w = BeVeWindow()
        w.setWindowFlags(Qt.Widget)                 # cửa sổ con nằm trong BePro
        return w

    def show_app(self, name):
        if name not in self.pages:
            self.pages[name] = self._make(name)
            self.stack.addWidget(self.pages[name])
            from engine.tips import apply_tips
            from engine import theme
            import app as _app
            theme.apply(self.pages[name], name, _app.qss_text())   # nút, thanh trượt mang màu của app
            apply_tips(self.pages[name])            # ô hướng dẫn khi rê chuột
        self.stack.setCurrentWidget(self.pages[name])
        self.buttons[name].setChecked(True)
        if name == 'home':
            self.bar.hide()
            self.setWindowTitle(tr('BePro · bộ phần mềm ảnh AI offline · phát triển bởi Lưu Thành Đạt') + ' · v' + __import__('engine.version', fromlist=['VERSION']).VERSION)
        else:
            self.setWindowTitle(f'BePro · {name} · ' + tr(META[name][1]) + ' · ' + tr('phát triển bởi Lưu Thành Đạt'))

    # ---------- tự đoán việc ----------
    def route_paths(self, paths):
        paths = [p for p in paths if p and os.path.exists(p)]
        if not paths:
            return
        from app import Job
        from engine import dieu_huong
        self.show_app('home')
        self.home.drop.status.setText(tr('BePro đang xem bên trong…'))

        def work(sig, paths):
            return dieu_huong.decide(paths, lambda i, n: sig.progress.emit(i, f'{i}/{n}'))
        j = Job(work, paths)
        j.sig.progress.connect(lambda i, s: self.home.drop.status.setText(tr('BePro đang xem ảnh ') + s))
        j.sig.done.connect(self._routed)
        j.sig.fail.connect(lambda m: self.home.drop.status.setText(tr('Không đọc được thư mục này.')))
        QThreadPool.globalInstance().start(j)

    def _routed(self, res):
        self.last = res
        if not res['app']:
            self.home.drop.status.setText(tr(res['reason']))
            return
        self.home.drop.status.setText('')
        self.open_with(res['app'], res['reason'])

    def open_with(self, name, reason=None):
        res = self.last
        if not res:
            return
        self.show_app(name)
        w = self.pages[name]
        files = res['videos'] if name == 'BeVe' else res['images']
        if name == 'BeSe':
            w.add_paths(files, replace=True, empty_msg=True)
        elif name == 'BeMe':
            w.add_paths(files[:12])
        elif files:
            w.add_paths(files)
        n = len(files)
        why = tr(reason) if reason else tr('chọn tay')
        unit = tr('video') if name == 'BeVe' else tr('ảnh')
        self.bar.show_for(name, why if why.endswith(unit) else f'{why} · {n} {unit}')

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and self.stack.currentWidget() is self.home:
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.route_paths([u.toLocalFile() for u in e.mimeData().urls()])

    def closeEvent(self, e):
        for w in self.pages.values():
            if isinstance(w, QMainWindow):
                w.close()
        super().closeEvent(e)


def main():
    import app
    qa = QApplication(sys.argv)
    app.style(qa, 'BePro')
    p = os.path.join(ASSETS, 'logo_BePro.png')
    if os.path.exists(p):
        qa.setWindowIcon(QIcon(p))
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LuuThanhDat.BePro')
    except Exception:
        pass
    args = [a for a in sys.argv[1:] if os.path.exists(a)]
    w = BePro()
    from apps.welcome import show_fit
    show_fit(w)
    if args:                                         # thả thư mục lên biểu tượng BePro
        w.route_paths(args)
    from engine.he_may import on_file_open
    on_file_open(qa, w.route_paths)                  # Mac: thả lên biểu tượng ở Dock / Mở bằng
    sys.exit(qa.exec())


if __name__ == '__main__':
    main()
