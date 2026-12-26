"""BeVe: hiểu yêu cầu gõ bằng lời (tiếng Việt có dấu / không dấu, vài từ tiếng Anh) -> thông số xử lý video,
rồi dựng lệnh ffmpeg. Chạy trên máy bằng luật từ khoá, không gửi đi đâu, không cần AI trả phí.

Ví dụ: "cắt từ 0:10 đến 1:05, chống rung, giảm nhiễu mạnh, xuất dọc tiktok, chuẩn âm lượng"
"""
import os
import re
import unicodedata

DEFAULT = {'fmt': 'mp4', 'size': 'keep', 'denoise': 0, 'stab': 0, 'start': None, 'end': None, 'speed': 1.0,
           'mute': False, 'loud': False, 'rotate': 0, 'fps': 0, 'bright': 0, 'sat': 0, 'small': False,
           'skin': 0, 'skin_light': 0, 'legs': 0}

FORMATS = [('mp4', 'MP4 (H.264) · xem được mọi nơi', 'mp4'), ('h265', 'MP4 (H.265) · nhẹ file', 'mp4'),
           ('prores', 'MOV ProRes 422 · để dựng tiếp', 'mov'), ('webm', 'WebM (VP9) · cho web', 'webm'),
           ('gif', 'GIF động', 'gif'), ('mp3', 'Chỉ lấy tiếng (MP3)', 'mp3')]
SIZES = [('keep', 'Giữ nguyên cỡ'), ('2160', '4K (3840 ngang)'), ('1080', 'Full HD (1920 ngang)'), ('720', 'HD (1280 ngang)'),
         ('vertical', 'Dọc 9:16 (1080×1920) cho TikTok, Reels'), ('square', 'Vuông 1:1 (1080×1080)')]
EXT = {k: e for k, _, e in FORMATS}


