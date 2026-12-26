"""Sinh hướng dẫn cài đặt (Windows + macOS) cho từng phần mềm của bộ BePro -> huong-dan-cai-dat/<Tên>.txt

Chạy: .venv/Scripts/python.exe -X utf8 tools/tao_huong_dan.py
Sửa nội dung ở đây rồi chạy lại; tools/dong_goi.py và tools/dong_goi_mac.py chép file tương ứng vào gói.
"""
import os
import sys

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SRC)
from engine.version import VERSION  # noqa: E402

OUT = os.path.join(SRC, 'huong-dan-cai-dat')

APPS = {
    'BeSe': dict(vi='sửa ảnh chân dung bằng AI', en='AI portrait retouching',
                 dung_vi=['Kéo thả ảnh hoặc thư mục ảnh (JPG, PNG, TIFF, HEIC, RAW) vào cửa sổ.',
                          'Bấm ✦ BeSe để tự chỉnh (chọn mức Nhẹ / Vừa / Đậm), kéo thêm thanh nếu muốn.',
                          'Bấm Xuất. Ảnh nằm trong thư mục con "BeSe" cạnh ảnh gốc.'],
                 dung_en=['Drag photos or a folder (JPG, PNG, TIFF, HEIC, RAW) into the window.',
                          'Click ✦ BeSe (Light / Medium / Strong), fine-tune the sliders if you like.',
                          'Click Export. Photos go to the "BeSe" subfolder next to the originals.'],
                 ram=8, size='800 MB', ff=False),
    'BeMe': dict(vi='dàn maket bộ ảnh dự thi', en='contest photo-series layouts',
                 dung_vi=['Thêm 2–12 ảnh của bộ ảnh, kéo để đổi thứ tự, bấm đúp để chọn ảnh chính.',
                          'Nhập tiêu đề, tác giả, mô tả; chọn khổ giấy, màu nền, phương án bố cục.',
                          'Xuất JPG / PDF để in, hoặc "Xuất ảnh nộp online" theo cỡ ban tổ chức yêu cầu.'],
                 dung_en=['Add 2–12 photos of the series, drag to reorder, double-click to pick the main photo.',
                          'Enter title, author, description; choose paper size, background and layout.',
                          'Export JPG / PDF for print, or "Export for online submission" at the required size.'],
                 ram=4, size='400 MB', ff=False),
    'BeWe': dict(vi='ảnh động vật hoang dã: khử nhiễu AI, timelapse khoá mắt', en='wildlife photos: AI denoise, eye-locked timelapse',
                 dung_vi=['Thả thư mục ảnh vào cửa sổ (RAW: ARW, CR3, NEF, DNG… và JPG, TIFF, HEIC).',
                          'Chỉnh ảnh ở cột phải rồi "Xuất ảnh này" / "Xuất tất cả".',
                          'Timelapse: "◎ Chấm mắt con vật", bấm vào mắt trên ảnh, rồi "▶ Tạo timelapse".'],
                 dung_en=['Drop a photo folder into the window (RAW: ARW, CR3, NEF, DNG… and JPG, TIFF, HEIC).',
                          'Adjust in the right panel, then "Export this photo" / "Export all".',
                          'Timelapse: "◎ Mark the animal\'s eye", click the eye, then "▶ Make timelapse".'],
                 ram=8, size='750 MB', ff=True),
    'BeLe': dict(vi='ảnh phong cảnh: cứu sáng, trời, khử nhiễu, HDR, cân chân trời', en='landscape photos: light recovery, sky, denoise, HDR, horizon',
                 dung_vi=['Thả ảnh hoặc thư mục ảnh vào cửa sổ.',
                          'Bấm ✦ Tự động hoặc kéo các thanh Sáng, Trời, Chi tiết; ghép HDR khi có loạt ảnh bù trừ sáng.',
                          'Xuất: ảnh nằm trong thư mục con "BeLe" cạnh ảnh gốc.'],
                 dung_en=['Drop photos or a folder into the window.',
                          'Click ✦ Auto or use the Light, Sky, Detail sliders; merge HDR from a bracketed set.',
                          'Export: photos go to the "BeLe" subfolder next to the originals.'],
                 ram=8, size='600 MB', ff=False),
    'BeVe': dict(vi='xử lý video tự động: gõ yêu cầu, BeVe tự làm', en='automatic video fixing: type what you want',
                 dung_vi=['Thả video vào cửa sổ (MP4, MOV, MKV…).',
                          'Gõ yêu cầu (ví dụ: "chống rung vừa, làm mịn da nhẹ, cắt 0:05 → 0:20, xuất 4K") hoặc bấm các nút sẵn.',
                          'Bấm Xuất: video nằm trong thư mục con "BeVe" cạnh video gốc.'],
                 dung_en=['Drop a video into the window (MP4, MOV, MKV…).',
                          'Use the buttons (stabilise, smooth skin, trim, format, size…); typed commands are in Vietnamese for now.',
                          'Click Export: the video goes to the "BeVe" subfolder next to the original.'],
                 ram=8, size='800 MB', ff=True),
    'BePro': dict(vi='cả bộ: BeSe, BeMe, BeWe, BeLe, BeVe trong một ứng dụng', en='the whole suite: BeSe, BeMe, BeWe, BeLe, BeVe in one app',
                  dung_vi=['Mở BePro: trang chủ hỏi "Hôm nay bạn muốn làm gì?".',
                           'Bấm một việc, hoặc thả cả thư mục ảnh / video vào, BePro tự mở đúng phần mềm.',
                           'File xuất nằm trong thư mục con mang tên phần mềm (BeSe, BeWe, BeLe, BeVe…) cạnh file gốc.'],
                  dung_en=['Open BePro: the home page asks "What do you want to do today?".',
                           'Pick a task, or drop a photo / video folder and BePro opens the right app.',
                           'Output goes to a subfolder named after the app (BeSe, BeWe, BeLe, BeVe…) next to the originals.'],
                  ram=8, size='1,2 GB', ff=True),
}

