"""Đóng gói bộ BePro thành ứng dụng macOS (.app + .dmg). CHẠY TRÊN MÁY MAC, không chạy được trên Windows.

Chuẩn bị một lần trên Mac (macOS 12 trở lên, Apple Silicon hoặc Intel):
    1. Cài Python 3.12 từ python.org (bản "macOS 64-bit universal2 installer").
    2. Chép cả thư mục mã nguồn BePro sang Mac (không cần .venv của Windows).
    3. Trong Terminal, đứng ở thư mục mã nguồn:
         python3.12 -m venv .venv-mac
         .venv-mac/bin/pip install -r requirements-mac.txt

Đóng gói:
    .venv-mac/bin/python tools/dong_goi_mac.py BeWe                 một phần mềm (BeSe, BeMe, BeWe, BeLe, BeVe, BePro)
    .venv-mac/bin/python tools/dong_goi_mac.py --tat-ca              cả 6
    thêm --ffmpeg <thư mục có ffmpeg và ffprobe>   kèm ffmpeg cho BeVe / BeWe / BePro (dùng bản dựng TĨNH cho Mac,
                                                   bản Homebrew phụ thuộc thư viện của máy dựng, không chạy ở máy khác)
    thêm --dmg                                     làm thêm file .dmg để gửi (kéo app vào Applications)

Kết quả: dist-mac/<Tên>.app và dist-mac/<Tên>_v<phiên bản>_macOS.dmg
Ứng dụng được ký "ad-hoc" (không có chứng chỉ Apple Developer). Lần đầu mở, macOS sẽ chặn: người dùng
chuột phải vào app > Mở > Mở (xem HUONG-DAN-CAI-DAT). Muốn mở thẳng không bị chặn thì cần tài khoản
Apple Developer (99 USD/năm) để ký và notarize; khi có thì truyền --ky "Developer ID Application: ...".
"""
import os
import shutil
import subprocess
import sys

if sys.platform != 'darwin':
    raise SystemExit('dong_goi_mac.py phải chạy trên máy Mac. Bản Windows dùng tools/dong_goi.py.')

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SRC)
from engine.version import VERSION  # noqa: E402

OUT = os.path.join(SRC, 'dist-mac')
WORK = os.path.join(SRC, 'build-mac')

# tên -> (file chạy, mô hình AI không cần, mô tả ngắn)
APPS = {
    'BeSe': ('app.py', {'dfine_m_obj2coco.onnx', 'bird_eye_pose_v0.onnx', 'isnet-general-use.onnx'},
             'Sửa ảnh chân dung AI'),
    'BeMe': ('apps/beme_dethi.py', 'ALL', 'Maket bộ ảnh dự thi'),
    'BeWe': ('apps/bewe.py', {'birefnet-lite.onnx', 'face_parsing_resnet34.onnx', 'rtmpose-m_body7_256x192.onnx',
                              'isnet-general-use.onnx'}, 'Ảnh động vật hoang dã AI'),
    'BeLe': ('apps/bele.py', {'face_parsing_resnet34.onnx', 'rtmpose-m_body7_256x192.onnx', 'bird_eye_pose_v0.onnx',
                              'birefnet-lite.onnx', 'isnet-general-use.onnx'}, 'Ảnh phong cảnh AI'),
    'BeVe': ('apps/beve.py', {'birefnet-lite.onnx', 'isnet-general-use.onnx', 'bird_eye_pose_v0.onnx',
                              'scunet-color-real-384.onnx'}, 'Xử lý video tự động'),
    'BePro': ('bepro.py', {'isnet-general-use.onnx'}, 'Bộ phần mềm ảnh và video AI offline'),
}
NEED_FFMPEG = {'BeVe', 'BeWe', 'BePro'}
SKIP = {'__pycache__', 'make_logo.py', 'logo_preview.png', 'logo_bo_BePro.png'}


def arg(name):
    if name in sys.argv:
        i = sys.argv.index(name)
        return sys.argv[i + 1] if i + 1 < len(sys.argv) else ''
    return None


def stage_data(name, skip_models):
    """Gom dữ liệu (mô hình, preset, logo, giấy phép, bản dịch) vào một thư mục tạm để PyInstaller chép vào app."""
    st = os.path.join(WORK, name, 'data')
    if os.path.exists(st):
        shutil.rmtree(st)
    os.makedirs(st)
    ign = lambda d, ns: [n for n in ns if n in SKIP or n.endswith('.pyc')]   # noqa: E731
    shutil.copytree(os.path.join(SRC, 'assets'), os.path.join(st, 'assets'), ignore=ign)
    shutil.copytree(os.path.join(SRC, 'licenses'), os.path.join(st, 'licenses'), ignore=ign)
    shutil.copytree(os.path.join(SRC, 'presets'), os.path.join(st, 'presets'), ignore=ign)
    shutil.copytree(os.path.join(SRC, 'engine', 'lang'), os.path.join(st, 'engine', 'lang'))
    md = os.path.join(st, 'models')
    os.makedirs(md)
    for f in os.listdir(os.path.join(SRC, 'models')):
        p = os.path.join(SRC, 'models', f)
        if os.path.isdir(p):
            shutil.copytree(p, os.path.join(md, f))
        elif not (skip_models == 'ALL' and f.endswith('.onnx')) and f not in (skip_models if skip_models != 'ALL' else ()):
            shutil.copy2(p, md)
    for f in ('HUONG-DAN.md', 'NHAT-KY-PHIEN-BAN.txt'):
        if os.path.exists(os.path.join(SRC, f)):
            shutil.copy2(os.path.join(SRC, f), st)
    return st


