"""Bản dịch giao diện ngoài Tiếng Việt / English: engine/lang/<mã>.json.

Mỗi file: {"T": {"câu tiếng Việt": "bản dịch"}, "P": [["mẫu regex tiếng Việt", "bản dịch có \\\\1"], ...]}.
Câu không có ở đây thì i18n.tr dùng bản tiếng Anh."""
import json
import os
import re

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lang')
_CACHE = {}


def _load(lang):
    if lang not in _CACHE:
        try:
            with open(os.path.join(_DIR, lang + '.json'), encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            d = {}
        _CACHE[lang] = (d.get('T', {}), [(re.compile(p), r) for p, r in d.get('P', [])])
    return _CACHE[lang]


def get(s, lang):
    """Bản dịch của s sang lang, hoặc None nếu chưa có."""
    T, P = _load(lang)
    if s in T:
        return T[s]
    for pat, rep in P:
        if pat.search(s):
            return pat.sub(rep, s)
    return None
