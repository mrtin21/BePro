"""BeVe · trợ lý: đọc câu nói tự do của khách ("ghép 6 video này thành 1, chống rung rồi xuất dọc tiktok")
-> kế hoạch các việc (ghép, xử lý) để BeVe tự làm lần lượt.

Hai cách hiểu, đều chạy trên máy, không gửi video đi đâu:
  1. Mô hình ngôn ngữ mã nguồn mở chạy qua Ollama trên máy (Qwen2.5, Llama 3, Gemma...): hiểu câu tự do, nhiều thứ
     tiếng. Chỉ gửi CÂU CHỮ và tên / độ dài video tới Ollama ở 127.0.0.1, không gửi hình.
  2. Không có Ollama: hiểu theo từ khoá (engine/beve_lenh.py + luật ghép ở đây).
Mỗi việc "xử lý" mang một câu lệnh ngắn, đưa qua beve_lenh.parse để ra thông số: cả hai cách dùng chung một bộ đọc
thông số nên kết quả luôn nằm trong những gì BeVe làm được.
"""
import json
import os
import re
import urllib.request

from engine import beve_lenh as L

HOST = os.environ.get('OLLAMA_HOST', 'http://127.0.0.1:11434').rstrip('/')
if not HOST.startswith('http'):
    HOST = 'http://' + HOST
PREFER = ('qwen2.5', 'qwen3', 'qwen2', 'llama3', 'gemma', 'mistral', 'phi')
_MODEL = {}


# ---------------- mô hình ngôn ngữ trên máy ----------------
def model():
    """Tên mô hình Ollama dùng được, hoặc None (không cài / không chạy). Dò một lần."""
    if 'm' not in _MODEL:
        name = None
        try:
            with urllib.request.urlopen(HOST + '/api/tags', timeout=1.5) as r:
                tags = [m['name'] for m in json.load(r).get('models', [])]
            want = os.environ.get('BEVE_LLM')
            if want and want in tags:
                name = want
            else:
                for pre in PREFER:
                    c = sorted((t for t in tags if t.lower().startswith(pre)), key=lambda t: ('7b' not in t, t))
                    if c:
                        name = c[0]
                        break
        except Exception:
            name = None
        _MODEL['m'] = name
    return _MODEL['m']


def warm():
    """Nạp sẵn mô hình vào card (lần đầu mất vài chục giây), gọi khi mở BeVe ở luồng nền."""
    if model():
        try:
            body = json.dumps({'model': model(), 'prompt': '', 'keep_alive': '15m'}).encode()
            urllib.request.urlopen(urllib.request.Request(HOST + '/api/generate', body,
                                                          {'Content-Type': 'application/json'}), timeout=180).read()
        except Exception:
            pass


def reset():
    _MODEL.clear()