def plain(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd')


_T = r'(\d{1,2}:\d{1,2}(?::\d{1,2})?(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:h|gio)\s*\d*\s*(?:p|phut)?\s*\d*\s*(?:s|giay)?|' \
     r'\d+(?:[.,]\d+)?\s*(?:p|phut)\s*\d*\s*(?:s|giay)?|\d+(?:[.,]\d+)?\s*(?:s|giay)?)'


def tsec(t):
    """'1:05' / '01:02:03' / '90s' / '1 phut 20' / '45' -> giây."""
    t = t.strip().replace(',', '.')
    if ':' in t:
        parts = [float(x) for x in t.split(':')]
        s = 0.0
        for x in parts:
            s = s * 60 + x
        return s
    m = re.match(r'(?:(\d+(?:\.\d+)?)\s*(?:h|gio))?\s*(?:(\d+(?:\.\d+)?)\s*(?:p|phut))?\s*(?:(\d+(?:\.\d+)?)\s*(?:s|giay)?)?$', t)
    if m and any(m.groups()):
        h, mi, s = (float(x) if x else 0.0 for x in m.groups())
        return h * 3600 + mi * 60 + s
    return float(re.findall(r'\d+(?:\.\d+)?', t)[0])


def fmt_t(s):
    s = max(0.0, float(s))
    m, x = divmod(s, 60)
    return f'{int(m)}:{x:04.1f}'.replace('.0', '') if m < 60 else f'{int(m // 60)}:{int(m % 60):02d}:{x:04.1f}'


def parse(text, duration=0):
    """Trả về (thông số đã đổi, danh sách việc đã hiểu bằng lời). Phần không đổi giữ mặc định."""
    s = plain(text)
    p, got = {}, []

    def has(*ws):
        return any(re.search(w, s) for w in ws)

    def level(*ws):
        """Có việc này không, và mức: 0 không có · 1 nhẹ · 2 vừa · 3 mạnh (xét chữ đứng ngay sau từ khoá)."""
        for w in ws:
            m = re.search(w, s)
            if m:
                tail = s[m.end():m.end() + 14].split(',')[0]
                if re.search(r'\bmanh\b|nhieu lam|that sach|toi da', tail):
                    return 3
                if re.search(r'\bnhe\b|mot chut|chut it|it thoi', tail):
                    return 1
                return 2
        return 0

    d = level(r'giam nhieu', r'khu nhieu', r'nhieu hat', r'bot nhieu', r'denoise', r'het nhieu', r'\bnoise\b')
    if d:
        p['denoise'] = d
        got.append('Giảm nhiễu ' + ['', 'nhẹ', 'vừa', 'mạnh'][p['denoise']])
    st = level(r'chong rung', r'het rung', r'bot rung', r'giam rung', r'on dinh', r'stabili', r'\brung\b')
    if st:
        p['stab'] = 2 if st == 3 else 1
        got.append('Chống rung ' + ('mạnh' if p['stab'] == 2 else 'vừa'))

    if has(r'\bmp3\b', r'lay tieng', r'tach tieng', r'chi lay am', r'lay am thanh', r'tach am', r'lay nhac'):
        p['fmt'] = 'mp3'
    elif has(r'\bgif\b'):
        p['fmt'] = 'gif'
    elif has(r'prores', r'\bmov\b', r'dung tiep', r'premiere', r'davinci'):
        p['fmt'] = 'prores'
    elif has(r'webm', r'\bvp9\b'):
        p['fmt'] = 'webm'
    elif has(r'h\.?265', r'hevc', r'nhe file', r'giam dung luong', r'nen file', r'file nhe', r'bot dung luong'):
        p['fmt'] = 'h265'
        p['small'] = has(r'nhe file', r'giam dung luong', r'nen file', r'file nhe', r'bot dung luong')
    elif has(r'\bmp4\b', r'h\.?264'):
        p['fmt'] = 'mp4'
    if 'fmt' in p:
        got.append('Định dạng: ' + next(n for k, n, _ in FORMATS if k == p['fmt']))

    if has(r'\b4k\b', r'2160'):
        p['size'] = '2160'
    elif has(r'tiktok', r'reels?\b', r'\bshorts?\b', r'9[:x/ ]16', r'\bdoc\b', r'video doc', r'vertical', r'portrait'):
        p['size'] = 'vertical'
    elif has(r'\bvuong\b', r'1[:x]1\b', r'instagram'):
        p['size'] = 'square'
    elif has(r'1080', r'full ?hd', r'\bfhd\b'):
        p['size'] = '1080'
    elif has(r'\b720\b', r'\bhd\b'):
        p['size'] = '720'
    if 'size' in p:
        got.append('Cỡ: ' + dict(SIZES)[p['size']])

    m = re.search(r'(?:cat|lay|giu|trich|doan)?\s*tu\s*(?:giay\s*)?' + _T + r'\s*(?:den|toi|-|->)\s*(?:giay\s*)?' + _T, s)
    if m:
        p['start'], p['end'] = tsec(m.group(1)), tsec(m.group(2))
    else:
        m = re.search(r'(?:bo|cat bo|cat|xoa)\s*' + _T + r'\s*(?:dau|dau tien|dau video)', s)
        if m:
            p['start'] = tsec(m.group(1))
        m = re.search(r'(?:lay|giu)\s*' + _T + r'\s*(?:dau|dau tien)', s)
        if m:
            p['start'], p['end'] = 0.0, tsec(m.group(1))
        m = re.search(r'(?:bo|cat bo|cat|xoa)\s*' + _T + r'\s*(?:cuoi|sau cung)', s)
        if m and duration:
            p['end'] = max(0.0, duration - tsec(m.group(1)))
        m = re.search(r'(?:lay|giu)\s*' + _T + r'\s*cuoi', s)
        if m and duration:
            p['start'], p['end'] = max(0.0, duration - tsec(m.group(1))), None
    if p.get('start') is not None or p.get('end') is not None:
        a = fmt_t(p.get('start') or 0)
        b = fmt_t(p['end']) if p.get('end') is not None else 'hết'
        got.append(f'Cắt đoạn {a} → {b}')

    m = re.search(r'(?:nhanh|tang toc|tua nhanh|speed up)\s*(?:gap|len|x)?\s*(\d+(?:[.,]\d+)?)', s) or \
        re.search(r'\bx\s?(\d+(?:[.,]\d+)?)\b', s) or re.search(r'\b(\d+(?:[.,]\d+)?)\s?x\b', s)
    if m:
        p['speed'] = float(m.group(1).replace(',', '.'))
    elif has(r'tua nhanh', r'tang toc', r'nhanh hon'):
        p['speed'] = 2.0
    m2 = re.search(r'(?:cham|slow ?mo|quay cham|lam cham)\s*(?:lai)?\s*(?:gap|di)?\s*(\d+(?:[.,]\d+)?)?\s*(?:lan)?', s)
    if m2 and has(r'cham', r'slow'):
        k = float(m2.group(1).replace(',', '.')) if m2.group(1) else 2.0
        p['speed'] = 1 / max(1.0, k)
    if 'speed' in p:
        p['speed'] = float(min(8.0, max(0.125, p['speed'])))
        got.append(f'Tốc độ ×{p["speed"]:g}')

    if has(r'tat tieng', r'bo tieng', r'\bmute\b', r'khong tieng', r'xoa tieng', r'bo am thanh'):
        p['mute'] = True
        got.append('Tắt tiếng')
    elif has(r'chuan am', r'am luong', r'to tieng', r'deu tieng', r'loudnorm', r'tieng to', r'tieng nho', r'-14'):
        p['loud'] = True
        got.append('Chuẩn âm lượng -14 LUFS')

    if has(r'xoay (?:sang )?trai', r'xoay nguoc chieu'):
        p['rotate'] = 270
    elif has(r'xoay 180', r'lat nguoc', r'dao nguoc', r'lon nguoc'):
        p['rotate'] = 180
    elif has(r'xoay (?:sang )?phai', r'xoay 90', r'\bxoay\b'):
        p['rotate'] = 90
    if p.get('rotate'):
        got.append(f'Xoay {p["rotate"]}°')

    m = re.search(r'(\d{2})\s*(?:fps|hinh)', s)
    if m and int(m.group(1)) in (24, 25, 30, 50, 60):
        p['fps'] = int(m.group(1))
        got.append(f'{p["fps"]} hình/giây')

    sk = level(r'min da', r'lam min', r'lam dep da', r'xoa mun', r'da dep', r'beauty', r'smooth')
    if sk:
        p['skin'] = {1: 30, 2: 55, 3: 85}[sk]
        got.append('Làm mịn da ' + ['', 'nhẹ', 'vừa', 'mạnh'][sk])
    if has(r'sang da', r'trang da', r'da sang', r'da trang'):
        p['skin_light'] = 50
        got.append('Sáng da')
    lg = level(r'keo (?:dai )?chan', r'chan dai', r'dai chan', r'keo dai', r'cao hon', r'long legs?')
    if lg:
        p['legs'] = {1: 30, 2: 55, 3: 85}[lg]
        got.append('Kéo dài chân ' + ['', 'nhẹ', 'vừa', 'mạnh'][lg])

    if has(r'sang hon', r'tang sang', r'sang len', r'bot toi', r'qua toi'):
        p['bright'] = 1
        got.append('Sáng hơn')
    elif has(r'toi hon', r'giam sang', r'bot sang', r'qua sang', r'chay sang'):
        p['bright'] = -1
        got.append('Tối hơn')
    if has(r'dam mau', r'ruc', r'tuoi mau', r'mau tuoi', r'mau dep'):
        p['sat'] = 1
        got.append('Màu tươi hơn')
    elif has(r'nhat mau', r'bot mau', r'giam mau'):
        p['sat'] = -1
        got.append('Màu nhạt hơn')
    elif has(r'den trang', r'trang den'):
        p['sat'] = -9
        got.append('Đen trắng')
    return p, got


def _atempo(speed):
    out, s = [], speed
    while s > 2.0:
        out.append('atempo=2.0')
        s /= 2.0
    while s < 0.5:
        out.append('atempo=0.5')
        s /= 0.5
    out.append(f'atempo={s:.4f}')
    return ','.join(out)


def video_filters(p, stab_file=None, preview=False, part=None):
    """part None: cả chuỗi · 'pre': xoay, chống rung, giảm nhiễu (trước khâu xử lý từng khung) · 'post': phần còn lại."""
    if part == 'post':
        return _post_filters(p, preview)
    vf = []
    r = p.get('rotate', 0)
    if r == 90:
        vf.append('transpose=1')
    elif r == 270:
        vf.append('transpose=2')
    elif r == 180:
        vf.append('transpose=1,transpose=1')
    sz = p.get('size', 'keep')
    if sz in ('2160', '1080', '720'):         # thu cỡ TRƯỚC chống rung / giảm nhiễu: 4K -> Full HD nhanh hơn nhiều lần
        w = {'2160': 3840, '1080': 1920, '720': 1280}[sz]
        vf.append(f"scale='if(gt(iw,ih),{w},-2)':'if(gt(iw,ih),-2,{w})':flags=lanczos")
    if p.get('stab') and not preview:
        if stab_file:
            sm = 30 if p['stab'] == 2 else 12
            vf.append(f'vidstabtransform=input={stab_file}:smoothing={sm}:zoom=0:optzoom=2:zoomspeed=0.15:maxshift=-1:interpol=bicubic')
            vf.append('unsharp=5:5:0.6:3:3:0.3')
        else:
            vf.append('deshake')
    d = p.get('denoise', 0)
    if d == 1:
        vf.append('hqdn3d=1.5:1.2:3:2.5')
    elif d == 2:
        vf.append('hqdn3d=3:2.5:6:5')
    elif d >= 3:
        vf.append('nlmeans=s=3.5:p=7:r=9' if preview else 'hqdn3d=5:4:9:8,nlmeans=s=2.5:p=5:r=7')
    if part == 'pre':
        return vf
    return vf + _post_filters(p, preview)


def _post_filters(p, preview=False):
    vf = []
    b, sa = p.get('bright', 0), p.get('sat', 0)
    if b or sa:
        vf.append(f'eq=brightness={0.05 * b:.3f}:gamma={1 + 0.12 * b:.3f}:saturation={0 if sa <= -9 else 1 + 0.25 * sa:.3f}')
    sz = p.get('size', 'keep')
    if sz == 'vertical':
        vf.append("crop='min(iw,ih*9/16)':'min(ih,iw*16/9)',scale=1080:1920:flags=lanczos")
    elif sz == 'square':
        vf.append("crop='min(iw,ih)':'min(iw,ih)',scale=1080:1080:flags=lanczos")
    if p.get('speed', 1.0) != 1.0 and not preview:
        vf.append(f'setpts=PTS/{p["speed"]:.4f}')
    if p.get('fps') and not preview:
        vf.append(f'fps={p["fps"]}')
    return vf


def build(ff, src, dst, p, stab_file=None, has_audio=True):
    """Lệnh ffmpeg (list) cho một video."""
    cmd = [ff, '-y']
    if p.get('start'):
        cmd += ['-ss', f'{p["start"]:.3f}']
    if p.get('end') is not None:
        cmd += ['-to', f'{p["end"]:.3f}']
    cmd += ['-i', src]
    fmt = p.get('fmt', 'mp4')
    if fmt == 'mp3':
        af = [_atempo(p['speed'])] if p.get('speed', 1.0) != 1.0 else []
        if p.get('loud'):
            af.append('loudnorm=I=-14:TP=-1.5:LRA=11')
        return cmd + ['-vn'] + (['-af', ','.join(af)] if af else []) + ['-c:a', 'libmp3lame', '-q:a', '2', dst]
    vf = video_filters(p, stab_file)
    if fmt == 'gif':
        vf += ['fps=15', "scale='min(720,iw)':-2:flags=lanczos"]
        chain = ','.join(vf)
        return cmd + ['-filter_complex', f'[0:v]{chain},split[a][b];[a]palettegen=stats_mode=diff[pl];[b][pl]paletteuse=dither=sierra2_4a',
                      '-an', dst]
    if vf:
        cmd += ['-vf', ','.join(vf)]
    small = p.get('small')
    if fmt == 'h265':
        cmd += ['-c:v', 'libx265', '-crf', '26' if small else '22', '-preset', 'medium', '-tag:v', 'hvc1', '-pix_fmt', 'yuv420p']
    elif fmt == 'prores':
        cmd += ['-c:v', 'prores_ks', '-profile:v', '2', '-pix_fmt', 'yuv422p10le']
    elif fmt == 'webm':
        cmd += ['-c:v', 'libvpx-vp9', '-crf', '32', '-b:v', '0', '-row-mt', '1']
    else:
        cmd += ['-c:v', 'libx264', '-crf', '18', '-preset', 'medium', '-pix_fmt', 'yuv420p']
    if p.get('mute') or not has_audio:
        cmd += ['-an']
    else:
        af = [_atempo(p['speed'])] if p.get('speed', 1.0) != 1.0 else []
        if p.get('loud'):
            af.append('loudnorm=I=-14:TP=-1.5:LRA=11')
        if af:
            cmd += ['-af', ','.join(af)]
        cmd += {'prores': ['-c:a', 'pcm_s16le'], 'webm': ['-c:a', 'libopus', '-b:a', '160k']}.get(fmt, ['-c:a', 'aac', '-b:a', '192k'])
    if fmt in ('mp4', 'h265'):
        cmd += ['-movflags', '+faststart']
    return cmd + [dst]


def pipe_dims(p, inf):
    """Cỡ khung sau phần 'pre' (+ thu cỡ nếu chọn 4K / Full HD / HD)."""
    W, H = inf['width'], inf['height']
    if p.get('rotate') in (90, 270):
        W, H = H, W
    sz = p.get('size', 'keep')
    if sz in ('2160', '1080', '720'):
        t = {'2160': 3840, '1080': 1920, '720': 1280}[sz]
        if W >= H:
            W, H = t, int(round(H * t / W / 2)) * 2
        else:
            W, H = int(round(W * t / H / 2)) * 2, t
    return W - W % 2, H - H % 2


def build_pipe(src, dst, p, inf, stab_file=None):
    """Cho đường xử lý từng khung: (vf giải mã, phần lệnh mã hoá sau '-i pipe:0', (W, H))."""
    W, H = pipe_dims(p, inf)
    pre = video_filters(p, stab_file, part='pre') + [f'scale={W}:{H}:flags=lanczos']
    q = dict(p)
    if q.get('size') in ('2160', '1080', '720'):
        q['size'] = 'keep'
    post = _post_filters(q)
    fmt = p.get('fmt', 'mp4')
    cmd = []
    audio = inf['audio'] and not p.get('mute') and fmt != 'gif'
    if audio:
        if p.get('start'):
            cmd += ['-ss', f'{p["start"]:.3f}']
        if p.get('end') is not None:
            cmd += ['-to', f'{p["end"]:.3f}']
        cmd += ['-i', src]
    if fmt == 'gif':
        vf = post + ['fps=15', "scale='min(720,iw)':-2:flags=lanczos"]
        return ','.join(pre), cmd + ['-filter_complex', f'[0:v]{",".join(vf)},split[a][b];[a]palettegen=stats_mode=diff[pl];[b][pl]paletteuse=dither=sierra2_4a',
                                       '-an', dst], (W, H)
    if post:
        cmd += ['-vf', ','.join(post)]
    cmd += ['-map', '0:v'] + (['-map', '1:a:0'] if audio else [])
    cmd += _vcodec(fmt, p.get('small'))
    cmd += _acodec(fmt, p) if audio else ['-an']
    if fmt in ('mp4', 'h265'):
        cmd += ['-movflags', '+faststart']
    if audio:
        cmd += ['-t', f'{out_duration(p, inf["duration"]):.3f}']
    return ','.join(pre), cmd + [dst], (W, H)


def _vcodec(fmt, small):
    if fmt == 'h265':
        return ['-c:v', 'libx265', '-crf', '26' if small else '22', '-preset', 'medium', '-tag:v', 'hvc1', '-pix_fmt', 'yuv420p']
    if fmt == 'prores':
        return ['-c:v', 'prores_ks', '-profile:v', '2', '-pix_fmt', 'yuv422p10le']
    if fmt == 'webm':
        return ['-c:v', 'libvpx-vp9', '-crf', '32', '-b:v', '0', '-row-mt', '1']
    return ['-c:v', 'libx264', '-crf', '18', '-preset', 'medium', '-pix_fmt', 'yuv420p']


def _acodec(fmt, p):
    af = [_atempo(p['speed'])] if p.get('speed', 1.0) != 1.0 else []
    if p.get('loud'):
        af.append('loudnorm=I=-14:TP=-1.5:LRA=11')
    out = ['-af', ','.join(af)] if af else []
    return out + {'prores': ['-c:a', 'pcm_s16le'], 'webm': ['-c:a', 'libopus', '-b:a', '160k']}.get(fmt, ['-c:a', 'aac', '-b:a', '192k'])


def out_path(src, fmt):
    d = os.path.join(os.path.dirname(src), 'BeVe')
    os.makedirs(d, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    path = os.path.join(d, f'{base}_BeVe.{EXT.get(fmt, "mp4")}')
    if os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(src)):
        path = os.path.join(d, f'{base}_BeVe2.{EXT.get(fmt, "mp4")}')
    return path


def out_duration(p, dur):
    a = p.get('start') or 0
    b = p.get('end') if p.get('end') is not None else dur
    return max(0.1, (b - a) / p.get('speed', 1.0))
