"""Gộp bản dịch engine/lang_src/*.json -> engine/lang/<mã>.json (chạy lại mỗi khi thêm / sửa bản dịch).

lang_src/nhom*.json: [[vi, en, zh, ja, ko, th, id, es, fr, de], ...]
lang_src/mau*.json : [[regex tiếng Việt, [en, zh, ja, ko, th, id, es, fr, de]], ...]"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'engine', 'lang_src')
OUT = os.path.join(ROOT, 'engine', 'lang')
CODES = ['en', 'zh', 'ja', 'ko', 'th', 'id', 'es', 'fr', 'de']


def main():
    T = {c: {} for c in CODES}
    P = {c: [] for c in CODES}
    # BeSe: bese_nguon.json = [[vi, en], ...]; bese_dich_*.json = {"chỉ số": [zh, ja, ko, th, id, es, fr, de]}
    # (hoặc 9 giá trị [en, zh, ...] khi nguồn chưa có tiếng Anh)
    src = json.load(open(os.path.join(SRC, 'bese_nguon.json'), encoding='utf-8'))
    for f in sorted(glob.glob(os.path.join(SRC, 'bese_dich_*.json'))):
        for i, vals in json.load(open(f, encoding='utf-8')).items():
            vi, en = src[int(i)]
            if len(vals) == 9:
                en, vals = vals[0], vals[1:]
            assert len(vals) == 8 and en, (f, i)
            for c, t in zip(CODES, [en] + vals):
                T[c][vi] = t
    for f in sorted(glob.glob(os.path.join(SRC, '*.json'))):
        if os.path.basename(f).startswith('bese_'):
            continue
        rows = json.load(open(f, encoding='utf-8'))
        for r in rows:
            if os.path.basename(f).startswith('mau'):
                for c, t in zip(CODES, r[1]):
                    P[c].append([r[0], t])
            else:
                assert len(r) == 10, (f, r[0], len(r))
                for c, t in zip(CODES, r[1:]):
                    T[c][r[0]] = t
    os.makedirs(OUT, exist_ok=True)
    for c in CODES:
        with open(os.path.join(OUT, c + '.json'), 'w', encoding='utf-8') as fh:
            json.dump({'T': T[c], 'P': P[c]}, fh, ensure_ascii=False, indent=0)
    print(len(T['en']), 'câu,', len(P['en']), 'mẫu ->', OUT)


if __name__ == '__main__':
    main()
