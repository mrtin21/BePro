"""Vẽ logo bộ BePro (tự vẽ bằng code, font Montserrat có sẵn trên máy).
python make_logo.py            -> logo.png, icon.ico của BeSe (nền hồng)
python make_logo.py all        -> thêm logo_<tên>.png cho cả bộ (BePro, BeSe, BeWe, BeVe, BeLe, BeMe)"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024 * 2                      # vẽ gấp đôi rồi thu nhỏ cho mịn cạnh
FONT = 'C:/Windows/Fonts/Montserrat-ExtraBold.otf'


def sparkle(d, cx, cy, r, fill):
    """Ngôi sao 4 cánh cong (ánh lấp lánh)."""
    pts = []
    n = 64
    for i in range(n * 4):
        t = i / (n * 4) * 2 * np.pi
        # hình astroid: cánh nhọn, eo cong
        x = np.cos(t) ** 3
        y = np.sin(t) ** 3
        pts.append((cx + x * r, cy + y * r))
    d.polygon(pts, fill=fill)


# màu nền mỗi phần mềm trong bộ: (màu sáng góc trên trái, màu đậm góc dưới phải, màu bóng chữ)
PALETTE = {
    'BeSe': ((255, 172, 205), (222, 64, 128), (120, 10, 60)),     # chân dung: hồng
    'BeMe': ((255, 190, 96), (224, 92, 62), (120, 30, 10)),       # ảnh dự thi: cam (logo cũ)
    'BeWe': ((150, 214, 120), (46, 128, 70), (10, 60, 20)),       # động vật hoang dã: xanh lá
    'BeVe': ((150, 160, 255), (92, 60, 200), (30, 10, 90)),       # video: tím
    'BeLe': ((110, 210, 230), (30, 120, 170), (5, 50, 80)),       # phong cảnh: xanh trời
    'BePro': ((214, 86, 126), (120, 22, 56), (50, 0, 18)),        # bộ tổng: đỏ mận
}


def make(size=S, name='BeSe'):
    c0, c1, sh = (np.array(c) for c in PALETTE[name])
    # nền: vuông bo góc, chuyển sắc cam ấm -> san hô
    yy, xx = np.mgrid[0:size, 0:size] / size
    t = np.clip(xx * 0.55 + yy * 0.45, 0, 1)[..., None]
    g = c0 * (1 - t) + c1 * t
    # ánh sáng mềm góc trên trái
    hl = np.exp(-(((xx - 0.25) ** 2 + (yy - 0.2) ** 2) / 0.08))[..., None]
    g = g + hl * 30
    bg = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).convert('RGBA')
    mask = Image.new('L', (size, size), 0)
    rad = int(size * 0.225)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], rad, fill=255)
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    img.paste(bg, (0, 0), mask)

    # chữ "Be" trắng, có bóng mềm
    f = ImageFont.truetype(FONT, int(size * 0.66))
    txt = 'B'
    l, tp, r, b = f.getbbox(txt)
    tw, th = r - l, b - tp
    x = (size - tw) / 2 - l - size * 0.06
    y = (size - th) / 2 - tp + size * 0.04
    shadow = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).text((x, y + size * 0.018), txt, font=f, fill=(*map(int, sh), 110))
    shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.02))
    img = Image.alpha_composite(img, Image.composite(shadow, Image.new('RGBA', (size, size), (0, 0, 0, 0)), mask))
    d = ImageDraw.Draw(img)
    d.text((x, y), txt, font=f, fill=(255, 255, 255, 255))
    # lấp lánh góc trên phải
    sparkle(d, size * 0.74, size * 0.27, size * 0.13, (255, 255, 255, 255))
    sparkle(d, size * 0.85, size * 0.45, size * 0.05, (255, 255, 255, 230))
    return img.resize((size // 2, size // 2), Image.LANCZOS)


if __name__ == '__main__':
    import sys
    if 'all' in sys.argv:
        row = Image.new('RGBA', (len(PALETTE) * 280 + 20, 300), (40, 40, 44, 255))
        for i, n in enumerate(PALETTE):
            m = make(name=n)
            m.save(os.path.join(HERE, f'logo_{n}.png'))
            m.save(os.path.join(HERE, f'icon_{n}.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
            t = m.resize((256, 256), Image.LANCZOS)
            row.paste(t, (20 + i * 280, 22), t)
        row.save(os.path.join(HERE, 'logo_bo_BePro.png'))
    im = make()
    im.save(os.path.join(HERE, 'logo.png'))
    im.save(os.path.join(HERE, 'icon.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    # bảng xem thử các cỡ nhỏ
    sheet = Image.new('RGBA', (1024 + 40 + 256 + 20 + 128 + 20 + 64 + 20 + 32 + 20 + 16 + 40, 1064), (40, 40, 44, 255))
    sheet.paste(im, (20, 20), im)
    xo = 1064
    for s in (256, 128, 64, 32, 16):
        t = im.resize((s, s), Image.LANCZOS)
        sheet.paste(t, (xo, 400), t)
        xo += s + 20
    sheet.save(os.path.join(HERE, 'logo_preview.png'))
    print('ok')
