"""Gói mã nguồn BePro cho máy Mac (chạy được trên Windows): BePro_v<phiên bản>_macOS_ma-nguon.zip

Người dùng Mac giải nén, bấm đúp  mac/Cai dat BePro.command  -> tự cài thư viện và tạo 6 app trong ~/Applications.
Dùng để chạy thử trên Mac khi chưa có bản .app / .dmg dựng bằng tools/dong_goi_mac.py.

python tools/dong_goi_ma_nguon_mac.py [thư_mục_ra]      (mặc định C:/Users/Admin/Downloads/BePro-dong-goi)
Không đưa vào gói: ảnh mẫu (anh-mau), so-sanh, .venv, công cụ học, ghi chú phát triển, cấu hình cá nhân.
"""
import os
import sys
import zipfile

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SRC)
from engine.version import VERSION  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else r'C:\Users\Admin\Downloads\BePro-dong-goi'
TOP = f'BePro_v{VERSION}_macOS'
FILES = ['app.py', 'bepro.py', 'icons.py', 'HUONG-DAN.md', 'NHAT-KY-PHIEN-BAN.txt', 'requirements-mac.txt']
DIRS = ['engine', 'apps', 'models', 'presets', 'assets', 'licenses', 'mac', 'huong-dan-cai-dat']
TOOLS = ['dong_goi_mac.py']
SKIP = {'__pycache__', 'lang_src', 'make_logo.py', 'logo_preview.png', 'isnet-general-use.onnx'}


def main():
    os.makedirs(OUT, exist_ok=True)
    z = os.path.join(OUT, f'{TOP}_ma-nguon.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        def add(p, arc, exe=False):
            zi = zipfile.ZipInfo.from_file(p, arc)
            zi.external_attr = ((0o755 if exe else 0o644) | 0o100000) << 16   # giữ quyền chạy cho .command
            zi.compress_type = zipfile.ZIP_DEFLATED
            with open(p, 'rb') as f:
                zf.writestr(zi, f.read())
        for f in FILES:
            add(os.path.join(SRC, f), f'{TOP}/{f}')
        for f in TOOLS:
            add(os.path.join(SRC, 'tools', f), f'{TOP}/tools/{f}')
        for d in DIRS:
            for r, ds, fs in os.walk(os.path.join(SRC, d)):
                ds[:] = [x for x in ds if x not in SKIP]
                for f in fs:
                    if f in SKIP or f.endswith('.pyc'):
                        continue
                    p = os.path.join(r, f)
                    add(p, f'{TOP}/' + os.path.relpath(p, SRC).replace(os.sep, '/'), exe=f.endswith('.command'))
        zf.writestr(f'{TOP}/beme_config.json', '{"lang": "vi", "perf": "auto", "out_dir": ""}')
        zf.writestr(f'{TOP}/DOC-TRUOC-MAC.txt',
                    f'BePro {VERSION} cho macOS (bản chạy từ mã nguồn)\n\n'
                    '1. Giải nén, đặt thư mục ở chỗ cố định (ví dụ trong Tài liệu). Đừng xoá thư mục này sau khi cài.\n'
                    '2. Mở thư mục mac, CHUỘT PHẢI vào "Cai dat BePro.command" > Mở > Mở.\n'
                    '3. Chờ cài thư viện (cần mạng một lần). Xong sẽ có BePro, BeSe, BeMe, BeWe, BeLe, BeVe trong ~/Applications.\n'
                    'Chi tiết: thư mục huong-dan-cai-dat. Góp ý: thanhdatluu@gmail.com\n')
    print(f'zip: {z} · {os.path.getsize(z) / 1e6:.0f} MB')


if __name__ == '__main__':
    main()
