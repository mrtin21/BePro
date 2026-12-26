"""Đóng gói BeSe thành bản chạy ngay (portable) cho Windows 10/11 64-bit, không cần cài Python.

python tools/dong_goi.py [thư_mục_ra] [--zip]          gói BeSe lẻ (mặc định C:/Users/Admin/Downloads/BePro-dong-goi)
python tools/dong_goi.py --bewe [--ffmpeg] [--zip]       gói riêng BeWe
python tools/dong_goi.py --bo [--ffmpeg] [--zip]         gói cả bộ BePro (BeSe, BeMe, BeWe, BeLe, BeVe)
python tools/dong_goi.py --bele | --beve [--ffmpeg] | --beme [--zip]   gói riêng BeLe / BeVe / BeMe
(Bản macOS: tools/dong_goi_mac.py, chạy trên máy Mac.)
  --ffmpeg: kèm ffmpeg.exe + ffprobe.exe cho BeVe (bản GPL: phải kèm giấy phép GPL và nơi lấy mã nguồn)

Cấu trúc gói:
  BeSe/
    BeSe.exe            khởi động (tự biên dịch bằng csc.exe có sẵn trong Windows, có icon)
    app/                mã BeSe + models + presets + assets
    runtime/            Python 3.12 + thư viện (bỏ phần Qt không dùng cho nhẹ)
    DOC-TRUOC.txt
Không đưa vào gói: ảnh mẫu của anh (anh-mau), thư mục so sánh, công cụ học, ghi chú phát triển, cấu hình cá nhân.
"""
import os
import re
import shutil
import subprocess
import sys
import zipfile

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_SP = os.path.join(SRC, '.venv', 'Lib', 'site-packages')
PY_HOME = None
with open(os.path.join(SRC, '.venv', 'pyvenv.cfg'), encoding='utf-8') as f:
    for line in f:
        if line.startswith('home'):
            PY_HOME = line.split('=', 1)[1].strip()
sys.path.insert(0, SRC)
from engine.version import VERSION  # noqa: E402
_ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT = _ARGS[0] if _ARGS else r'C:\Users\Admin\Downloads\BePro-dong-goi'
BO = '--bo' in sys.argv                          # gói cả bộ BePro
WE = '--bewe' in sys.argv                        # gói riêng BeWe
# gói riêng BeLe / BeVe / BeMe: tên, file chạy, mô hình AI không cần, mô tả cho DOC-TRUOC
LE_VE_ME = {
    '--bele': ('BeLe', 'apps/bele.py', {'face_parsing_resnet34.onnx', 'rtmpose-m_body7_256x192.onnx', 'bird_eye_pose_v0.onnx',
                                        'birefnet-lite.onnx', 'isnet-general-use.onnx'},
               'ảnh phong cảnh: cứu sáng, trời, khử nhiễu AI, ghép HDR, xoá vật thừa, cân chân trời'),
    '--beve': ('BeVe', 'apps/beve.py', {'birefnet-lite.onnx', 'isnet-general-use.onnx', 'bird_eye_pose_v0.onnx',
                                        'scunet-color-real-384.onnx'},
               'xử lý video tự động: gõ yêu cầu (chống rung, làm mịn da, kéo dài chân, đổi định dạng…), BeVe tự làm'),
    '--beme': ('BeMe', 'apps/beme_dethi.py', None,
               'dàn maket bộ ảnh dự thi: in khổ giấy, PDF, xuất ảnh nộp online'),
}
LVM = next((v for k, v in LE_VE_ME.items() if k in sys.argv), None)
NAME = 'BePro' if BO else 'BeWe' if WE else LVM[0] if LVM else 'BeSe'
ENTRY = 'bepro.py' if BO else 'apps/bewe.py' if WE else LVM[1] if LVM else 'app.py'
ICON = 'icon_BePro.ico' if BO else 'icon_BeWe.ico' if WE else f'icon_{NAME}.ico' if LVM else 'icon.ico'
PKG = os.path.join(OUT, NAME)

