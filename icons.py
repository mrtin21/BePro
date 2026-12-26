"""Bộ icon nét mảnh của BeSe, vẽ bằng code (QPainter). Tự vẽ, không lấy từ phần mềm khác."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

ACCENT = '#f0a050'
_cache = {}


def _star(p, cx, cy, r, k=0.38):
    path = QPainterPath()
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * k
        pt = QPointF(cx + rr * math.cos(a), cy + rr * math.sin(a))
        path.moveTo(pt) if i == 0 else path.lineTo(pt)
    path.closeSubpath()
    return path


def _draw(name, p, c):
    """Vẽ trong khung 0..24."""
    pen = QPen(c, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if name == 'sun':
        p.drawEllipse(QPointF(12, 12), 4.2, 4.2)
        for i in range(8):
            a = math.pi / 4 * i
            p.drawLine(QPointF(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), QPointF(12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
    elif name == 'palette':
        path = QPainterPath()
        path.moveTo(12, 3)
        path.cubicTo(5, 3, 2.5, 9, 3.5, 13)
        path.cubicTo(4.5, 18, 9, 21, 13, 21)
        path.cubicTo(15.5, 21, 15.5, 18.5, 14.5, 17.5)
        path.cubicTo(13.5, 16.3, 14.5, 14.5, 16.5, 14.8)
        path.cubicTo(19.5, 15.2, 21.5, 13.5, 21, 10.5)
        path.cubicTo(20.3, 6, 16.5, 3, 12, 3)
        p.drawPath(path)
        p.setBrush(c)
        for x, y in ((8, 9), (12, 7), (16.2, 9.2), (7.5, 14)):
            p.drawEllipse(QPointF(x, y), 1.3, 1.3)
    elif name == 'face':
        p.drawEllipse(QPointF(12, 12), 8.5, 9)
        p.setBrush(c)
        p.drawEllipse(QPointF(9, 10.5), 1, 1)
        p.drawEllipse(QPointF(15, 10.5), 1, 1)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(8.5, 11, 7, 5.5), 200 * 16, 140 * 16)
    elif name == 'shape':
        path = QPainterPath()
        path.moveTo(7, 4)
        path.cubicTo(5, 10, 6, 17, 12, 20.5)
        path.cubicTo(18, 17, 19, 10, 17, 4)
        p.drawPath(path)
        p.drawLine(QPointF(2.5, 12), QPointF(5.5, 12))
        p.drawLine(QPointF(4.3, 10.6), QPointF(5.6, 12))
        p.drawLine(QPointF(4.3, 13.4), QPointF(5.6, 12))
        p.drawLine(QPointF(21.5, 12), QPointF(18.5, 12))
        p.drawLine(QPointF(19.7, 10.6), QPointF(18.4, 12))
        p.drawLine(QPointF(19.7, 13.4), QPointF(18.4, 12))
    elif name == 'mountain':
        p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.5, 2.5)
        path = QPainterPath()
        path.moveTo(4, 18)
        path.lineTo(9.5, 11)
        path.lineTo(13, 15)
        path.lineTo(15.5, 12.5)
        path.lineTo(20, 18)
        p.drawPath(path)
        p.drawEllipse(QPointF(16, 8.5), 1.5, 1.5)
    elif name == 'crop':
        p.drawLine(QPointF(7, 2.5), QPointF(7, 17))
        p.drawLine(QPointF(7, 17), QPointF(21.5, 17))
        p.drawLine(QPointF(2.5, 7), QPointF(17, 7))
        p.drawLine(QPointF(17, 7), QPointF(17, 21.5))
    elif name == 'logo':
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawArc(QRectF(8, 8, 8, 8), 45 * 16, 270 * 16)
    elif name == 'thermo':
        p.drawRoundedRect(QRectF(9.5, 2.5, 5, 13), 2.5, 2.5)
        p.drawEllipse(QPointF(12, 18), 3.8, 3.8)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 18), 1.8, 1.8)
        p.drawLine(QPointF(12, 16), QPointF(12, 8))
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(17, 6), QPointF(20, 6))
        p.drawLine(QPointF(17, 10), QPointF(20, 10))
    elif name == 'presence':
        p.drawPath(_star(p, 10, 13, 8))
        p.drawPath(_star(p, 18.5, 5.5, 3.5))
    elif name == 'curve':
        p.drawRoundedRect(QRectF(3, 3, 18, 18), 2.5, 2.5)
        path = QPainterPath()
        path.moveTo(4, 20)
        path.cubicTo(10, 20, 9, 4, 20, 4)
        p.drawPath(path)
    elif name == 'hue':
        cols = ['#ff5a5a', '#ffb04a', '#f5e050', '#5ad46a', '#4ad0e0', '#5a8cff', '#b06aff', '#ff6ad0']
        for i, col in enumerate(cols):
            p.setPen(QPen(QColor(col), 3.2, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(QRectF(4, 4, 16, 16), int((90 - i * 45) * 16), -45 * 16)
    elif name == 'drop':
        path = QPainterPath()
        path.moveTo(12, 2.5)
        path.cubicTo(12, 2.5, 5, 11, 5, 14.5)
        path.cubicTo(5, 18.5, 8.2, 21.5, 12, 21.5)
        path.cubicTo(15.8, 21.5, 19, 18.5, 19, 14.5)
        path.cubicTo(19, 11, 12, 2.5, 12, 2.5)
        p.drawPath(path)
    elif name == 'half':
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        path = QPainterPath()
        path.moveTo(12, 3.5)
        path.arcTo(QRectF(3.5, 3.5, 17, 17), 90, 180)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
    elif name == 'grade':
        p.drawEllipse(QPointF(8.5, 9), 5, 5)
        p.drawEllipse(QPointF(15.5, 9), 5, 5)
        p.drawEllipse(QPointF(12, 15.5), 5, 5)
    elif name == 'detail':
        p.drawEllipse(QPointF(10, 10), 6.5, 6.5)
        p.drawLine(QPointF(15, 15), QPointF(21, 21))
        p.drawLine(QPointF(7.5, 10), QPointF(12.5, 10))
        p.drawLine(QPointF(10, 7.5), QPointF(10, 12.5))
    elif name == 'lens':
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawEllipse(QPointF(12, 12), 5, 5)
        p.drawEllipse(QPointF(12, 12), 1.5, 1.5)
    elif name == 'fx':
        p.drawPath(_star(p, 12, 12, 9.5, 0.3))
    elif name == 'sliders':
        for y, x in ((6, 15), (12, 8), (18, 13)):
            p.drawLine(QPointF(3, y), QPointF(21, y))
            p.setBrush(QColor('#26262a'))
            p.drawEllipse(QPointF(x, y), 2.4, 2.4)
            p.setBrush(Qt.NoBrush)
    elif name == 'glow':
        p.drawEllipse(QPointF(12, 13), 6, 6.5)
        for a in (-150, -120, -90, -60, -30):
            r = math.radians(a)
            p.drawLine(QPointF(12 + 8.5 * math.cos(r), 13 + 9 * math.sin(r)), QPointF(12 + 11 * math.cos(r), 13 + 11.5 * math.sin(r)))
    elif name == 'eye':
        path = QPainterPath()
        path.moveTo(2.5, 12)
        path.cubicTo(6, 6, 18, 6, 21.5, 12)
        path.cubicTo(18, 18, 6, 18, 2.5, 12)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
    elif name == 'body':
        p.drawEllipse(QPointF(12, 5), 2.6, 2.6)
        path = QPainterPath()
        path.moveTo(7, 21)
        path.lineTo(9.5, 13)
        path.lineTo(8, 9)
        path.lineTo(16, 9)
        path.lineTo(14.5, 13)
        path.lineTo(17, 21)
        p.drawPath(path)
    elif name == 'wand':
        p.drawLine(QPointF(4, 20), QPointF(15, 9))
        p.drawPath(_star(p, 18, 6, 4))
        p.drawPath(_star(p, 8, 5, 2))
    elif name == 'grid':
        p.drawRoundedRect(QRectF(3, 3, 18, 18), 2, 2)
        for v in (9, 15):
            p.drawLine(QPointF(v, 3.5), QPointF(v, 20.5))
            p.drawLine(QPointF(3.5, v), QPointF(20.5, v))
    elif name == 'text':
        p.drawLine(QPointF(5, 5), QPointF(19, 5))
        p.drawLine(QPointF(12, 5), QPointF(12, 20))
        p.drawLine(QPointF(9, 20), QPointF(15, 20))
    elif name in ('undo', 'redo'):
        if name == 'redo':
            p.translate(24, 0)
            p.scale(-1, 1)
        path = QPainterPath()
        path.moveTo(5, 10)
        path.lineTo(14.5, 10)
        path.cubicTo(18.5, 10, 20, 13, 20, 15)
        path.cubicTo(20, 17.5, 18, 19.5, 14.5, 19.5)
        path.lineTo(10, 19.5)
        p.drawPath(path)
        p.drawLine(QPointF(5, 10), QPointF(9, 6))
        p.drawLine(QPointF(5, 10), QPointF(9, 14))
    elif name == 'info':
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawLine(QPointF(12, 11), QPointF(12, 17))
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 7.6), 0.6, 0.6)
    elif name == 'gear':
        p.drawEllipse(QPointF(12, 12), 3, 3)
        path = QPainterPath()
        for i in range(16):
            a = math.pi * 2 * i / 16
            r = 9 if (i // 2) % 2 == 0 else 6.8
            pt = QPointF(12 + r * math.cos(a), 12 + r * math.sin(a))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)


def pixmap(name, size=20, color=ACCENT):
    key = (name, size, color)
    if key in _cache:
        return _cache[key]
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * dpr / 24, size * dpr / 24)
    _draw(name, p, QColor(color))
    p.end()
    pm.setDevicePixelRatio(dpr)
    _cache[key] = pm
    return pm


def icon(name, size=20, color=ACCENT):
    ic = QIcon()
    ic.addPixmap(pixmap(name, size, '#9a9a9a'), QIcon.Normal, QIcon.Off)
    ic.addPixmap(pixmap(name, size, color), QIcon.Selected, QIcon.Off)
    ic.addPixmap(pixmap(name, size, color), QIcon.Active, QIcon.On)
    return ic


TAB_ICONS = {'Sáng': 'sun', 'Màu': 'palette', 'Da': 'face', 'Nắn': 'shape', 'Nền': 'mountain', 'Cắt': 'crop', 'Logo': 'logo'}
GROUP_ICONS = {
    'Cân bằng trắng': 'thermo', 'Ánh sáng': 'sun', 'Hiện diện': 'presence', 'Đường cong': 'curve',
    'HSL · Sắc độ': 'hue', 'HSL · Bão hòa': 'drop', 'HSL · Độ sáng': 'half', 'Chỉnh màu 3 vùng': 'grade',
    'Chi tiết': 'detail', 'Ống kính': 'lens', 'Hiệu ứng': 'fx', 'Tổng': 'sliders', 'Da': 'face', 'Sáng da': 'glow',
    'Mắt · Miệng': 'eye', 'Nắn mặt': 'shape', 'Nắn dáng': 'body', 'Nền': 'mountain', 'Cắt ảnh': 'crop',
    'Watermark': 'logo', 'Áp màu': 'grade', 'Ánh nắng': 'sun', 'Tóc': 'drop', 'Tự động': 'wand', 'Bố cục': 'grid', 'Nội dung': 'text',
}
