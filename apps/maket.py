"""BeMe · tính bố cục maket bộ ảnh dự thi và vẽ ra ảnh (tự viết, không cần mạng).

Nguyên tắc (ảnh dự thi):
- KHÔNG cắt ảnh của tác giả: mỗi ô có đúng tỉ lệ của ảnh.
- Ảnh chính to nhất, rõ ràng là trọng tâm (≥ 2 lần ảnh phụ lớn nhất, ≥ ~40% diện tích ảnh).
- Ảnh phụ xếp thành hàng/cột đều nhau, cách nhau đều, mép thẳng hàng với ảnh chính.
- Tiêu đề + mô tả nằm trong một khối chữ riêng, không đè lên ảnh.
- Giữ thứ tự ảnh phụ tác giả đã sắp (thứ tự kể chuyện).

layouts(...) trả về danh sách phương án đã chấm điểm, tốt nhất đứng đầu. render(...) vẽ ra ảnh PIL.
"""
import itertools
import os
import textwrap

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(os.path.dirname(HERE), 'assets', 'fonts')

# khổ giấy: (tên, rộng mm, cao mm)
SIZES = [
    ('A3 ngang (420×297 mm)', 420, 297),
    ('A3 dọc (297×420 mm)', 297, 420),
    ('A4 ngang (297×210 mm)', 297, 210),
    ('A4 dọc (210×297 mm)', 210, 297),
    ('60×90 cm dọc', 600, 900),
    ('90×60 cm ngang', 900, 600),
    ('Vuông 1:1 (mạng xã hội)', 300, 300),
    ('16:9 trình chiếu', 400, 225),
]
BGS = [('Trắng', (255, 255, 255), (20, 20, 20), (90, 90, 90)),
       ('Đen', (12, 12, 12), (245, 245, 245), (175, 175, 175)),
       ('Xám nhạt', (236, 235, 232), (25, 25, 25), (95, 95, 95)),
       ('Xám đậm', (40, 40, 42), (240, 240, 240), (170, 170, 170))]


def _justify(aspects, W, H, g, vertical=False):
    """Xếp các ảnh (giữ thứ tự) thành các hàng kín bề ngang W (hoặc các cột kín bề cao H nếu vertical).
    Trả về (danh sách ô (x, y, w, h) trong hộp W×H, diện tích phủ). Cả khối được thu nhỏ cho vừa hộp và căn giữa."""
    n = len(aspects)
    if n == 0:
        return [], 0.0
    if vertical:                                   # xếp cột = xếp hàng trên ảnh xoay
        cells, area = _justify([1 / a for a in aspects], H, W, g)
        return [(y, x, h, w) for x, y, w, h in cells], area
    best = None
    for cut in itertools.product((0, 1), repeat=n - 1):
        if sum(cut) > 4:                           # tối đa 5 hàng
            continue
        rows, cur = [], [0]
        for i, c in enumerate(cut, 1):
            if c:
                rows.append(cur)
                cur = [i]
            else:
                cur.append(i)
        rows.append(cur)
        hs = [(W - g * (len(r) - 1)) / sum(aspects[i] for i in r) for r in rows]
        tot = sum(hs) + g * (len(rows) - 1)
        s = min(1.0, H / tot)                      # thu cả khối lại cho vừa chiều cao
        # các hàng nên cao gần bằng nhau (nhìn đều mắt)
        even = min(hs) / max(hs)
        area = sum(h * h * sum(aspects[i] for i in r) for r, h in zip(rows, hs)) * s * s
        sc = area / (W * H) * (0.75 + 0.25 * even)
        if best is None or sc > best[0]:
            best = (sc, rows, hs, s, area)
    _, rows, hs, s, area = best
    tot = (sum(hs) + g * (len(rows) - 1)) * s
    bw = W * s
    y = (H - tot) / 2
    cells = [None] * n
    for r, h in zip(rows, hs):
        h *= s
        x = (W - bw) / 2
        for i in r:
            w = h * aspects[i]
            cells[i] = (x, y, w, h)
            x += w + g * s
        y += h + g * s
    return cells, area


def _fit(a, W, H):
    """Ô lớn nhất tỉ lệ a vừa trong W×H."""
    return (W, W / a) if W / a <= H else (H * a, H)