SYS = """Bạn là trợ lý của BeVe, phần mềm xử lý video tự động chạy trên máy. Khách gõ yêu cầu tự do; bạn đổi thành
kế hoạch JSON để phần mềm tự làm. CHỈ trả JSON, đúng dạng:
{"tra_loi": "<1-2 câu nói với khách, cùng thứ tiếng khách dùng>",
 "viec": [ ... ]}
Mỗi việc là một trong:
 {"loai": "ghep", "video": "tat_ca" | [số thứ tự], "thu_tu": "danh_sach" | "ten" | "gio_quay" | [số thứ tự theo đúng thứ tự khách muốn],
  "chuyen_canh": "cat" | "mo", "giay_mo": 0.5}
     -> nối nhiều video thành MỘT video. "mo" = hoà tan / mờ dần giữa các đoạn; mặc định "cat" (nối thẳng).
 {"loai": "xu_ly", "video": "tat_ca" | "dang_chon" | "ket_qua" | [số thứ tự], "lenh": "<câu lệnh tiếng Việt ngắn>"}
     -> "ket_qua" = video vừa ghép ở việc trước. "lenh" chỉ dùng các cụm sau (ghép bằng dấu phẩy):
        cắt từ 0:10 đến 1:05 · bỏ 3 giây đầu · bỏ 2 giây cuối · lấy 30 giây đầu · chống rung · chống rung mạnh ·
        giảm nhiễu nhẹ/vừa/mạnh · xuất dọc tiktok · xuất vuông · 4k · full hd · 720 · nhanh gấp 2 · chậm 2 lần ·
        tắt tiếng · chuẩn âm lượng · lấy tiếng mp3 · gif · prores · webm · nhẹ file · xoay phải · xoay trái ·
        xoay 180 · 30 fps · sáng hơn · tối hơn · màu tươi · đen trắng · mịn da · sáng da · kéo dài chân
Quy tắc:
- Khách nói ghép / nối / gộp / join / merge / thành 1 video -> có việc "ghep". Không nói rõ video nào -> "tat_ca".
- Ghép xong mà còn yêu cầu chỉnh (chống rung, xuất dọc...) -> thêm việc "xu_ly" với "video": "ket_qua".
- Không ghép, chỉ chỉnh: "video": "tat_ca" nếu khách nói các / tất cả / mấy video / hết; nói "video 2" -> [2];
  không nói gì -> "dang_chon".
- Số thứ tự video bắt đầu từ 1, theo danh sách bên dưới.
- Câu hỏi (có bao nhiêu video, video nào dài nhất...) -> trả lời trong "tra_loi", "viec": [].
- Yêu cầu BeVe không làm được (chèn nhạc, chèn chữ, phụ đề, hiệu ứng...) -> nói thật trong "tra_loi", không bịa việc.
Ví dụ:
Khách: ghép hết lại thành 1 video rồi xuất dọc cho tiktok
{"tra_loi": "Mình sẽ ghép 6 video theo thứ tự danh sách thành 1 video, rồi xuất bản dọc 9:16.", "viec": [{"loai": "ghep", "video": "tat_ca", "thu_tu": "danh_sach", "chuyen_canh": "cat"}, {"loai": "xu_ly", "video": "ket_qua", "lenh": "xuất dọc tiktok"}]}
Khách: nối video 3, 1, 2 có chuyển cảnh mờ
{"tra_loi": "Mình nối video 3 → 1 → 2, hoà tan 0,5 giây giữa các đoạn.", "viec": [{"loai": "ghep", "video": [3, 1, 2], "thu_tu": [3, 1, 2], "chuyen_canh": "mo", "giay_mo": 0.5}]}
Khách: mấy video này rung quá, chống rung và giảm noise giúp
{"tra_loi": "Mình chống rung và giảm nhiễu cho cả 4 video.", "viec": [{"loai": "xu_ly", "video": "tat_ca", "lenh": "chống rung, giảm nhiễu vừa"}]}
"""


def _ask_llm(text, files, cur):
    lines = []
    for i, (p, inf) in enumerate(files, 1):
        d = f'{L.fmt_t(inf["duration"])}, {inf["width"]}x{inf["height"]}' if inf else 'chưa đọc được'
        lines.append(f'{i}. {os.path.basename(p)} ({d})' + ('  <- đang chọn' if i - 1 == cur else ''))
    user = 'Danh sách video:\n' + ('\n'.join(lines) or '(chưa có video)') + f'\n\nKhách: {text}'
    body = json.dumps({'model': model(), 'stream': False, 'format': 'json', 'keep_alive': '10m',
                       'options': {'temperature': 0.1, 'num_ctx': 4096},
                       'messages': [{'role': 'system', 'content': SYS}, {'role': 'user', 'content': user}]}).encode()
    req = urllib.request.Request(HOST + '/api/chat', body, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.load(r)['message']['content']
    return json.loads(out)


# ---------------- hiểu theo từ khoá (không có mô hình) ----------------
_MERGE = r'\b(ghep|gop|merge|join|combine|concat)\b|\bnoi (lai|het|cac|tat|may|nhung|video|clip|\d)|thanh (1|mot) (video|clip|file)'


def _pick(s, n):
    """Số thứ tự video khách nhắc (1-based), giữ thứ tự khách nói. [] nếu không nhắc."""
    out = []
    for m in re.finditer(r'(?:video|clip|file|so|thu|#)\s*((?:\d+\s*(?:-|den|toi|,|va|\s)\s*)*\d+)', s):
        part = m.group(1)
        for a, b in re.findall(r'(\d+)\s*(?:-|den|toi)\s*(\d+)', part):
            a, b = int(a), int(b)
            rng = range(a, b + 1) if a <= b else range(a, b - 1, -1)
            out += [k for k in rng if k not in out]
        part = re.sub(r'(\d+)\s*(?:-|den|toi)\s*(\d+)', ' ', part)
        out += [int(k) for k in re.findall(r'\d+', part) if int(k) not in out]
    return [k for k in out if 1 <= k <= n]


def _rules(text, files, cur):
    s = L.plain(text)
    n = len(files)
    picked = _pick(s, n)
    viec = []
    merge = re.search(_MERGE, s) is not None
    rest = s
    if merge:
        order = 'danh_sach'
        if re.search(r'theo ten|ten file|a-z|abc', s):
            order = 'ten'
        elif re.search(r'theo (gio|thoi gian|ngay) (quay|chup|tao)|theo thoi gian', s):
            order = 'gio_quay'
        fade = re.search(r'\b(mo dan|hoa tan|chuyen canh|fade|dissolve|mem)\b', s) is not None
        sec = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:s|giay)\s*(?:mo|hoa tan|chuyen)', s)
        viec.append({'loai': 'ghep', 'video': picked or 'tat_ca', 'thu_tu': picked or order,
                     'chuyen_canh': 'mo' if fade else 'cat', 'giay_mo': float(sec.group(1).replace(',', '.')) if sec else 0.5})
        rest = re.sub(r'(?:video|clip|file)\s*(?:\d+\s*(?:-|den|toi|,|va|\s)\s*)*\d+', ' ', s)
    p, got = L.parse(rest)
    if got:
        if merge:
            tgt = 'ket_qua'
        elif picked:
            tgt = picked
        elif re.search(r'tat ca|\bhet\b|cac video|may video|nhung video|ca \d+ video|\ball\b', s) or cur < 0:
            tgt = 'tat_ca'
        else:
            tgt = 'dang_chon'
        viec.append({'loai': 'xu_ly', 'video': tgt, 'lenh': text if not merge else rest})
    return {'tra_loi': '', 'viec': viec}