T = '''{name} {ver} · {vi}
Thuộc bộ BePro · phát triển bởi Lưu Thành Đạt · luuthanhdat.org
Chạy hoàn toàn trên máy, không cần mạng, không gửi ảnh / video ra ngoài. Không ghi đè file gốc.
================================================================================

HƯỚNG DẪN CÀI ĐẶT

A. WINDOWS
--------------------------------------------------------------------------------
Máy cần: Windows 10 hoặc 11, 64-bit · RAM từ {ram} GB (khuyên 16 GB) · trống {size} ổ đĩa.
Có card đồ hoạ (NVIDIA, AMD hay Intel đều được) thì AI chạy nhanh hơn nhiều; không có vẫn chạy.

1. Tải file {name}_v{ver}_Windows.zip.
2. Chuột phải vào file zip > "Extract All…" (Giải nén tất cả) > chọn chỗ để, ví dụ D:\\{name}.
   Đừng mở thẳng trong file zip, phần mềm sẽ thiếu tệp.
3. Mở thư mục vừa giải nén, chạy {name}.exe. Lần đầu mở có thể mất 10–20 giây.
4. Nếu hiện "Windows đã bảo vệ máy tính của bạn": bấm "Thông tin thêm" > "Vẫn chạy".
   (Phần mềm miễn phí, chưa mua chữ ký số của Microsoft nên Windows hỏi lại.)
5. Tạo biểu tượng ngoài màn hình: chuột phải {name}.exe > "Gửi tới" > "Màn hình nền (tạo lối tắt)".
   Windows 11: chuột phải > "Hiển thị thêm tùy chọn" > "Gửi tới".
Gỡ cài đặt: xoá thư mục {name}. Cài đặt riêng nằm trong thư mục đó và %LOCALAPPDATA%\\BePro.
{ff_win}
B. macOS (MacBook, iMac, Mac mini)
--------------------------------------------------------------------------------
Máy cần: macOS 12 Monterey trở lên · chip Apple (M1, M2, M3, M4) hoặc Intel · RAM từ {ram} GB · trống {size}.
Trên chip Apple, AI chạy bằng CoreML (nhanh); máy Intel chạy bằng CPU (chậm hơn).

1. Tải file {name}_v{ver}_macOS.dmg, bấm đúp để mở.
2. Kéo biểu tượng {name} vào thư mục Applications (Ứng dụng) ngay bên cạnh trong cửa sổ đó.
3. Lần đầu mở: vào Applications, CHUỘT PHẢI (hoặc giữ Control + bấm) vào {name} > "Mở" (Open) > "Mở".
   macOS hỏi vì phần mềm miễn phí chưa đăng ký với Apple. Từ lần sau bấm đúp bình thường.
4. Nếu macOS báo "{name} bị hỏng / không mở được" hoặc không có nút Mở:
   Cài đặt hệ thống (System Settings) > Quyền riêng tư & Bảo mật (Privacy & Security) > kéo xuống,
   bấm "Vẫn mở" (Open Anyway) cạnh dòng {name}, rồi nhập mật khẩu máy.
   Cách khác: mở Terminal, gõ đúng dòng dưới rồi Enter:
       xattr -dr com.apple.quarantine /Applications/{name}.app
5. Khi phần mềm hỏi quyền truy cập thư mục (Ảnh, Tài liệu, ổ ngoài): bấm "Cho phép" (OK) để mở được ảnh.
6. Giữ trên Dock: lúc đang mở, chuột phải biểu tượng trên Dock > Tuỳ chọn > "Giữ trên Dock".
Gỡ cài đặt: kéo {name} từ Applications vào Thùng rác. Cài đặt riêng nằm ở
~/Library/Application Support/BePro (xoá nếu muốn sạch hẳn).
Cách 2 (bản chạy từ mã nguồn, khi chưa có file .dmg): giải nén BePro_v{ver}_macOS_ma-nguon.zip,
mở thư mục mac, chuột phải "Cai dat BePro.command" > Mở > Mở. Cần cài Python 3.12 (python.org) và có mạng
một lần để tải thư viện; xong sẽ có đủ 6 app trong ~/Applications. Không xoá thư mục mã nguồn sau khi cài.
{ff_mac}
C. CÁCH DÙNG NHANH
--------------------------------------------------------------------------------
{dung_vi}
Đổi ngôn ngữ: ô 🌐 ở góc trên trang chào (10 thứ tiếng). Phần mềm tự mở lại sau khi đổi.

D. LỖI THƯỜNG GẶP
--------------------------------------------------------------------------------
- Mở lâu lần đầu: bình thường (nạp mô hình AI). Lần sau nhanh hơn.
- Máy yếu, chạy chậm: Cài đặt (bánh răng) > Hiệu năng > "Máy yếu (nhẹ, nhanh)". Ảnh xuất vẫn đủ độ phân giải.
- Không đọc được file RAW đời mới: cài Adobe DNG Converter (miễn phí), phần mềm tự dùng để đọc.
- Góp ý / báo lỗi: thanhdatluu@gmail.com (gửi kèm ảnh chụp màn hình lỗi nếu có).


================================================================================
{name} {ver} · {en} · INSTALLATION GUIDE (English)
Part of BePro · developed by Lưu Thành Đạt · luuthanhdat.org
Runs fully offline; photos and videos never leave your computer. Originals are never overwritten.

WINDOWS (10 / 11, 64-bit, {ram} GB RAM or more, {size} free)
1. Download {name}_v{ver}_Windows.zip, right-click > "Extract All…", e.g. to D:\\{name}.
2. Run {name}.exe from the extracted folder (first start may take 10–20 s).
3. If "Windows protected your PC" appears: click "More info" > "Run anyway".
4. Desktop shortcut: right-click {name}.exe > Send to > Desktop (create shortcut).
Uninstall: delete the {name} folder (settings: that folder and %LOCALAPPDATA%\\BePro).
{ff_win_en}
macOS (12 Monterey or later, Apple Silicon or Intel, {ram} GB RAM or more, {size} free)
1. Download {name}_v{ver}_macOS.dmg, double-click it, drag {name} into Applications.
2. First launch: in Applications, right-click (Control-click) {name} > Open > Open.
3. If macOS says the app is damaged or can't be opened: System Settings > Privacy & Security >
   "Open Anyway" next to {name}; or run in Terminal:  xattr -dr com.apple.quarantine /Applications/{name}.app
4. Allow folder access (Photos, Documents, external drives) when asked.
Uninstall: drag {name} from Applications to the Trash (settings: ~/Library/Application Support/BePro).
{ff_mac_en}
QUICK START
{dung_en}
Language: the 🌐 box at the top of the welcome page (10 languages); the app restarts after switching.
Feedback / bug reports: thanhdatluu@gmail.com
'''