APP_FILES = ['app.py', 'icons.py', 'HUONG-DAN.md', 'NHAT-KY-PHIEN-BAN.txt'] + (['bepro.py'] if BO else [])
APP_DIRS = ['engine', 'apps', 'models', 'presets', 'assets', 'licenses']
SKIP_NAMES = {'__pycache__', '_old_retouch.py', 'make_logo.py', 'logo_preview.png', 'logo_bo_BePro.png'}
if not BO:   # gói chỉ có BeSe: bỏ code và logo của BeMe / BePro / các app khác
    SKIP_NAMES |= {'beme_dethi.py', 'maket.py', 'bewe.py', 'bele.py', 'beve.py', 'khung.py', 'dieu_huong.py', 'ffm.py',
                   'beve_lenh.py',
                   *(f'{k}_{n}.{e}' for k, e in (('logo', 'png'), ('icon', 'ico')) for n in ('BeMe', 'BeWe', 'BeLe', 'BeVe', 'BePro'))}
SKIP_MODELS = {'isnet-general-use.onnx'}          # chỉ dùng khi thiếu BiRefNet; gói đã có BiRefNet
if WE:       # gói chỉ có BeWe: bỏ code của app khác + model chân dung (BeWe chỉ cần SCUNet)
    SKIP_NAMES = {'__pycache__', '_old_retouch.py', 'make_logo.py', 'logo_preview.png', 'logo_bo_BePro.png',
                  'beme_dethi.py', 'maket.py', 'bele.py', 'beve.py', 'dieu_huong.py', 'beve_lenh.py',
                  *(f'{k}_{n}.{e}' for k, e in (('logo', 'png'), ('icon', 'ico')) for n in ('BeMe', 'BeLe', 'BeVe', 'BePro'))}
    SKIP_MODELS |= {'birefnet-lite.onnx', 'face_parsing_resnet34.onnx', 'rtmpose-m_body7_256x192.onnx'}
if not (BO or WE or LVM):   # gói BeSe lẻ không cần mô hình nhận diện con vật của BeWe
    SKIP_MODELS |= {'dfine_m_obj2coco.onnx', 'bird_eye_pose_v0.onnx'}
if LVM:      # BeLe / BeVe / BeMe: giữ đủ mã (nhỏ), chỉ bỏ mô hình AI không dùng
    SKIP_NAMES = {'__pycache__', '_old_retouch.py', 'make_logo.py', 'logo_preview.png', 'logo_bo_BePro.png'}
    SKIP_MODELS = LVM[2] if LVM[2] is not None else {f for f in os.listdir(os.path.join(SRC, 'models')) if f.endswith('.onnx')}