# ---------------- chung ----------------
def _clean(plan, n, cur):
    """Giữ việc hợp lệ, đổi số thứ tự 1-based -> chỉ số 0-based; gắn thông số cho việc xử lý."""
    out = []
    have_merge = False
    for v in plan.get('viec') or []:
        if not isinstance(v, dict):
            continue
        kind = v.get('loai')

        def idx(x, allow=()):
            if x in allow:
                return x
            if x == 'tat_ca' or x is None:
                return list(range(n))
            if isinstance(x, int):
                x = [x]
            if isinstance(x, list):
                r = []
                for k in x:
                    try:
                        k = int(k) - 1
                    except (TypeError, ValueError):
                        continue
                    if 0 <= k < n and k not in r:
                        r.append(k)
                return r
            return list(range(n))
        if kind == 'ghep':
            vids = idx(v.get('video'))
            order = v.get('thu_tu', 'danh_sach')
            if isinstance(order, list):
                o = [k for k in idx(order) if k in vids]
                vids = o + [k for k in vids if k not in o]
                order = 'danh_sach'
            if len(vids) < 2:
                continue
            try:
                fade = max(0.2, min(2.0, float(v.get('giay_mo') or 0.5)))
            except (TypeError, ValueError):
                fade = 0.5
            out.append({'loai': 'ghep', 'video': vids, 'thu_tu': order if order in ('danh_sach', 'ten', 'gio_quay') else 'danh_sach',
                        'mo': fade if v.get('chuyen_canh') == 'mo' else 0.0})
            have_merge = True
        elif kind == 'xu_ly':
            p, got = L.parse(str(v.get('lenh') or ''))
            if not got:
                continue
            tgt = v.get('video')
            if tgt == 'ket_qua' and not have_merge:
                tgt = 'dang_chon'
            if tgt == 'dang_chon':
                tgt = [cur] if 0 <= cur < n else list(range(n))
            elif tgt != 'ket_qua':
                tgt = idx(tgt)
            if tgt == [] and n:
                continue
            out.append({'loai': 'xu_ly', 'video': tgt, 'p': p, 'hieu': got})
    return out


def understand(text, files, cur=-1):
    """files: [(đường dẫn, info ffprobe hoặc None)], cur: chỉ số video đang chọn.
    -> {'tra_loi': str, 'viec': [...], 'nguon': 'ai' | 'tu_khoa'}"""
    n = len(files)
    if model():
        try:
            plan = _ask_llm(text, files, cur)
            viec = _clean(plan, n, cur)
            picked = [k - 1 for k in _pick(L.plain(text), n)]
            if picked and not any(v['loai'] == 'ghep' for v in viec):
                for v in viec:                     # khách nói rõ "video 2": tin số khách nói hơn mô hình
                    if v['video'] != 'ket_qua':
                        v['video'] = picked
            if viec or (plan.get('tra_loi') and not re.search(_MERGE, L.plain(text)) and not L.parse(text)[1]):
                return {'tra_loi': str(plan.get('tra_loi') or ''), 'viec': viec, 'nguon': 'ai'}
        except Exception:
            reset()
    plan = _rules(text, files, cur)
    return {'tra_loi': '', 'viec': _clean(plan, n, cur), 'nguon': 'tu_khoa'}


