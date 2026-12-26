"""Chép mã nguồn sạch của BePro sang thư mục kho GitHub (mặc định D:\\EDIT VIDEO CLAUDE\\bepro-github).

Chỉ chép những gì được liệt kê ở DUOC: mã, giao diện, logo, phông, tiếng màn trập, bản dịch, giấy phép, hướng dẫn.
KHÔNG chép: mô hình AI (quá lớn cho git: đưa lên trang Releases), gói NVIDIA, môi trường .venv, ảnh mẫu khách,
ảnh so sánh, ghi chú nội bộ (CLAUDE.md, báo cáo, góp ý), công cụ học từ ảnh khách, cấu hình máy, __pycache__.
Chạy lại mỗi lần có bản mới: file thừa trong kho (trừ .git, README, LICENSE...) được xoá cho khớp.
    python tools/xuat_github.py [thư mục kho]
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = sys.argv[1] if len(sys.argv) > 1 else r'D:\EDIT VIDEO CLAUDE\bepro-github'

DUOC = ['app.py', 'bepro.py', 'icons.py', 'requirements-win.txt', 'requirements-mac.txt', 'HUONG-DAN.md',
        'NHAT-KY-PHIEN-BAN.txt', 'apps', 'engine', 'assets', 'presets', 'licenses', 'huong-dan-cai-dat', 'mac',
        'models/licenses',
        'tools/dong_goi.py', 'tools/dong_goi_mac.py', 'tools/dong_goi_ma_nguon_mac.py', 'tools/tao_goi_nvidia.py',
        'tools/tao_huong_dan.py', 'tools/tao_ngon_ngu.py', 'tools/xuat_github.py']
BO = {'__pycache__', '_old_retouch.py'}
GIU = {'.git', 'README.md', 'LICENSE', '.gitignore', '.gitattributes', 'models', 'tools'}      # file riêng của kho, không xoá


def copy(rel):
    src, dst = os.path.join(ROOT, rel), os.path.join(DST, rel)
    if os.path.isdir(src):
        for dp, dns, fns in os.walk(src):
            dns[:] = [d for d in dns if d not in BO]
            for f in fns:
                if f in BO or f.endswith('.pyc'):
                    continue
                s = os.path.join(dp, f)
                d = os.path.join(dst, os.path.relpath(s, src))
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copy2(s, d)
                yield os.path.relpath(d, DST)
    elif os.path.isfile(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        yield rel


def main():
    os.makedirs(DST, exist_ok=True)
    keep = set()
    for rel in DUOC:
        keep |= {os.path.normpath(p) for p in copy(rel)}
    gone = 0
    for dp, dns, fns in os.walk(DST):
        if os.path.relpath(dp, DST).split(os.sep)[0] == '.git':
            continue
        for f in fns:
            rel = os.path.normpath(os.path.relpath(os.path.join(dp, f), DST))
            if rel not in keep and rel.split(os.sep)[0] not in GIU - {'models', 'tools'} and rel not in GIU \
                    and not rel.startswith('models' + os.sep + 'README'):
                os.remove(os.path.join(dp, f))
                gone += 1
    print(f'{len(keep)} file -> {DST} (xoá {gone} file thừa)')


if __name__ == '__main__':
    main()