# Qt: chỉ giữ phần BeSe dùng (QtCore, QtGui, QtWidgets) + plugin cần cho cửa sổ và đọc ảnh
QT_DLL_KEEP = {'Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll', 'Qt6Svg.dll'}
QT_PYD_KEEP = {'QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd'}
QT_DIR_KEEP = {'plugins', 'support', '__pycache__'}
QT_PLUGIN_KEEP = {'platforms', 'imageformats', 'styles', 'iconengines'}
SP_SKIP = {'sympy', 'mpmath', 'pip', 'setuptools', '_distutils_hack'}   # sympy chỉ dùng khi chuyển đổi mô hình
STD_SKIP = {'site-packages', 'test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', '__pycache__', 'unittest'}
VC_DLLS = ['msvcp140.dll', 'msvcp140_1.dll', 'msvcp140_2.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'concrt140.dll']


def ign(skip):
    def f(d, names):
        return [n for n in names if n in skip or n.endswith('.pyc')]
    return f


def copy_app():
    dst = os.path.join(PKG, 'app')
    os.makedirs(dst)
    for f in APP_FILES:
        shutil.copy2(os.path.join(SRC, f), dst)
    for d in APP_DIRS:
        shutil.copytree(os.path.join(SRC, d), os.path.join(dst, d), ignore=ign(SKIP_NAMES | SKIP_MODELS))
    with open(os.path.join(dst, 'beme_config.json'), 'w', encoding='utf-8') as f:
        f.write('{"lang": "vi", "perf": "auto", "out_dir": ""}')


def copy_runtime():
    rt = os.path.join(PKG, 'runtime')
    os.makedirs(rt)
    for f in os.listdir(PY_HOME):
        p = os.path.join(PY_HOME, f)
        if os.path.isfile(p) and (f.lower().endswith(('.exe', '.dll')) or f == 'LICENSE.txt'):
            if f.lower() in ('python.exe', 'pythonw.exe') or f.lower().endswith('.dll') or f == 'LICENSE.txt':
                shutil.copy2(p, rt)
    shutil.copytree(os.path.join(PY_HOME, 'DLLs'), os.path.join(rt, 'DLLs'), ignore=ign({'__pycache__'}))
    shutil.copytree(os.path.join(PY_HOME, 'Lib'), os.path.join(rt, 'Lib'), ignore=ign(STD_SKIP))
    sp = os.path.join(rt, 'Lib', 'site-packages')
    os.makedirs(sp)
    for n in os.listdir(VENV_SP):
        if n in SP_SKIP or n.split('-')[0] in SP_SKIP or n == '__pycache__':
            continue
        s = os.path.join(VENV_SP, n)
        d = os.path.join(sp, n)
        if n == 'PySide6':
            copy_pyside(s, d)
        elif os.path.isdir(s):
            shutil.copytree(s, d, ignore=ign({'__pycache__', 'tests', 'testing'} if n not in ('numpy',) else {'__pycache__'}))
        else:
            shutil.copy2(s, d)
    # thư viện chạy C++ của Microsoft (được phép phân phối kèm) cho máy bạn bè chưa cài
    for f in VC_DLLS:
        p = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', f)
        if os.path.exists(p) and not os.path.exists(os.path.join(rt, f)):
            shutil.copy2(p, rt)


def copy_pyside(s, d):
    os.makedirs(d)
    for n in os.listdir(s):
        p = os.path.join(s, n)
        if os.path.isdir(p):
            if n == 'plugins':
                for pl in QT_PLUGIN_KEEP:
                    if os.path.isdir(os.path.join(p, pl)):
                        shutil.copytree(os.path.join(p, pl), os.path.join(d, 'plugins', pl))
            elif n in QT_DIR_KEEP:
                shutil.copytree(p, os.path.join(d, n), ignore=ign({'__pycache__'}))
            continue
        low = n.lower()
        if low.endswith('.exe') or low == 'opengl32sw.dll' or low.endswith('.pyi'):
            continue
        if n.startswith('Qt6') and low.endswith('.dll') and n not in QT_DLL_KEEP:
            continue
        if n.startswith('Qt') and low.endswith('.pyd') and n not in QT_PYD_KEEP:
            continue
        shutil.copy2(p, d)


LAUNCHER = r'''
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
[assembly: System.Reflection.AssemblyTitle("NAME")]
[assembly: System.Reflection.AssemblyProduct("NAME - bo BePro")]
[assembly: System.Reflection.AssemblyCompany("Luu Thanh Dat")]
[assembly: System.Reflection.AssemblyCopyright("(c) 2026 Luu Thanh Dat")]
[assembly: System.Reflection.AssemblyVersion("VER.0")]
class BeSeLauncher {
    [STAThread]
    static void Main(string[] args) {
        string d = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(d, "runtime", "pythonw.exe");
        string app = Path.Combine(d, "app", "ENTRY");
        if (!File.Exists(py) || !File.Exists(app)) {
            MessageBox.Show("Thiếu tệp của NAME. Hãy giải nén lại toàn bộ thư mục NAME rồi chạy NAME.exe.", "NAME");
            return;
        }
        string a = "-E -s \"" + app + "\"";
        foreach (string x in args) a += " \"" + x + "\"";
        ProcessStartInfo p = new ProcessStartInfo(py, a);
        p.WorkingDirectory = Path.Combine(d, "app");
        p.UseShellExecute = false;
        try { Process.Start(p); }
        catch (Exception e) { MessageBox.Show("Không mở được NAME: " + e.Message, "NAME"); }
    }
}
'''


def build_launcher():
    csc = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'Microsoft.NET', 'Framework64', 'v4.0.30319', 'csc.exe')
    cs = os.path.join(OUT, 'BeSeLauncher.cs')
    with open(cs, 'w', encoding='utf-8-sig') as f:
        f.write(LAUNCHER.replace('VER', VERSION).replace('ENTRY', ENTRY).replace('NAME', NAME))
    exe = os.path.join(PKG, f'{NAME}.exe')
    r = subprocess.run([csc, '/nologo', '/target:winexe', '/codepage:65001', '/out:' + exe,
                        '/win32icon:' + os.path.join(SRC, 'assets', ICON), cs], capture_output=True, text=True)
    os.remove(cs)
    if r.returncode != 0:
        raise SystemExit(f'Lỗi biên dịch {NAME}.exe:\n' + r.stdout + r.stderr)