def build(name, ffdir, sign):
    entry, skip_models, desc = APPS[name]
    st = stage_data(name, skip_models)
    adds = []
    for n in os.listdir(st):
        p = os.path.join(st, n)
        adds += ['--add-data', f'{p}:{n}' if os.path.isdir(p) else f'{p}:.']
    if ffdir and name in NEED_FFMPEG:
        for b in ('ffmpeg', 'ffprobe'):
            adds += ['--add-binary', f'{os.path.join(ffdir, b)}:ffmpeg']
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--windowed', '--clean',
           '--name', name, '--icon', os.path.join(SRC, 'assets', f'icon_{name}.icns'),
           '--osx-bundle-identifier', f'org.luuthanhdat.{name.lower()}',
           '--distpath', OUT, '--workpath', os.path.join(WORK, name, 'pyi'), '--specpath', os.path.join(WORK, name),
           '--paths', SRC, '--collect-submodules', 'engine', '--collect-submodules', 'apps',
           '--hidden-import', 'app', '--hidden-import', 'icons',
           '--exclude-module', 'tkinter', '--exclude-module', 'sympy',
           *adds, os.path.join(SRC, entry)]
    print(' '.join(cmd[:8]), '...')
    subprocess.run(cmd, check=True, cwd=SRC)
    app = os.path.join(OUT, f'{name}.app')
    plist = os.path.join(app, 'Contents', 'Info.plist')
    for k, v in (('CFBundleShortVersionString', VERSION), ('CFBundleVersion', VERSION),
                 ('CFBundleDisplayName', name), ('LSMinimumSystemVersion', '12.0'),
                 ('NSHighResolutionCapable', 'true'), ('NSHumanReadableCopyright', '© 2026 Lưu Thành Đạt · ' + desc)):
        subprocess.run(['plutil', '-replace', k, '-bool' if v == 'true' else '-string', 'YES' if v == 'true' else v, plist],
                       check=False)
    # cho phép thả ảnh / video / thư mục lên biểu tượng app (Dock, Mở bằng)
    doc = ('[{"CFBundleTypeName":"Ảnh, video, thư mục","CFBundleTypeRole":"Editor","LSHandlerRank":"Alternate",'
           '"LSItemContentTypes":["public.image","public.camera-raw-image","public.movie","public.folder"]}]')
    subprocess.run(['plutil', '-replace', 'CFBundleDocumentTypes', '-json', doc, plist], check=False)
    # ký: ad-hoc nếu không có chứng chỉ (vẫn mở được bằng chuột phải > Mở)
    subprocess.run(['codesign', '--force', '--deep', '--sign', sign or '-', app], check=False)
    print(f'xong: {app}')
    return app


def make_dmg(name, app):
    tmp = os.path.join(WORK, name, 'dmg')
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    os.makedirs(tmp)
    shutil.copytree(app, os.path.join(tmp, f'{name}.app'), symlinks=True)
    os.symlink('/Applications', os.path.join(tmp, 'Applications'))
    g = os.path.join(SRC, 'huong-dan-cai-dat', f'{name}.txt')
    if os.path.exists(g):
        shutil.copy2(g, os.path.join(tmp, 'HUONG-DAN-CAI-DAT.txt'))
    for f in ('DIEU-KHOAN-SU-DUNG.txt', 'THIRD-PARTY-NOTICES.txt'):
        p = os.path.join(SRC, 'licenses', f)
        if os.path.exists(p):
            shutil.copy2(p, tmp)
    dmg = os.path.join(OUT, f'{name}_v{VERSION}_macOS.dmg')
    if os.path.exists(dmg):
        os.remove(dmg)
    subprocess.run(['hdiutil', 'create', '-volname', f'{name} {VERSION}', '-srcfolder', tmp, '-ov', '-format', 'UDZO', dmg],
                   check=True)
    print(f'dmg: {dmg}')


def main():
    names = list(APPS) if '--tat-ca' in sys.argv else [a for a in sys.argv[1:] if a in APPS]
    if not names:
        raise SystemExit(__doc__)
    ffdir = arg('--ffmpeg')
    if ffdir and not all(os.path.exists(os.path.join(ffdir, b)) for b in ('ffmpeg', 'ffprobe')):
        raise SystemExit(f'Không thấy ffmpeg / ffprobe trong {ffdir}')
    sign = arg('--ky')
    os.makedirs(OUT, exist_ok=True)
    for n in names:
        app = build(n, ffdir, sign)
        if '--dmg' in sys.argv:
            make_dmg(n, app)


if __name__ == '__main__':
    main()