def _photo_layout(main_a, sec_a, W, H, g):
    """Các cách đặt ảnh chính + ảnh phụ trong vùng ảnh W×H. Trả về list (điểm, ô chính, ô phụ, tên)."""
    out = []
    if not sec_a:
        w, h = _fit(main_a, W, H)
        return [(1.0, ((W - w) / 2, (H - h) / 2, w, h), [], 'một ảnh')]
    for side in ('trái', 'trên', 'phải', 'dưới'):
        horiz = side in ('trái', 'phải')
        for frac in (0.5, 0.55, 0.6, 0.65, 0.7, 0.75):
            if horiz:
                mw, mh = _fit(main_a, W * frac - g / 2, H)
                rw, rh = W - mw - g, H
                if rw < W * 0.15:
                    continue
            else:
                mw, mh = _fit(main_a, W, H * frac - g / 2)
                rw, rh = W, H - mh - g
                if rh < H * 0.15:
                    continue
            best_sec = None
            for vert in (False, True):
                cells, area = _justify(sec_a, rw, rh, g, vertical=vert)
                if best_sec is None or area > best_sec[1]:
                    best_sec = (cells, area)
            cells, sarea = best_sec
            # gom ảnh chính + khối ảnh phụ sát nhau rồi căn giữa cả cụm
            xs = [c[0] for c in cells] + [c[0] + c[2] for c in cells]
            ys = [c[1] for c in cells] + [c[1] + c[3] for c in cells]
            bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
            if horiz:
                gw = mw + g + (bx1 - bx0)
                gh = max(mh, by1 - by0)
                ox, oy = (W - gw) / 2, (H - gh) / 2
                if side == 'trái':
                    main = (ox, oy + (gh - mh) / 2, mw, mh)
                    dx = ox + mw + g - bx0
                else:
                    main = (ox + gw - mw, oy + (gh - mh) / 2, mw, mh)
                    dx = ox - bx0
                dy = oy + (gh - (by1 - by0)) / 2 - by0
            else:
                gw = max(mw, bx1 - bx0)
                gh = mh + g + (by1 - by0)
                ox, oy = (W - gw) / 2, (H - gh) / 2
                if side == 'trên':
                    main = (ox + (gw - mw) / 2, oy, mw, mh)
                    dy = oy + mh + g - by0
                else:
                    main = (ox + (gw - mw) / 2, oy + gh - mh, mw, mh)
                    dy = oy - by0
                dx = ox + (gw - (bx1 - bx0)) / 2 - bx0
            sec = [(x + dx, y + dy, w, h) for x, y, w, h in cells]
            marea = mw * mh
            total = marea + sarea
            share = marea / total
            biggest = max(w * h for _, _, w, h in sec)
            fill = total / (W * H)
            # mép cụm ảnh phụ thẳng hàng mép ảnh chính
            if horiz:
                align = min(mh, by1 - by0) / max(mh, by1 - by0)
            else:
                align = min(mw, bx1 - bx0) / max(mw, bx1 - bx0)
            sc = (fill
                  - 0.8 * max(0.0, 0.4 - share)
                  - 0.15 * max(0.0, 2.0 - marea / biggest)
                  + 0.12 * align
                  + (0.01 if side in ('trái', 'trên') else 0))    # mắt đọc từ trái sang, từ trên xuống
            out.append((sc, main, sec, f'ảnh chính bên {side}'))
    return out


def layouts(main_a, sec_a, size_mm, has_text=True, top=6):
    """main_a, sec_a: tỉ lệ rộng/cao. Trả về list dict phương án (toạ độ theo phần nghìn của khổ), tốt nhất trước."""
    Wm, Hm = size_mm
    W, H = 1000.0, 1000.0 * Hm / Wm
    m = 0.055 * min(W, H)                         # lề ngoài
    g = 0.018 * min(W, H)                         # khe giữa ảnh
    res = []
    text_opts = [None] if not has_text else (['dưới', 'trên', 'phải'] if W >= H else ['dưới', 'trên'])
    for tp in text_opts:
        if tp is None:
            box = (m, m, W - 2 * m, H - 2 * m)
            tbox = None
        elif tp in ('dưới', 'trên'):
            th = (H - 2 * m) * (0.16 if H > W else 0.19)
            if tp == 'dưới':
                box, tbox = (m, m, W - 2 * m, H - 2 * m - th - g), (m, H - m - th, W - 2 * m, th)
            else:
                box, tbox = (m, m + th + g, W - 2 * m, H - 2 * m - th - g), (m, m, W - 2 * m, th)
        else:
            tw = (W - 2 * m) * 0.24
            box, tbox = (m, m, W - 2 * m - tw - 1.5 * g, H - 2 * m), (W - m - tw, m, tw, H - 2 * m)
        for sc, main, sec, name in _photo_layout(main_a, sec_a, box[2], box[3], g):
            off = lambda c: (c[0] + box[0], c[1] + box[1], c[2], c[3])
            if tbox is not None:
                # khối chữ bám theo mép cụm ảnh cho gọn (không để chữ lơ lửng xa ảnh)
                allc = [off(main)] + [off(c) for c in sec]
                x0 = min(c[0] for c in allc); x1 = max(c[0] + c[2] for c in allc)
                y0 = min(c[1] for c in allc); y1 = max(c[1] + c[3] for c in allc)
                if tp == 'dưới':
                    t = (x0, y1 + 2 * g, x1 - x0, tbox[3])
                elif tp == 'trên':
                    t = (x0, y0 - 2 * g - tbox[3], x1 - x0, tbox[3])
                else:
                    t = (x1 + 2 * g, y0, tbox[2], y1 - y0)
                sc += {'dưới': 0.02, 'trên': 0.0, 'phải': 0.005}[tp]
            else:
                t = None
            res.append(dict(score=sc, main=off(main), sec=[off(c) for c in sec], text=t, text_pos=tp,
                            name=name + (f', chữ {tp}' if tp else ''), W=W, H=H))
    res.sort(key=lambda r: -r['score'])
    # bỏ các phương án gần như trùng nhau
    uniq = []
    for r in res:
        if all(abs(r['main'][0] - u['main'][0]) + abs(r['main'][1] - u['main'][1]) + abs(r['main'][2] - u['main'][2]) > 15
               or r['text_pos'] != u['text_pos'] for u in uniq):
            uniq.append(r)
        if len(uniq) >= top:
            break
    return uniq