README = '''BeSe {ver} - sửa ảnh chân dung bằng AI, chạy hoàn toàn trên máy (không cần mạng)
Thuộc bộ phần mềm BePro. Phát triển bởi Lưu Thành Đạt · luuthanhdat.org

CÁCH DÙNG
1. Giải nén cả thư mục BeSe ra một chỗ (ví dụ D:\\BeSe). Đừng chạy thẳng trong file nén.
2. Mở BeSe.exe. Lần đầu mở có thể mất 10-20 giây.
3. Kéo thả ảnh hoặc thư mục ảnh (JPG, PNG, TIFF, HEIC, RAW máy ảnh) vào cửa sổ.
4. Bấm ✦ BeSe để tự chỉnh, kéo thêm các thanh tùy ý, rồi Xuất.
   Ảnh xuất nằm trong thư mục con "BeSe" cạnh ảnh gốc. Ảnh gốc không bao giờ bị sửa.
Muốn có biểu tượng ngoài màn hình: chuột phải BeSe.exe > Gửi tới > Màn hình nền (tạo lối tắt).

MÁY CẦN
- Windows 10/11 64-bit, RAM từ 8 GB (khuyên 16 GB).
- Có card đồ hoạ (NVIDIA, AMD, Intel đều được) thì AI chạy nhanh hơn nhiều; không có vẫn chạy, chậm hơn.
- Windows có thể hỏi "Windows đã bảo vệ máy tính của bạn": bấm "Thông tin thêm" > "Vẫn chạy"
  (vì BeSe chưa mua chữ ký số của Microsoft).

QUYỀN RIÊNG TƯ
- Mọi ảnh được xử lý ngay trên máy của bạn, kể cả các tính năng AI. BeSe không gửi ảnh hay dữ liệu
  nào ra internet, không có tài khoản, không thu thập thông tin cá nhân, không theo dõi cách dùng.
- Không dùng BeSe để làm giả, mạo danh, bôi nhọ người khác hay tạo nội dung pháp luật cấm.
Đọc đầy đủ: DIEU-KHOAN-SU-DUNG.txt (điều khoản sử dụng và quyền riêng tư, có bản tiếng Anh).

Đây là bản dùng thử. Góp ý gửi anh Đạt: 0936 606 063.
GÓP Ý\n- Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về\n  thanhdatluu@gmail.com\n\nMã nguồn mở và mô hình AI được dùng: THIRD-PARTY-NOTICES.txt và thư mục app\\licenses.
'''


README_BO = '''BePro {ver} - bộ phần mềm ảnh và video AI chạy hoàn toàn trên máy (không cần mạng)
Phát triển bởi Lưu Thành Đạt · luuthanhdat.org

TRONG BỘ
  BeSe  sửa ảnh chân dung          BeMe  maket bộ ảnh dự thi
  BeWe  ảnh động vật hoang dã       BeLe  ảnh phong cảnh
  BeVe  xử lý video tự động (gõ yêu cầu, BeVe tự làm)

CÁCH DÙNG
1. Giải nén cả thư mục BePro ra một chỗ (ví dụ D:\\BePro). Đừng chạy thẳng trong file nén.
2. Mở BePro.exe. Trang chủ hỏi "Hôm nay bạn muốn làm gì?": bấm một việc,
   hoặc thả cả thư mục ảnh / video vào, BePro tự mở đúng phần mềm.
   Thả thư mục lên biểu tượng BePro.exe cũng được.
3. Ảnh / video xuất nằm trong thư mục con mang tên phần mềm (BeSe, BeWe, BeLe, BeVe…) cạnh file gốc.
   File gốc không bao giờ bị sửa.

MÁY CẦN
- Windows 10/11 64-bit, RAM từ 8 GB (khuyên 16 GB). Có card đồ hoạ thì AI chạy nhanh hơn nhiều.
- Windows có thể hỏi "Windows đã bảo vệ máy tính của bạn": bấm "Thông tin thêm" > "Vẫn chạy".
{ff}
QUYỀN RIÊNG TƯ
- Mọi ảnh, video được xử lý ngay trên máy của bạn. BePro không gửi gì ra internet, không có tài khoản,
  không thu thập thông tin cá nhân. Đọc đầy đủ: DIEU-KHOAN-SU-DUNG.txt.
GÓP Ý\n- Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về\n  thanhdatluu@gmail.com\n\nMã nguồn mở và mô hình AI được dùng: THIRD-PARTY-NOTICES.txt và thư mục app\\licenses.
'''


