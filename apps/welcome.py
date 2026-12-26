"""Trang chào mừng dùng chung cho các phần mềm của bộ BePro (BeSe, BeMe, BeWe, BeLe, BeVe).

Hiện khi chưa mở ảnh, hoặc khi bấm nút "Trang chào". Kéo thả ảnh vào trang này vẫn được (sự kiện thả đi lên cửa sổ chính).
"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from engine.i18n import tr

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets')
from engine.version import VERSION

# nội dung trang chào của từng phần mềm: (tên, câu giới thiệu, màu, tính năng, bắt đầu, mẹo)
INFO = {
    'BeSe': ('Sửa ảnh chân dung bằng AI · chạy trên máy, không cần mạng', '#ff8fbf',
             ['Một chạm ✦ BeSe: da mịn giữ lỗ chân lông, sáng mặt, mắt, màu chuẩn',
              'Đọc RAW mọi hãng máy, JPG, HEIC; khử nhiễu AI ảnh ISO cao',
              'Nắn mặt, nắn dáng, tóc, nền, cân phông studio, ánh nắng, áp màu',
              'Lọc ảnh AI: Đạt / Cân nhắc / Loại cho cả nghìn ảnh',
              'Đồng bộ thông số cho cả loạt, xuất hàng loạt'],
             ['Bấm "Mở thư mục ảnh" hoặc kéo thả ảnh vào cửa sổ',
              'Bấm ✦ BeSe (chọn mức Nhẹ / Vừa / Đậm), kéo thêm thanh nếu muốn',
              'Bấm Xuất: ảnh nằm trong thư mục con "BeSe" cạnh ảnh gốc'],
             ['Ctrl+Z để hoàn tác, giữ phím \\ để xem ảnh gốc',
              'Ảnh gốc không bao giờ bị sửa hay ghi đè',
              'Mỗi mục đều có nút ✦ Tự động riêng']),
    'BeMe': ('Maket bộ ảnh dự thi · tác giả chỉ cần thả ảnh, BeMe tự dàn trang', '#ffb060',
             ['Tự đưa ra phương án tối ưu, xem thêm 5 phương án khác',
              'Không bao giờ cắt ảnh của tác giả',
              'Ảnh chính nổi bật, ảnh phụ xếp đều, giữ thứ tự kể chuyện',
              '8 khổ in: A3, A4, 60×90 cm, vuông, 16:9…',
              'Xuất JPG / PDF đúng khổ in 300 dpi'],
             ['Bấm "Thêm ảnh" hoặc kéo thả 2–12 ảnh của bộ ảnh',
              'Bấm đúp ảnh để chọn ảnh chính, kéo để sắp thứ tự',
              'Điền tiêu đề, mô tả, tác giả rồi bấm Xuất maket'],
             ['Bấm ◀ ▶ dưới khung xem để đổi phương án',
              'Đổi khổ giấy, màu nền: maket tự dàn lại',
              'Maket lưu trong thư mục con "BeMe" cạnh ảnh']),
    'BeWe': ('Ảnh động vật hoang dã · khử nhiễu AI, timelapse khoá mắt', '#8fd46f',
             ['Khử nhiễu AI ảnh ISO cao, giữ sợi lông, lông vũ',
              'Tái tạo nét lông, mắt; làm nét, cứu sáng',
              'Timelapse từ loạt ảnh chụp liên tục: bản ngang 4K + bản dọc 9:16',
              'Khoá mắt: mắt con vật đứng yên một chỗ suốt video',
              'Mỗi ảnh một tiếng màn trập thật; khử nhiễu video',
              'Mới: đổ cả nghìn ảnh chưa lọc, BeWe tự tách thành Video 1, 2, 3… để tick chọn',
              'Mới: 👁 Xem trước khung video, nới / siết khung trước khi xuất',
              'Mới: lăn chuột không làm đổi tiếng màn trập; đổi thì bấm vào ô rồi chọn',
              'Mới 1.8: video nét xếp lên trước, video out nhiều xếp dưới và hỏi trước khi dựng',
              'Mới 1.8: tự bỏ ảnh out nét, cân sáng chống nhấp nháy, hàng chờ dựng nền, báo trước thời gian'],
             ['Bấm "Mở thư mục ảnh" hoặc kéo thả loạt ảnh vào',
              'Chế độ "Làm ảnh": kéo Khử nhiễu AI, Tái tạo nét lông rồi Xuất tất cả',
              'Chế độ "Video timelapse": tick "Khoá mắt vào tâm ảnh", chấm mắt, "▶ Tạo timelapse"'],
             ['Dò thử báo ảnh mất dấu: chim bay thì chấm thêm ở ảnh đầu mỗi dải',
              'Chim nhắm mắt / khuất thì để nguyên, BeWe tự nội suy',
              'Ảnh và video xuất nằm trong thư mục con "BeWe" cạnh ảnh gốc',
              'Lưu ý: nạp ảnh JPG thì phần mềm chạy mượt hơn RAW']),
    'BeLe': ('Ảnh phong cảnh · trời, cứu sáng, khử nhiễu, ghép HDR', '#6fd2e8',
             ['Cứu vùng cháy, mở vùng tối, khử ám mờ (có ✦ Tự động)',
              'Bầu trời: tự dò trời, xanh sâu hơn, mây nổi khối, kéo trời cháy sáng',
              'Khử nhiễu AI cho ảnh ISO cao; ghép 2–9 tấm bù trừ sáng thành ảnh HDR',
              'Xoá vật thừa: tô lên vật rồi BeLe tự lấp',
              'Cân thẳng chân trời; lấp mép thay vì cắt ảnh',
              'Cắt theo tỉ lệ, tự đặt chân trời lên đường 1/3',
              'Tăng chi tiết, làm nét, phóng to 2× khi xuất'],
             ['Bấm "Mở thư mục ảnh" hoặc kéo thả ảnh vào',
              'Bấm ✦ Tự động cứu sáng, ✦ Cân thẳng chân trời',
              'Bấm Xuất: ảnh nằm trong thư mục con "BeLe" cạnh ảnh gốc'],
             ['Tô vùng: chuột phải để tẩy, lăn chuột để đổi cỡ bút',
              'Giữ nút "Xem gốc" để so trước / sau',
              'Thông số áp cho cả loạt khi bấm Xuất tất cả']),
    'BeVe': ('Xử lý video tự động · gõ yêu cầu, BeVe tự làm (không phải phần mềm dựng)', '#a99cff',
             ['Gõ yêu cầu bằng lời: "cắt từ 0:10 đến 1:05, chống rung, xuất dọc tiktok"',
              'Đổi định dạng: MP4, H.265 nhẹ file, ProRes, WebM, GIF, lấy tiếng MP3',
              'Giảm nhiễu video quay thiếu sáng, chống rung 2 lượt',
              'Làm đẹp người: làm mịn da, sáng da, kéo dài chân (AI dò mặt và dáng từng khung)',
              'Đổi cỡ 4K / Full HD / dọc 9:16 / vuông, tốc độ, xoay, chuẩn âm lượng',
              'Xử lý cả thư mục video một lần'],
             ['Bấm "Mở video" hoặc kéo thả video vào',
              'Gõ yêu cầu rồi bấm ✦ BeVe hiểu yêu cầu (hoặc chọn tay)',
              'Bấm Xuất: video nằm trong thư mục con "BeVe" cạnh video gốc'],
             ['Kéo thanh "Khung xem thử" để xem trước / sau một khung',
              'Chống rung chỉ thấy sau khi xuất',
              'Video gốc không bao giờ bị ghi đè']),
}


def _card(title, items, color, numbered=False):
    f = QFrame()
    f.setObjectName('wcard')
    f.setStyleSheet('QFrame#wcard { background: #26262b; border: 1px solid #34343a; border-radius: 14px; }')
    v = QVBoxLayout(f)
    v.setContentsMargins(20, 16, 20, 18)
    t = QLabel(tr(title))
    t.setStyleSheet(f'color:{color};font-size:13pt;font-weight:700;background:transparent;border:none')
    v.addWidget(t)
    for i, x in enumerate(items, 1):
        lab = QLabel((f'<b style="color:{color}">{i}.</b>&nbsp; ' if numbered else '•&nbsp; ') + tr(x))
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.RichText)
        lab.setStyleSheet('color:#d4d4d4;font-size:11.5pt;background:transparent;border:none;padding:3px 0')
        v.addWidget(lab)
    v.addStretch(1)
    return f


EMAIL = 'thanhdatluu@gmail.com'
FEEDBACK = 'Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về'


def feedback_label():
    """Dòng chú thích chung cho mọi phần mềm của bộ BePro (bấm email để mở trình gửi thư trên máy)."""
    lab = QLabel(tr(FEEDBACK) + f' <a href="mailto:{EMAIL}" style="color:#c9c9c9">{EMAIL}</a>')
    lab.setTextFormat(Qt.RichText)
    lab.setOpenExternalLinks(True)
    lab.setWordWrap(True)
    lab.setStyleSheet('color:#8f8f8f;font-size:10.5pt')
    return lab


class Welcome(QScrollArea):
    """actions: [(chữ trên nút, hàm, nút chính?)]. soon=True: phần mềm đang làm."""

    def __init__(self, name, actions=(), soon=False):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        sub, color, feats, steps, tips = INFO[name]
        body = QWidget()
        body.setObjectName('welcome')
        body.setStyleSheet('QWidget#welcome { background: #202024; }')
        outer = QVBoxLayout(body)
        outer.setContentsMargins(40, 30, 40, 24)
        from engine.i18n import lang_box
        top = QHBoxLayout()
        top.addStretch(1)
        top.addWidget(lang_box())
        outer.addLayout(top)
        outer.addStretch(1)

        head = QHBoxLayout()
        head.addStretch(1)
        logo = QLabel()
        p = os.path.join(ASSETS, f'logo_{name}.png')
        if not os.path.exists(p):
            p = os.path.join(ASSETS, 'logo.png')
        logo.setPixmap(QIcon(p).pixmap(118, 118))
        head.addWidget(logo)
        tv = QVBoxLayout()
        tv.setSpacing(2)
        t = QLabel(f'<span style="font-size:34pt;font-weight:800;color:{color}">{name}</span>'
                   f'<span style="font-size:13pt;color:#8a8a8a">&nbsp;&nbsp;v{VERSION}' + ('' if not soon else ' · ' + tr('sắp có')) + '</span>')
        t.setTextFormat(Qt.RichText)
        tv.addWidget(t)
        s = QLabel(tr('Chào mừng bạn đến với') + f' {name}! ' + tr(sub))
        s.setWordWrap(True)
        s.setStyleSheet('color:#e6e6e6;font-size:14pt')
        tv.addWidget(s)
        by = QLabel(tr('Thuộc bộ BePro · phát triển bởi Lưu Thành Đạt · luuthanhdat.org'))
        by.setStyleSheet('color:#8f8f8f;font-size:10.5pt')
        tv.addWidget(by)
        tv.addWidget(feedback_label())
        head.addSpacing(18)
        head.addLayout(tv)
        head.addStretch(1)
        outer.addLayout(head)
        outer.addSpacing(22)

        if actions:
            row = QHBoxLayout()
            row.addStretch(1)
            for text, fn, main in actions:
                b = QPushButton(tr(text))
                b.setMinimumHeight(48)
                b.setMinimumWidth(220)
                if main:
                    b.setStyleSheet(f'QPushButton {{ background:{color}; color:#151515; font-weight:700; font-size:13pt;'
                                    f' border:none; border-radius:10px; padding:10px 22px; }}'
                                    'QPushButton:hover { background:#ffffff; }')
                else:
                    b.setStyleSheet('QPushButton { font-size:12.5pt; border-radius:10px; padding:10px 22px; }')
                b.clicked.connect(fn)
                row.addWidget(b)
            row.addStretch(1)
            outer.addLayout(row)
            hint = QLabel(tr('hoặc kéo thả ảnh / thư mục ảnh vào cửa sổ này'))
            hint.setAlignment(Qt.AlignCenter)
            hint.setStyleSheet('color:#8a8a8a;font-size:11pt;margin-top:6px')
            outer.addWidget(hint)
            outer.addSpacing(18)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(14)
        cards = [_card('Làm được gì', feats, color)]
        if steps:
            cards.append(_card('Bắt đầu trong 3 bước', steps, color, numbered=True))
        if tips:
            cards.append(_card('Mẹo', tips, color))
        self._grid, self._cards, self._cols = grid, cards, 0
        self._logo, self._logo_path = logo, p
        self._reflow(1200)
        wrap = QHBoxLayout()
        wrap.addStretch(1)
        gw = QWidget()
        gw.setLayout(grid)
        gw.setMaximumWidth(1180 if len(cards) > 1 else 560)
        wrap.addWidget(gw, 20)
        wrap.addStretch(1)
        outer.addLayout(wrap)
        if soon:
            n = QLabel(tr('Đang phát triển. Sẽ có trong bản cập nhật tới.'))
            n.setAlignment(Qt.AlignCenter)
            n.setStyleSheet('color:#9a9a9a;font-size:12pt;margin-top:18px')
            outer.addWidget(n)
        outer.addStretch(2)
        foot = QLabel(tr('Chạy hoàn toàn trên máy · ảnh không gửi đi đâu · ảnh gốc không bao giờ bị ghi đè'))
        foot.setAlignment(Qt.AlignCenter)
        foot.setStyleSheet('color:#6f6f6f;font-size:10pt')
        outer.addWidget(foot)
        self.setWidget(body)

    def _reflow(self, width):
        """Xếp các thẻ 3 / 2 / 1 cột theo bề rộng (màn laptop nhỏ không bị bóp chữ thành cột hẹp)."""
        n = len(self._cards)
        cols = min(n, 3 if width >= 1060 else 2 if width >= 700 else 1)
        if cols == self._cols:
            return
        self._cols = cols
        for c in self._cards:
            self._grid.removeWidget(c)
        for i, c in enumerate(self._cards):
            if cols == 2 and n == 3 and i == 2:          # 2 cột: thẻ thứ ba nằm dưới, trải hết bề ngang
                self._grid.addWidget(c, 1, 0, 1, 2)
            else:
                self._grid.addWidget(c, i // cols, i % cols)
        self._logo.setPixmap(QIcon(self._logo_path).pixmap(118 if width >= 900 else 80, 118 if width >= 900 else 80))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow(self.viewport().width())


def show_fit(w):
    """Mở cửa sổ vừa khít màn hình đang dùng (laptop nhỏ hay màn to): phóng to hết vùng làm việc,
    chừa thanh tác vụ Windows. Bỏ phóng to thì cửa sổ về 85% màn hình, căn giữa, không tràn ra ngoài."""
    from PySide6.QtGui import QGuiApplication
    from engine.tips import apply_tips
    apply_tips(w)                                    # ô hướng dẫn khi rê chuột cho mọi nút
    scr = w.screen() or QGuiApplication.primaryScreen()
    g = scr.availableGeometry()
    w.setMinimumSize(min(w.minimumWidth(), g.width()), min(w.minimumHeight(), g.height()))
    nw, nh = int(g.width() * 0.85), int(g.height() * 0.85)
    w.resize(nw, nh)
    w.move(g.x() + (g.width() - nw) // 2, g.y() + (g.height() - nh) // 2)
    w.showMaximized()