def describe(viec, tr=lambda x: x):
    """Kế hoạch bằng lời, từng dòng (tr: hàm dịch của app)."""
    def hieu(g):
        a, sep, b = g.partition(': ')
        return tr(a + sep) + tr(b) if sep else tr(g)
    out = []
    for k, v in enumerate(viec, 1):
        if v['loai'] == 'ghep':
            seq = ' → '.join(str(i + 1) for i in v['video'])
            how = {'ten': tr(' (xếp theo tên file)'), 'gio_quay': tr(' (xếp theo giờ quay)')}.get(v['thu_tu'], '')
            fx = tr(', hoà tan {s} giây giữa các đoạn').format(s=f'{v["mo"]:g}') if v['mo'] else tr(', nối thẳng')
            out.append(f'{k}. ' + tr('Ghép {n} video ({seq}) thành 1 video').format(n=len(v['video']), seq=seq) + how + fx)
        else:
            tgt = tr('video vừa ghép') if v['video'] == 'ket_qua' else \
                (tr('video') + ' ' + ', '.join(str(i + 1) for i in v['video']))
            out.append(f'{k}. {tgt}: ' + ' · '.join(hieu(g) for g in v['hieu']))
    return out


# ---------------- ghép ----------------
def merge_order(paths, how):
    if how == 'ten':
        return sorted(paths, key=lambda p: os.path.basename(p).lower())
    if how == 'gio_quay':
        return sorted(paths, key=lambda p: os.path.getmtime(p))
    return list(paths)


def merge_plan(infos):
    """Cỡ khung và số hình / giây chung: theo chiều (ngang / dọc) của đa số video, cỡ lớn nhất của chiều đó (tối đa
    4K), fps phổ biến nhất (tối đa 60). Video khác cỡ được thu vừa khung, viền đen, không méo."""
    land = sum(1 for i in infos if i['width'] >= i['height'])
    same = [i for i in infos if (i['width'] >= i['height']) == (land * 2 >= len(infos))] or infos
    big = max(same, key=lambda i: i['width'] * i['height'])
    W, H = big['width'], big['height']
    k = min(1.0, 3840 / max(W, H))
    W, H = int(W * k) // 2 * 2, int(H * k) // 2 * 2
    fpss = [round(i['fps'] or 30, 2) for i in infos]
    fps = max(set(fpss), key=fpss.count)
    return W, H, min(60.0, fps)


def merge_cmd(ff, items, dst, fade=0.0, venc=None):
    """items: [(path, info)]. Trả (lệnh ffmpeg, độ dài video ra)."""
    W, H, fps = merge_plan([i for _, i in items])
    cmd = [ff]
    for p, _ in items:
        cmd += ['-i', p]
    durs = [max(0.1, i['duration']) for _, i in items]
    fade = min(fade, min(durs) / 2.5) if fade else 0.0
    fc = []
    n = len(items)
    for k, (p, inf) in enumerate(items):
        fc.append(f'[{k}:v]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,'
                  f'pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={fps:g},format=yuv420p,'
                  f'trim=duration={durs[k]:.3f},setpts=PTS-STARTPTS[v{k}]')
        if inf['audio']:
            fc.append(f'[{k}:a]aresample=48000,aformat=channel_layouts=stereo:sample_fmts=fltp,'
                      f'apad,atrim=duration={durs[k]:.3f},asetpts=PTS-STARTPTS[a{k}]')
        else:
            fc.append(f'anullsrc=r=48000:cl=stereo,atrim=duration={durs[k]:.3f},aformat=sample_fmts=fltp[a{k}]')
    if fade:
        lv, la, off = 'v0', 'a0', 0.0
        for k in range(1, n):
            off += durs[k - 1] - fade
            fc.append(f'[{lv}][v{k}]xfade=transition=fade:duration={fade:.3f}:offset={off:.3f}[xv{k}]')
            fc.append(f'[{la}][a{k}]acrossfade=d={fade:.3f}:c1=tri:c2=tri[xa{k}]')
            lv, la = f'xv{k}', f'xa{k}'
        vout, aout = lv, la
        total = sum(durs) - fade * (n - 1)
    else:
        fc.append(''.join(f'[v{k}][a{k}]' for k in range(n)) + f'concat=n={n}:v=1:a=1[vo][ao]')
        vout, aout = 'vo', 'ao'
        total = sum(durs)
    cmd += ['-filter_complex', ';'.join(fc), '-map', f'[{vout}]', '-map', f'[{aout}]']
    cmd += venc or ['-c:v', 'libx264', '-crf', '18', '-preset', 'medium', '-pix_fmt', 'yuv420p']
    cmd += ['-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', dst]
    return cmd, total


def merge_path(paths):
    d = os.path.join(os.path.dirname(paths[0]), 'BeVe')
    os.makedirs(d, exist_ok=True)
    base = os.path.splitext(os.path.basename(paths[0]))[0]
    k = 1
    while True:
        dst = os.path.join(d, f'{base}_ghep{len(paths)}video' + (f'_{k}' if k > 1 else '') + '.mp4')
        if not os.path.exists(dst):
            return dst
        k += 1
