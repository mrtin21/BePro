"""Thanh tiến trình dùng chung cho các phần mềm bộ BePro: báo đang nạp ảnh, đang xử lý… để người dùng biết máy không treo.

Nhiều việc chạy cùng lúc (nạp hình nhỏ + đọc ảnh + xem trước) được gộp: hiện việc mới nhất, có số đếm thì chạy theo phần trăm,
không có số thì chạy qua lại liên tục.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QSizePolicy, QWidget

from engine.i18n import tr


class BusyBar(QWidget):
    def __init__(self, color='#c8506e', parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(8)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.bar.setStyleSheet(f'QProgressBar {{ background:#2a2a2e; border:none; border-radius:4px; }}'
                               f'QProgressBar::chunk {{ background:{color}; border-radius:4px; }}')
        self.lab = QLabel('')
        self.lab.setStyleSheet('color:#bdbdbd;font-size:10pt')
        self.lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lab.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.addWidget(self.bar, 2)
        h.addWidget(self.lab, 3)
        self.setFixedHeight(22)
        self.jobs = {}                         # khoá -> [chữ, đã xong, tổng]
        self.order = []
        for w in (self.bar, self.lab):
            sp = w.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            w.setSizePolicy(sp)
        self._show()

    def start(self, key, text, total=0):
        self.jobs[key] = [tr(text), 0, int(total)]
        if key in self.order:
            self.order.remove(key)
        self.order.append(key)
        self._show()

    def step(self, key, done, text=None, total=None):
        j = self.jobs.get(key)
        if j is None:
            return
        j[1] = int(done)
        if text is not None:
            j[0] = tr(text)
        if total is not None:
            j[2] = int(total)
        self._show()

    def stop(self, key):
        self.jobs.pop(key, None)
        if key in self.order:
            self.order.remove(key)
        self._show()

    def busy(self):
        return bool(self.jobs)

    def _show(self):
        if not self.order:
            self.bar.hide()
            self.lab.hide()
            return
        text, done, total = self.jobs[self.order[-1]]
        if total > 0:
            self.bar.setRange(0, total)
            self.bar.setValue(min(done, total))
            if '/' not in text:
                text = f'{text} {min(done, total)}/{total}'
        else:
            self.bar.setRange(0, 0)            # chạy qua lại: chưa biết bao lâu
        more = len(self.order) - 1
        self.lab.setText(text + (f'  (+{more})' if more > 0 else ''))
        self.bar.show()
        self.lab.show()