README_APP = '''{name} {ver} - {desc}
Chạy hoàn toàn trên máy, không cần mạng. Thuộc bộ BePro · phát triển bởi Lưu Thành Đạt · luuthanhdat.org

CÁCH DÙNG
1. Giải nén cả thư mục {name} ra một chỗ (ví dụ D:\\{name}). Đừng chạy thẳng trong file nén.
2. Mở {name}.exe, kéo thả ảnh / video hoặc cả thư mục vào cửa sổ.
3. File xuất nằm trong thư mục con "{name}" cạnh file gốc. File gốc không bao giờ bị sửa.
Hướng dẫn cài đặt chi tiết (Windows và Mac): HUONG-DAN-CAI-DAT.txt

MÁY CẦN
- Windows 10/11 64-bit, RAM từ 8 GB (khuyên 16 GB). Có card đồ hoạ thì AI chạy nhanh hơn nhiều.
- Windows có thể hỏi "Windows đã bảo vệ máy tính của bạn": bấm "Thông tin thêm" > "Vẫn chạy".
{ff}
QUYỀN RIÊNG TƯ
- Mọi file được xử lý ngay trên máy của bạn. {name} không gửi gì ra internet, không có tài khoản.
  Đọc đầy đủ: DIEU-KHOAN-SU-DUNG.txt.
GÓP Ý\n- Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về\n  thanhdatluu@gmail.com\n\nMã nguồn mở và mô hình AI được dùng: THIRD-PARTY-NOTICES.txt và thư mục app\\licenses.
'''


README_WE = '''BeWe {ver} - ảnh động vật hoang dã bằng AI, chạy hoàn toàn trên máy (không cần mạng)
Thuộc bộ BePro · phát triển bởi Lưu Thành Đạt · luuthanhdat.org

BeWe LÀM GÌ
- Khử nhiễu AI ảnh ISO cao, tái tạo nét lông / lông vũ, làm nét, cứu sáng. Xuất JPG / TIFF.
- TIMELAPSE KHOÁ MẮT: loạt ảnh chụp liên tục -> video. Chấm mắt con vật trên một ảnh, BeWe dò mắt qua
  cả loạt và giữ mắt đứng yên suốt video. Ra bản ngang 4K và bản dọc 9:16, 12 ảnh / giây,
  khử nhiễu video, mỗi ảnh một tiếng màn trập.

CÁCH DÙNG
1. Giải nén cả thư mục BeWe ra một chỗ (ví dụ D:\\BeWe). Đừng chạy thẳng trong file nén.
2. Mở BeWe.exe, thả thư mục ảnh vào cửa sổ (đọc được RAW: ARW, CR3, NEF, DNG… và JPG, TIFF, HEIC).
3. Chỉnh ảnh ở cột phải rồi bấm "Xuất ảnh này" / "Xuất tất cả".
   Timelapse: bấm "◎ Chấm mắt con vật", bấm vào mắt trên ảnh, rồi "▶ Tạo timelapse".
   Chim quay đầu hay khuất thì chấm thêm ở ảnh đó cho chuẩn.
4. Ảnh và video xuất nằm trong thư mục con "BeWe" cạnh ảnh gốc. Ảnh gốc không bao giờ bị sửa.

MÁY CẦN
- Windows 10/11 64-bit, RAM từ 8 GB (khuyên 16 GB). Có card đồ hoạ thì AI chạy nhanh hơn nhiều.
- Windows có thể hỏi "Windows đã bảo vệ máy tính của bạn": bấm "Thông tin thêm" > "Vẫn chạy".

QUYỀN RIÊNG TƯ
- Mọi ảnh được xử lý ngay trên máy của bạn. BeWe không gửi gì ra internet, không có tài khoản.
  Đọc đầy đủ: DIEU-KHOAN-SU-DUNG.txt.
GÓP Ý\n- Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về\n  thanhdatluu@gmail.com\n\nMã nguồn mở và mô hình AI được dùng: THIRD-PARTY-NOTICES.txt và thư mục app\\licenses.
'''