FF_WIN = ('Video (ffmpeg): đã kèm sẵn trong thư mục app\\ffmpeg. Nếu bản tải về không có, tải ffmpeg cho Windows\n'
          '(gyan.dev, bản "essentials"), chép ffmpeg.exe và ffprobe.exe vào thư mục app\\ffmpeg.\n')
FF_MAC = ('Video (ffmpeg): đã kèm sẵn trong app. Nếu báo thiếu ffmpeg: cài Homebrew (brew.sh) rồi gõ trong Terminal:\n'
          '    brew install ffmpeg\n')
FF_WIN_EN = 'Video (ffmpeg) is bundled in app\\ffmpeg; if missing, put ffmpeg.exe + ffprobe.exe there.\n'
FF_MAC_EN = 'Video (ffmpeg) is bundled; if reported missing, install Homebrew (brew.sh) and run: brew install ffmpeg\n'


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, a in APPS.items():
        t = T.format(name=name, ver=VERSION, vi=a['vi'], en=a['en'], ram=a['ram'], size=a['size'],
                     dung_vi='\n'.join(f'{i}. {x}' for i, x in enumerate(a['dung_vi'], 1)),
                     dung_en='\n'.join(f'{i}. {x}' for i, x in enumerate(a['dung_en'], 1)),
                     ff_win=FF_WIN if a['ff'] else '', ff_mac=FF_MAC if a['ff'] else '',
                     ff_win_en=FF_WIN_EN if a['ff'] else '', ff_mac_en=FF_MAC_EN if a['ff'] else '')
        with open(os.path.join(OUT, f'{name}.txt'), 'w', encoding='utf-8-sig') as f:
            f.write(t)
        print(os.path.join(OUT, f'{name}.txt'))


if __name__ == '__main__':
    main()