def _font(name, px):
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, name), max(8, int(px)))
    except OSError:
        return ImageFont.truetype('arial.ttf', max(8, int(px)))


def _wrap(d, text, font, width):
    lines = []
    for para in (text or '').split('\n'):
        words, cur = para.split(), ''
        for w in words:
            t = (cur + ' ' + w).strip()
            if d.textlength(t, font=font) <= width or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def render(lay, photos, size_px, title='', desc='', author='', bg=0, numbers=True):
    """lay: một phương án từ layouts(); photos: [ảnh chính PIL, ảnh phụ PIL...]; size_px: (rộng, cao) điểm ảnh đầu ra."""
    Wp, Hp = size_px
    k = Wp / lay['W']
    _, bgc, fg, sub = BGS[bg]
    canvas = Image.new('RGB', (Wp, Hp), bgc)
    d = ImageDraw.Draw(canvas)
    cells = [lay['main']] + lay['sec']
    for i, (c, im) in enumerate(zip(cells, photos)):
        x, y, w, h = (round(v * k) for v in c)
        canvas.paste(im.convert('RGB').resize((max(1, w), max(1, h)), Image.LANCZOS), (x, y))
        if numbers and len(cells) > 1:              # số thứ tự nhỏ dưới góc ảnh (ban giám khảo dễ gọi tên)
            f = _font('Montserrat-SemiBold.otf', 0.011 * min(Wp, Hp))
            d.text((x, y + h + 0.004 * min(Wp, Hp)), str(i + 1), font=f, fill=sub)
    t = lay.get('text')
    if t and (title or desc or author):
        x, y, w, h = (v * k for v in t)
        side = lay.get('text_pos') == 'phải'
        base = min(Wp, Hp)
        ft = _font('Montserrat-Bold.otf', base * (0.042 if not side else 0.034))
        fd = _font('Montserrat-Light.otf', base * 0.0175)
        fa = _font('Montserrat-Italic.otf', base * 0.016)
        # thu chữ cho vừa khối
        for _ in range(12):
            tl = _wrap(d, title.upper(), ft, w)
            dl = _wrap(d, desc, fd, w if side else w * 0.78)
            lh_t, lh_d = ft.size * 1.18, fd.size * 1.55
            need = len(tl) * lh_t + (fd.size * 0.9 if desc else 0) + len(dl) * lh_d + (fa.size * 2.2 if author else 0)
            if need <= h or ft.size < 10:
                break
            ft = _font('Montserrat-Bold.otf', ft.size * 0.9)
            fd = _font('Montserrat-Light.otf', fd.size * 0.92)
        cy = y
        for ln in tl:
            d.text((x, cy), ln, font=ft, fill=fg)
            cy += lh_t
        if title:
            d.line([(x, cy + fd.size * 0.3), (x + min(w, base * 0.06), cy + fd.size * 0.3)], fill=fg, width=max(1, int(base * 0.0018)))
            cy += fd.size * 0.9
        for ln in dl:
            d.text((x, cy), ln, font=fd, fill=sub)
            cy += lh_d
        if author:
            d.text((x, cy + fa.size * 0.8), author, font=fa, fill=fg)
    return canvas