def copy_ffmpeg():
    """Kèm ffmpeg (chương trình riêng, gọi qua dòng lệnh) cho BeVe + giấy phép của nó."""
    src = r'C:\ffmpeg\bin'
    dst = os.path.join(PKG, 'app', 'ffmpeg')
    os.makedirs(dst)
    for f in ('ffmpeg.exe', 'ffprobe.exe'):
        shutil.copy2(os.path.join(src, f), dst)
    lic = os.path.join(os.path.dirname(src), 'LICENSE')
    if os.path.exists(lic):
        shutil.copy2(lic, os.path.join(dst, 'LICENSE.txt'))
    with open(os.path.join(dst, 'NGUON.txt'), 'w', encoding='utf-8-sig') as fo:
        fo.write(FF_NOTE)


FF_NOTE = '''ffmpeg / ffprobe ''' + '''(bản dựng "essentials" của gyan.dev, có libx264, libx265, vid.stab, lame, opus…)
Giấy phép / Licence: GNU GPL v3 (toàn văn: LICENSE.txt trong thư mục này và app\\licenses\\texts\\GPL-3.0.txt).
Mã nguồn / Source code:
  ffmpeg:      https://ffmpeg.org/releases/  ·  https://github.com/FFmpeg/FFmpeg
  bản dựng:    https://www.gyan.dev/ffmpeg/builds/  (danh sách thư viện và phiên bản đi kèm từng bản dựng)
BePro chỉ gọi ffmpeg như một chương trình riêng qua dòng lệnh, không nhúng mã ffmpeg vào phần mềm.
Có thể thay ffmpeg.exe / ffprobe.exe bằng bản ffmpeg khác bất kỳ.
BePro calls ffmpeg only as a separate program via the command line; ffmpeg code is not part of BePro.
You may replace ffmpeg.exe / ffprobe.exe with any other ffmpeg build.
'''


def copy_licenses():
    """Điều khoản + ghi nhận bên thứ ba ra ngoài cùng; giấy phép gốc của từng thư viện Python vào app\\licenses\\packages."""
    lic = os.path.join(SRC, 'licenses')
    for f in ('DIEU-KHOAN-SU-DUNG.txt', 'THIRD-PARTY-NOTICES.txt'):
        with open(os.path.join(lic, f), encoding='utf-8') as fi, open(os.path.join(PKG, f), 'w', encoding='utf-8-sig') as fo:
            t = fi.read()
            if WE and f == 'THIRD-PARTY-NOTICES.txt':
                t = t.replace('BeSe 1.0 · PHẦN MỀM', 'BeWe 1.0 (thuộc bộ BePro) · PHẦN MỀM', 1)
                t += ('\n\nGói BeWe chỉ kèm mô hình scunet-color-real-384.onnx, dfine_m_obj2coco.onnx, bird_eye_pose_v0.onnx và face_detection_yunet; '
                      'các mô hình chân dung nêu ở mục 2 không có trong gói này.\nThe BeWe package ships only the SCUNet, '
                      'D-FINE, eye-pose and YuNet models; the portrait models listed in section 2 are not included.\n')
            if LVM and f == 'THIRD-PARTY-NOTICES.txt':
                t = t.replace('BeSe 1.0 · PHẦN MỀM', f'{NAME} (thuộc bộ BePro) · PHẦN MỀM', 1)
            if BO and f == 'THIRD-PARTY-NOTICES.txt':
                t = t.replace('BeSe 1.0 · PHẦN MỀM', 'BePro 1.0 (BeSe, BeMe, BeWe, BeLe, BeVe) · PHẦN MỀM', 1)
            fo.write(t)
    pk = os.path.join(PKG, 'app', 'licenses', 'packages')
    sp = os.path.join(PKG, 'runtime', 'Lib', 'site-packages')
    shipped = {n.lower() for n in os.listdir(sp)}
    for d in os.listdir(VENV_SP):
        if not d.endswith('.dist-info'):
            continue
        name = d.split('-')[0]
        if name.lower() not in shipped and name.lower().replace('_', '-') not in shipped and \
                not any(x.startswith(name.lower().split('_')[0]) for x in shipped):
            continue
        if name.split('_')[0] in SP_SKIP or name in ('pyside6_addons', 'pyside6_pdf', 'pyside6_webengine'):
            continue
        src = os.path.join(VENV_SP, d)
        for r, _, fs in os.walk(src):
            for f in fs:
                if re.match(r'(?i)(licen[cs]e|copying|notice|authors|thirdpartynotices)', f):
                    os.makedirs(os.path.join(pk, name), exist_ok=True)
                    shutil.copy2(os.path.join(r, f), os.path.join(pk, name, f))
    # giấy phép nằm trong thư mục gói (không nằm ở dist-info)
    for mod, files in (('cv2', ['LICENSE.txt', 'LICENSE-3RD-PARTY.txt']), ('onnxruntime', ['LICENSE', 'ThirdPartyNotices.txt']),
                       ('rawpy', [])):
        for f in files:
            p = os.path.join(VENV_SP, mod, f)
            if os.path.exists(p):
                os.makedirs(os.path.join(pk, mod), exist_ok=True)
                shutil.copy2(p, os.path.join(pk, mod, f))


