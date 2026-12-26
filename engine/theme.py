"""Màu riêng của từng phần mềm trong bộ BePro: nút, thanh trượt, tab, ô hướng dẫn… đổi theo app.

QSS gốc viết bằng bộ màu cam (BeMe cũ); recolor() thay cả bộ sang màu của app được chọn.
"""

# tên: (màu chính - chữ / viền, màu nền nút đậm, màu nhạt khi rê, nền ô đang chọn, nền nút thẻ, viền nút thẻ, nền nút thẻ khi rê)
THEMES = {
    'BeMe': ('#f0a050', '#d9862f', '#ffd08a', '#33302b', '#2a2622', '#4a3a2a', '#3a2f24'),   # cam
    'BeSe': ('#ff7fb5', '#e8609c', '#ffc2dc', '#352a31', '#2c2228', '#583447', '#41293a'),   # hồng
    'BeWe': ('#8fd46f', '#62b04a', '#c8f0b0', '#2b332a', '#232a22', '#3a5232', '#2c3c28'),   # xanh lá
    'BeLe': ('#6fd2e8', '#3aa8c8', '#b8ecf6', '#29313a', '#21282c', '#2f4c58', '#263a44'),   # xanh trời
    'BeVe': ('#a99cff', '#7d6cf0', '#d6cfff', '#2e2b3a', '#25232e', '#433a66', '#332d4c'),   # tím
    'BePro': ('#d4567e', '#a8325a', '#f2a6bf', '#362830', '#2b2125', '#5a2e40', '#432634'),   # đỏ mận
}
BASE = THEMES['BeMe']
HILITE = {k: v[1] for k, v in THEMES.items()}     # màu chọn (Highlight) trong bảng màu Qt


def color(name, i=0):
    return THEMES.get(name, BASE)[i]


def recolor(qss, name):
    """Thay bộ màu cam gốc trong QSS bằng bộ màu của app."""
    new = THEMES.get(name, BASE)
    if new is BASE:
        return qss
    marks = [f'@@{i}@@' for i in range(len(BASE))]
    for old, m in zip(BASE, marks):
        qss = qss.replace(old, m)
    for m, c in zip(marks, new):
        qss = qss.replace(m, c)
    return qss


def apply(widget, name, qss):
    """Gắn bộ màu của app cho một cửa sổ / trang (trong BePro mỗi trang mang màu riêng)."""
    from PySide6.QtGui import QColor
    widget.setStyleSheet(recolor(qss, name))
    pal = widget.palette()
    pal.setColor(pal.ColorRole.Highlight, QColor(HILITE.get(name, BASE[1])))
    widget.setPalette(pal)