def main():
    if os.path.exists(PKG):
        shutil.rmtree(PKG)
    os.makedirs(PKG)
    print('chép mã...'); copy_app()
    print('chép Python + thư viện...'); copy_runtime()
    print(f'làm {NAME}.exe...'); build_launcher()
    ff = (BO or WE or NAME == 'BeVe') and '--ffmpeg' in sys.argv
    if ff:
        print('chép ffmpeg...'); copy_ffmpeg()
    with open(os.path.join(PKG, 'DOC-TRUOC.txt'), 'w', encoding='utf-8-sig') as f:
        if LVM:
            f.write(README_APP.format(name=NAME, ver=VERSION, desc=LVM[3], ff='' if ff or NAME != 'BeVe' else
                    '- BeVe cần ffmpeg: đặt ffmpeg.exe và ffprobe.exe vào thư mục app\\ffmpeg (hoặc cài ffmpeg vào máy).\n'))
        elif WE:
            f.write(README_WE.format(ver=VERSION))
        elif BO:
            f.write(README_BO.format(ver=VERSION, ff='' if ff else
                    '- BeVe cần ffmpeg: đặt ffmpeg.exe và ffprobe.exe vào thư mục app\\ffmpeg (hoặc cài ffmpeg vào máy).\n'))
        else:
            f.write(README.format(ver=VERSION))
    g = os.path.join(SRC, 'huong-dan-cai-dat', f'{NAME}.txt')       # hướng dẫn cài Windows + Mac
    if os.path.exists(g):
        with open(g, encoding='utf-8-sig') as fi:                # số phiên bản điền lúc đóng gói, không ghi cứng
            txt = fi.read().replace('{VER}', VERSION)
        with open(os.path.join(PKG, 'HUONG-DAN-CAI-DAT.txt'), 'w', encoding='utf-8-sig') as fo:
            fo.write(txt)
    print('chép giấy phép...'); copy_licenses()
    if ff:
        ver = subprocess.run([os.path.join(PKG, 'app', 'ffmpeg', 'ffmpeg.exe'), '-version'], capture_output=True,
                             text=True).stdout.split('\n')[0]
        with open(os.path.join(PKG, 'THIRD-PARTY-NOTICES.txt'), 'a', encoding='utf-8') as fo:
            fo.write('\n\n5. CHƯƠNG TRÌNH ĐI KÈM / BUNDLED PROGRAMS  (thư mục / folder app\\ffmpeg)\n' + '-' * 80 + '\n'
                     + ver + '\n' + FF_NOTE)
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(PKG) for f in fs)
    print(f'gói: {PKG} · {size / 1e6:.0f} MB')
    if '--zip' in sys.argv:
        z = os.path.join(OUT, f'{NAME}_v{VERSION}_Windows.zip')
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for r, _, fs in os.walk(PKG):
                for f in fs:
                    p = os.path.join(r, f)
                    zf.write(p, os.path.relpath(p, OUT))
        print(f'zip: {z} · {os.path.getsize(z) / 1e6:.0f} MB')


if __name__ == '__main__':
    main()
