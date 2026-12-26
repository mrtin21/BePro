"""Ngôn ngữ giao diện và cấu hình chung của bộ BePro (beme_config.json cạnh app.py).

Tiếng Việt là gốc. English: bảng EN + PATTERNS bên dưới. Các tiếng khác (中文, 日本語, 한국어, ไทย, Indonesia,
Español, Français, Deutsch): engine/lang_nhieu.py. Câu chưa có bản dịch ở tiếng đó thì hiện tiếng Anh."""
import json
import os
import re

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from .he_may import user_dir as _user_dir   # noqa: E402
CONFIG_FILE = os.path.join(_user_dir(APP_DIR), 'beme_config.json')   # Mac .app: ~/Library/Application Support/BePro
DEFAULT = {'lang': 'vi', 'perf': 'auto', 'out_dir': ''}


def load_config():
    try:
        with open(CONFIG_FILE, encoding='utf-8') as f:
            c = json.load(f)
        return {**DEFAULT, **{k: v for k, v in c.items() if k in DEFAULT}}
    except Exception:
        return dict(DEFAULT)


def save_config(c):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump({**DEFAULT, **c}, f, ensure_ascii=False, indent=2)


LANGS = [('vi', 'Tiếng Việt'), ('en', 'English'), ('zh', '中文 (简体)'), ('ja', '日本語'), ('ko', '한국어'),
         ('th', 'ไทย'), ('id', 'Bahasa Indonesia'), ('es', 'Español'), ('fr', 'Français'), ('de', 'Deutsch')]
LANG = load_config()['lang']
if LANG not in dict(LANGS):
    LANG = 'vi'


EN = {
    # cửa sổ, thanh trên
    'BeSe · sửa ảnh AI offline · phát triển bởi Lưu Thành Đạt': 'BeSe · offline AI photo retouching · developed by Lưu Thành Đạt',
    'Mở thư mục': 'Open folder', 'Mở ảnh': 'Open photos', '↶ Hoàn tác': '↶ Undo', '↷ Làm lại': '↷ Redo',
    'Một chạm tự chỉnh: làm da tự nhiên, mắt sáng, tự cân phơi sáng và màu':
        'One-tap auto: natural skin, bright eyes, balanced exposure and color',
    'Xuất ảnh này': 'Export this', 'Xuất tất cả': 'Export all', 'Hướng dẫn': 'Help', 'Giới thiệu': 'About',
    'Thông tin phần mềm và tác giả': 'Software and author information',
    'Cài đặt': 'Settings', 'Ngôn ngữ, hiệu năng máy': 'Language, performance',
    'Xem: Sau': 'View: After', 'Xem: Trước': 'View: Before', 'Xem: Chia đôi': 'View: Split',
    'JPEG 95%': 'JPEG 95%', 'TIFF 16-bit': 'TIFF 16-bit',
    'Lưu vào: thư mục BeSe': 'Save to: BeSe folder',
    'Lưu vào: BeSe': 'Save to: BeSe',
    'Chọn nơi lưu khác…': 'Save somewhere else…',
    'Ảnh vừa chọn không dùng được: khác người, tư thế đầu khác nhiều, hoặc mắt chưa mở rõ. Hãy chọn tấm chụp liền trước / liền sau.': 'The chosen photo cannot be used: a different person, a very different head pose, or eyes not clearly open. Pick the shot right before or after.',
    'Mở mắt (ghép mắt từ ảnh khác)': 'Open eyes (from another shot)',
    '👁 Mở mắt tự động': '👁 Auto open eyes',
    'Chọn ảnh lấy mắt…': 'Pick eye source…',
    'Tìm tấm cùng loạt chụp có mắt mở của cùng người (cùng tư thế đầu), rồi ghép đôi mắt đó vào ảnh nhắm mắt; tự khớp ánh sáng, màu và độ nét': 'Finds a shot from the same burst where the same person has open eyes (similar head pose) and blends those eyes in; light, color and sharpness are matched',
    'Tự chọn một ảnh khác của cùng người, mắt mở, tư thế đầu gần giống': 'Choose another photo of the same person with open eyes and a similar head pose',
    'Chọn ảnh có mắt mở của cùng người': 'Choose a photo of the same person with open eyes',
    'Cần thêm ảnh cùng loạt chụp (mắt mở) trong danh sách, hoặc bấm "Chọn ảnh lấy mắt…".': 'Add photos from the same burst (eyes open) to the list, or click "Pick eye source…".',
    'Đang tìm ảnh có mắt mở trong cùng loạt chụp…': 'Looking for an open-eye shot in the same burst…',
    'Không mở mắt được cho ảnh này.': 'Could not open the eyes in this photo.',
    'Ảnh này không có khuôn mặt để mở mắt.': 'No face found in this photo.',
    'Không tìm thấy ảnh có mắt mở của người này với tư thế đầu gần giống. Bấm "Chọn ảnh lấy mắt…" để tự chọn ảnh khác.': 'No open-eye shot of this person with a similar head pose was found. Click "Pick eye source…" to choose one.',
    'Áp màu': 'Color looks',
    'Bộ màu': 'Look',
    'Độ đậm bộ màu': 'Look strength',
    'Ánh nắng': 'Sunlight',
    'Hướng nắng': 'Sun direction',
    'Tóc': 'Hair',
    'Tóc bóng mượt': 'Glossy hair',
    'Màu tóc (− đen sâu, + nâu sáng)': 'Hair tone (− deep black, + light brown)',
    'Bóp bụng': 'Slim belly',
    'Tăng chiều cao (ảnh toàn thân)': 'Increase height (full-body)',
    'Không áp màu': 'No look',
    'Trong trẻo': 'Clean & clear',
    'Hàn Quốc sáng': 'Bright Korean',
    'Phim Nhật': 'Japanese film',
    'Nắng vàng ấm': 'Warm golden',
    'Điện ảnh xanh – cam': 'Cinematic teal–orange',
    'Phim cổ điển': 'Vintage film',
    'Cưới pastel': 'Wedding pastel',
    'Kem sữa': 'Creamy',
    'Lạnh trầm': 'Cool moody',
    'Rực rỡ': 'Vivid',
    'Đen trắng tương phản': 'B&W contrast',
    'Đen trắng mềm': 'B&W soft',
    'LUT tự nạp (.cube)…': 'Custom LUT (.cube)…',
    'Trên trái': 'Top left',
    'Trên giữa': 'Top center',
    'Trên phải': 'Top right',
    'Bên trái': 'Left',
    'Bên phải': 'Right',
    'Nạp LUT (.cube)…': 'Load LUT (.cube)…',
    'Dùng bộ màu LUT 3D (.cube) của anh: từ Lightroom, Premiere, DaVinci hoặc mua ngoài': 'Use your own 3D LUT (.cube) from Lightroom, Premiere, DaVinci or a store',
    'Chọn file LUT': 'Choose a LUT file',
    'LUT 3D (*.cube *.CUBE)': '3D LUT (*.cube *.CUBE)',
    'Nạp LUT': 'Load LUT',
    'File LUT này không đọc được (cần file .cube dạng 3D).': 'This LUT file cannot be read (a 3D .cube file is needed).',
    'Lọc ảnh AI': 'AI culling',
    'Xem tất cả': 'Show all',
    'Chỉ ảnh đạt': 'Keepers only',
    'Chỉ ảnh cân nhắc': 'Maybe only',
    'Chỉ ảnh loại': 'Rejects only',
    'Chép ảnh đạt ra thư mục…': 'Copy keepers to folder…',
    'Sao chép (không di chuyển) các ảnh đạt sang thư mục anh chọn': 'Copy (not move) the keepers to a folder you choose',
    'Chấm từng ảnh: nét / mờ, nhắm mắt, quá tối, cháy sáng; gom ảnh chụp liên tiếp và chọn tấm tốt nhất.\nChỉ đánh dấu, không xoá hay di chuyển ảnh nào.': 'Rates every photo: sharp / blurry, closed eyes, too dark, blown highlights; groups burst shots and picks the best.\nOnly marks photos, never deletes or moves them.',
    'Đang lọc ảnh…': 'Culling photos…',
    'Chưa có ảnh để lọc.': 'No photos to cull yet.',
    'Chưa có ảnh đạt để chép.': 'No keepers to copy yet.',
    'Chọn thư mục để chép ảnh đạt': 'Choose a folder for the keepers',
    'Đạt': 'Keep',
    'Cân nhắc': 'Maybe',
    'Loại': 'Reject',
    'mờ / trượt nét': 'blurry / missed focus',
    'hơi mềm nét': 'slightly soft',
    'nhắm / híp mắt': 'eyes closed / squinting',
    'mờ / rung máy': 'blurry / camera shake',
    'quá tối': 'too dark',
    'cháy sáng': 'blown highlights',
    'không đọc được': 'unreadable',
    'Cân phông (đều sáng, sạch nếp)': 'Even backdrop (light, wrinkles)',
    '✦ Tự cân phông': '✦ Auto even backdrop',
    'Tự dò phông studio rồi làm đều sáng, đều màu, xóa nếp nhăn và vết bẩn trên phông': 'Detects a studio backdrop, then evens its light and colour and removes wrinkles and stains',
    'Đang dò phông nền…': 'Checking the backdrop…',
    'Không dò được phông của ảnh này.': 'Could not analyse the backdrop of this photo.',
    'Nền ảnh này không phải phông studio trơn (cảnh ngoài trời, phòng có đồ đạc) nên BeSe không tự cân. Nếu vẫn muốn, kéo thanh "Cân phông" bằng tay.': 'This background is not a plain studio backdrop (outdoors, furnished room), so BeSe did not even it automatically. Drag the "Even backdrop" slider if you still want to.',
    'Tên preset không hợp lệ, hãy đặt tên khác.': 'Invalid preset name, please choose another.',
    'Không lưu được preset (thư mục không cho ghi).': 'Could not save the preset (folder is not writable).',
    'Phát triển bởi Lưu Thành Đạt': 'Developed by Lưu Thành Đạt',
    'Xuất ảnh': 'Export',
    'Xuất hết': 'Export all',
    'Có lỗi nhỏ, BeSe đã ghi vào beme_log.txt. Bạn cứ tiếp tục làm việc.': 'A small error occurred and was logged to beme_log.txt. You can keep working.',
    'Không có ảnh nào BeSe đọc được ở đây (JPG, PNG, TIFF, WebP, HEIC hoặc RAW máy ảnh).': 'No photos BeSe can read here (JPG, PNG, TIFF, WebP, HEIC or camera RAW).',
    'Thư mục con BeSe nằm cạnh ảnh gốc': 'BeSe subfolder next to the originals',
    'Chọn thư mục lưu khác…': 'Choose another folder…',
    'Chọn thư mục lưu ảnh xuất': 'Choose a folder for exported photos',
    'Nơi lưu ảnh xuất': 'Where exported photos are saved',
    'Đang dựng ảnh nét để phóng to…': 'Rendering full detail for zoom…',
    'Không đọc được file này (hỏng hoặc không phải ảnh)': 'Cannot read this file (damaged or not an image)',
    'Đang xuất…': 'Exporting…', 'Dừng': 'Stop', 'Xong': 'Done',
    'BeSe sẵn sàng. Ảnh xuất vào thư mục con BeSe, ảnh gốc không bị thay đổi.':
        'BeSe is ready. Photos are exported to the BeSe subfolder; originals are never changed.',
    'Preset': 'Preset', 'Lưu': 'Save', 'Lưu cài đặt hiện tại thành preset theo gu riêng': 'Save current settings as your own preset',
    'Về mặc định': 'Reset', 'Áp cho tất cả ảnh': 'Apply to all', '— chọn —': '— choose —', 'Mặc định': 'Default',
    'Lưu preset': 'Save preset', 'Tên preset:': 'Preset name:',
    'Bấm đúp vào tên để về mặc định': 'Double-click the name to reset',
    'Kéo thả ảnh hoặc thư mục vào đây\nhoặc bấm "Mở thư mục"': 'Drag photos or a folder here\nor click "Open folder"',
    'ẢNH GỐC': 'ORIGINAL', 'TRƯỚC': 'BEFORE',
    # tab
    'Sáng': 'Light', 'Màu': 'Color', 'Da': 'Skin', 'Nắn': 'Shape', 'Nền': 'Backgr.', 'Cắt': 'Crop', 'Logo': 'Logo',
    # nhóm
    'Cân bằng trắng': 'White balance', 'Ánh sáng': 'Light', 'Hiện diện': 'Presence', 'Đường cong': 'Tone curve',
    'HSL · Sắc độ': 'HSL · Hue', 'HSL · Bão hòa': 'HSL · Saturation', 'HSL · Độ sáng': 'HSL · Luminance',
    'Chỉnh màu 3 vùng': 'Color grading', 'Chi tiết': 'Detail', 'Ống kính': 'Lens', 'Hiệu ứng': 'Effects',
    'Tổng': 'Overall', 'Sáng da': 'Skin glow', 'Mắt · Miệng': 'Eyes · Mouth', 'Nắn mặt': 'Face shaping',
    'Nắn dáng': 'Body shaping', 'Cắt ảnh': 'Crop', 'Watermark': 'Watermark', 'Tự động': 'Auto',
    'Bố cục': 'Composition', 'Nội dung': 'Content',
    # nút / gợi ý trong tab
    '⊕ Chấm điểm trắng': '⊕ Pick white point',
    'Bấm rồi chấm vào chỗ lẽ ra màu trắng/xám (áo trắng, tường xám) để cân trắng (W)':
        'Click, then pick something that should be white/gray (white shirt, gray wall) to set white balance (W)',
    'Cân trắng tự động': 'Auto white balance', 'Ánh sáng tự động': 'Auto light', 'Đặt lại sáng · màu': 'Reset light · color',
    'Thứ tự nên làm: cân trắng → phơi sáng → vùng sáng / vùng tối → điểm trắng / điểm đen → tương phản, đường cong → màu. '
    'File RAW giữ được nhiều chi tiết vùng cháy và vùng tối hơn JPEG.':
        'Suggested order: white balance → exposure → highlights / shadows → whites / blacks → contrast, curve → color. '
        'RAW files keep more highlight and shadow detail than JPEG.',
    'HSL: chỉnh riêng từng màu (vd. Cam + Đỏ cho màu da, Lam cho trời). '
    'Chỉnh màu 3 vùng: chọn màu (độ, 0 đỏ · 30 cam · 60 vàng · 120 lục · 200 lam · 280 tím) rồi tăng độ đậm.':
        'HSL: adjust each color separately (e.g. Orange + Red for skin, Blue for sky). '
        'Color grading: choose a hue (degrees, 0 red · 30 orange · 60 yellow · 120 green · 200 blue · 280 purple), then raise the amount.',
    'Mẹo: 20–40 là tự nhiên. "Chân dài" cần ảnh toàn thân thấy rõ bàn chân.':
        'Tip: 20–40 looks natural. "Longer legs" needs a full-body photo with visible feet.',
    'Lần đầu dùng mục Nền ở mỗi ảnh mất khoảng 6 giây để tách người.':
        'The first background edit on each photo takes about 6 seconds to separate the person.',
    'Lưới hướng dẫn': 'Guide overlay', 'Khung về toàn ảnh': 'Reset crop frame',
    'Kéo trong khung để dời, kéo góc hoặc cạnh để đổi cỡ. Chọn tỉ lệ thì khung giữ đúng tỉ lệ. '
    'Rời tab Cắt để xem ảnh đã cắt. "Áp cho tất cả ảnh" áp tỉ lệ, xoay, lật; khung của từng ảnh giữ riêng.':
        'Drag inside the frame to move it, drag corners or edges to resize. A chosen ratio is kept. '
        'Leave the Crop tab to see the result. "Apply to all" copies ratio, rotation and flip; each photo keeps its own frame.',
    'Chữ watermark': 'Watermark text', 'vd. © Lưu Thành Đạt': 'e.g. © Your Name',
    'Chọn logo PNG…': 'Choose PNG logo…', 'Bỏ logo': 'Remove logo',
    'chưa chọn logo (đang dùng chữ)': 'no logo chosen (using text)', 'chưa chọn ảnh nền': 'no background image chosen',
    'Có logo thì dùng logo, không thì dùng chữ. Logo nên là PNG nền trong suốt. Watermark chỉ in vào ảnh xuất ra, ảnh gốc không đổi.':
        'A logo is used if chosen, otherwise the text. Use a transparent PNG. The watermark is only added to exported photos.',
    'Chọn ảnh nền…': 'Choose background image…', 'Chọn thư mục ảnh': 'Choose photo folder', 'Chọn ảnh': 'Choose photos',
    'Chọn logo': 'Choose logo', 'Chọn ảnh nền': 'Choose background image',
    # thông báo
    'Đã cân trắng tự động.': 'Auto white balance applied.',
    'Đã chỉnh ánh sáng tự động (phơi sáng, tương phản, vùng sáng/tối, điểm trắng/đen).':
        'Auto light applied (exposure, contrast, highlights/shadows, whites/blacks).',
    'Đã đặt lại toàn bộ sáng và màu về 0.': 'All light and color settings reset to 0.',
    'BeSe đã tự chỉnh da, mắt và màu. Kéo thêm tùy ý, Ctrl+Z để hoàn tác.':
        'BeSe adjusted skin, eyes and color. Fine-tune as you like, Ctrl+Z to undo.',
    'Chấm vào chỗ lẽ ra màu trắng hoặc xám trên ảnh để cân trắng.': 'Click something that should be white or gray to set white balance.',
    'Đang xuất…': 'Exporting…', 'Dừng': 'Stop', 'Xuất ảnh': 'Export',
    'Đang tách người khỏi nền (lần đầu mỗi ảnh, khoảng 6 giây)…': 'Separating person from background (first time per photo, about 6 s)…',
    ' · không có mặt người: chỉ chỉnh màu': ' · no faces: color adjustments only',
    ' · RAW của máy ảnh quá mới, đang dùng ảnh JPEG nhúng trong file': ' · RAW from a very new camera, using the embedded JPEG',
    'Đọc RAW máy ảnh mới': 'New camera RAW',
    'Mở trang tải của Adobe': 'Open Adobe download page', 'Để sau': 'Later',
    'Giới thiệu BeSe': 'About BeSe', 'Đóng': 'Close', 'BeSe · Hướng dẫn': 'BeSe · Help',
    'Lỗi: ': 'Error: ',
    '<b>Ảnh này là RAW của máy ảnh quá mới</b> (vd. Sony A7 V) mà bộ đọc RAW tích hợp chưa hỗ trợ, '
    'nên BeSe đang tạm dùng ảnh JPEG nhúng trong file.<br><br>'
    'Cài <b>Adobe DNG Converter</b> (miễn phí, chạy offline) một lần, BeSe sẽ tự dùng nó để đọc RAW đầy đủ. '
    'Cài xong mở lại ảnh là được.':
        '<b>This is a RAW file from a very new camera</b> (e.g. Sony A7 V) that the built-in RAW reader does not support yet, '
        'so BeSe is using the JPEG embedded in the file.<br><br>'
        'Install <b>Adobe DNG Converter</b> (free, works offline) once and BeSe will use it automatically to read the full RAW. '
        'Then reopen the photo.',
    'Cài đặt · Ngôn ngữ, hiệu năng máy': 'Settings · Language, performance',
    # tham số: da / mặt / dáng / nền / cắt / logo
    'Mức làm đẹp (tổng, ±)': 'Beauty level (overall, ±)', 'Xóa mụn / đốm': 'Remove blemishes',
    'Làm mịn da': 'Smooth skin', 'Vân da (− mịn hơn, + rõ hơn)': 'Skin texture (− smoother, + more detail)',
    'Đều màu da': 'Even skin tone', 'Giảm bóng dầu': 'Reduce shine', 'Giảm quầng thâm': 'Reduce dark circles',
    'Cân sáng da (dodge & burn)': 'Dodge & burn', 'Xóa tóc con (sợi vắt qua da)': 'Remove flyaway hair',
    'Giảm bóng trên mặt': 'Soften face shadows', 'Da toàn thân': 'Body skin',
    'Sáng mặt': 'Face light', 'Sáng da (trắng sáng)': 'Skin brightening', 'Hồng hào': 'Rosy glow',
    'Mắt sáng / nét': 'Brighten / sharpen eyes', 'Lòng trắng mắt (tơ máu)': 'Whiten eyes (red veins)',
    'Trắng răng': 'Whiten teeth', 'Màu môi': 'Lip color',
    'Thon mặt': 'Slim face', 'Gọn hàm (V-line)': 'Jawline (V-line)', 'Cằm ngắn ↔ dài': 'Chin shorter ↔ longer',
    'Mắt to': 'Enlarge eyes', 'Mũi gọn': 'Slim nose', 'Thon người': 'Slim body', 'Chân dài (ảnh toàn thân)': 'Longer legs (full body)',
    'Kiểu nền': 'Background', 'Làm mờ nền': 'Blur background', 'Nền sáng ↔ tối': 'Background lighter ↔ darker',
    'Màu nền (bão hòa)': 'Background saturation',
    'Giữ nền gốc': 'Keep original', 'Nền trắng': 'White', 'Nền xám studio': 'Studio gray', 'Nền đen': 'Black',
    'Ảnh nền tự chọn…': 'Custom image…',
    'Tỉ lệ khung': 'Aspect ratio', 'Xoay thẳng (đơn vị 0,1°)': 'Straighten (0.1° steps)', 'Lật ngang': 'Flip horizontal',
    'Gốc / tự do': 'Original / free', '1:1 vuông': '1:1 square', '4:5 dọc (Instagram)': '4:5 portrait (Instagram)',
    '5:4 ngang': '5:4 landscape', '2:3 dọc': '2:3 portrait', '3:2 ngang': '3:2 landscape', '3:4 dọc': '3:4 portrait',
    '4:3 ngang': '4:3 landscape', '9:16 dọc (Story/TikTok)': '9:16 portrait (Story/TikTok)', '16:9 ngang': '16:9 landscape',
    'Không lưới': 'No grid', 'Một phần ba': 'Rule of thirds', 'Đường chéo': 'Diagonals', 'Tỉ lệ vàng': 'Golden ratio',
    'Lưới 4×4': '4×4 grid',
    'Bật watermark': 'Enable watermark', 'Vị trí': 'Position', 'Màu chữ': 'Text color', 'Cỡ (% bề ngang ảnh)': 'Size (% of width)',
    'Độ đậm': 'Opacity', 'Cách mép (%)': 'Margin (%)',
    'Góc dưới phải': 'Bottom right', 'Góc dưới trái': 'Bottom left', 'Giữa dưới': 'Bottom center', 'Góc trên phải': 'Top right',
    'Góc trên trái': 'Top left', 'Giữa trên': 'Top center', 'Chính giữa': 'Center', 'Giữa trái': 'Middle left',
    'Giữa phải': 'Middle right', 'Trắng': 'White', 'Đen': 'Black',
    # tham số: sáng / màu
    'Nhiệt độ màu (lạnh ↔ ấm)': 'Temperature (cool ↔ warm)', 'Sắc (xanh lá ↔ hồng)': 'Tint (green ↔ magenta)',
    'Phơi sáng (±3 EV)': 'Exposure (±3 EV)', 'Tương phản': 'Contrast', 'Vùng sáng': 'Highlights', 'Vùng tối': 'Shadows',
    'Điểm trắng': 'Whites', 'Điểm đen': 'Blacks', 'Kết cấu (texture)': 'Texture', 'Độ trong (clarity)': 'Clarity',
    'Khử ám mờ (dehaze)': 'Dehaze', 'Độ rực (vibrance)': 'Vibrance', 'Bão hòa': 'Saturation',
    'Vùng sáng nhất': 'Highlights', 'Vùng sáng vừa': 'Lights', 'Vùng tối vừa': 'Darks', 'Vùng tối nhất': 'Shadows',
    'Đỏ': 'Red', 'Cam': 'Orange', 'Vàng': 'Yellow', 'Lục': 'Green', 'Lam ngọc': 'Aqua', 'Lam': 'Blue', 'Tím': 'Purple',
    'Hồng': 'Magenta',
    'Vùng tối: màu (độ)': 'Shadows: hue (°)', 'Vùng tối: độ đậm': 'Shadows: amount',
    'Trung tông: màu (độ)': 'Midtones: hue (°)', 'Trung tông: độ đậm': 'Midtones: amount',
    'Vùng sáng: màu (độ)': 'Highlights: hue (°)', 'Vùng sáng: độ đậm': 'Highlights: amount',
    'Cân đối tối ↔ sáng': 'Balance shadows ↔ highlights',
    'Khử nhiễu AI': 'AI denoise', 'Tái tạo chi tiết': 'Detail recovery', 'Đang khử nhiễu AI: ': 'AI denoising: ',
    'Khử nhiễu AI ảnh gốc để phóng to: ': 'AI denoising the full-size photo for zoom: ', 'khử nhiễu AI': 'AI denoise',
    'Làm nét': 'Sharpening', 'Che vùng phẳng khi làm nét': 'Sharpening mask', 'Khử nhiễu hạt (sáng)': 'Luminance noise reduction',
    'Khử nhiễu màu': 'Color noise reduction', 'Bù tối góc ống kính': 'Lens vignetting correction',
    'Khử viền tím / xanh': 'Remove purple / green fringing', 'Viền tối / sáng (sau khi cắt)': 'Post-crop vignette',
    'Hạt film': 'Film grain', 'Đen trắng': 'Black & white',
    # cài đặt
    'Ngôn ngữ': 'Language', 'Hiệu năng': 'Performance', 'Tự động theo máy': 'Automatic',
    'Máy mạnh (nét nhất)': 'Powerful PC (best quality)', 'Máy yếu (nhẹ, nhanh)': 'Low-end PC (light, fast)',
    'Máy của bạn': 'Your computer', 'Mở lại BeSe ngay': 'Restart BeSe now',
    'Cần mở lại BeSe để áp dụng ngôn ngữ / hiệu năng mới.': 'Restart BeSe to apply the new language / performance setting.',
    'Máy yếu: ảnh xem trước nhỏ hơn, tách nền bằng mô hình nhẹ, dùng ít luồng xử lý hơn. Ảnh xuất vẫn đủ độ phân giải gốc.':
        'Low-end: smaller previews, lighter background model, fewer threads. Exported photos keep full resolution.',
    # nút tự động từng mục, đồng bộ (24/12/2026)
    'Mức: Nhẹ': 'Level: Light', 'Mức: Vừa': 'Level: Medium', 'Mức: Đậm': 'Level: Strong',
    'ISO cao: nên tăng Khử nhiễu (mục Chi tiết).': 'High ISO: raise Noise reduction (Detail section).',
    'Chỗ này là da mặt, không dùng làm điểm trắng được. Chấm vào áo trắng, tường, phông xám.': 'This spot is facial skin and cannot be used as a white point. Click a white shirt, wall or grey backdrop.',
    'Trái': 'Left',
    'Phải': 'Right',
    'Sửa ảnh chân dung bằng AI · chạy trên máy, không cần mạng': 'AI portrait retouching · runs on your computer, no internet needed',
    'Một chạm ✦ BeSe: da mịn giữ lỗ chân lông, sáng mặt, mắt, màu chuẩn': 'One tap ✦ BeSe: smooth skin that keeps pores, brighter face, eyes, accurate colour',
    'Đọc RAW mọi hãng máy, JPG, HEIC; khử nhiễu AI ảnh ISO cao': 'Reads RAW from every camera brand, JPG, HEIC; AI denoise for high-ISO photos',
    'Nắn mặt, nắn dáng, tóc, nền, cân phông studio, ánh nắng, áp màu': 'Face and body reshaping, hair, background, studio backdrop evening, sunlight, colour looks',
    'Lọc ảnh AI: Đạt / Cân nhắc / Loại cho cả nghìn ảnh': 'AI culling: Keep / Maybe / Reject for thousands of photos',
    'Đồng bộ thông số cho cả loạt, xuất hàng loạt': 'Sync settings across a set, batch export',
    'Bấm "Mở thư mục ảnh" hoặc kéo thả ảnh vào cửa sổ': 'Click "Open photo folder" or drag photos into the window',
    'Bấm ✦ BeSe (chọn mức Nhẹ / Vừa / Đậm), kéo thêm thanh nếu muốn': 'Click ✦ BeSe (pick Light / Medium / Strong), fine-tune the sliders if you like',
    'Bấm Xuất: ảnh nằm trong thư mục con "BeSe" cạnh ảnh gốc': 'Click Export: photos go to the "BeSe" subfolder next to the originals',
    'Ctrl+Z để hoàn tác, giữ phím \\ để xem ảnh gốc': 'Ctrl+Z to undo, hold \\ to see the original',
    'Ảnh gốc không bao giờ bị sửa hay ghi đè': 'Originals are never changed or overwritten',
    'Mỗi mục đều có nút ✦ Tự động riêng': 'Every section has its own ✦ Auto button',
    'Maket bộ ảnh dự thi · tác giả chỉ cần thả ảnh, BeMe tự dàn trang': 'Contest photo-series layouts · just drop your photos, BeMe lays out the page',
    'Tự đưa ra phương án tối ưu, xem thêm 5 phương án khác': 'Proposes the best layout, plus 5 alternatives',
    'Không bao giờ cắt ảnh của tác giả': "Never crops the author's photos",
    'Ảnh chính nổi bật, ảnh phụ xếp đều, giữ thứ tự kể chuyện': 'Main photo stands out, supporting photos evenly arranged in story order',
    '8 khổ in: A3, A4, 60×90 cm, vuông, 16:9…': '8 print sizes: A3, A4, 60×90 cm, square, 16:9…',
    'Xuất JPG / PDF đúng khổ in 300 dpi': 'Export JPG / PDF at exact print size, 300 dpi',
    'Bấm "Thêm ảnh" hoặc kéo thả 2–12 ảnh của bộ ảnh': 'Click "Add photos" or drop the 2–12 photos of the series',
    'Bấm đúp ảnh để chọn ảnh chính, kéo để sắp thứ tự': 'Double-click a photo to make it the main one, drag to reorder',
    'Điền tiêu đề, mô tả, tác giả rồi bấm Xuất maket': 'Fill in title, description, author, then export the layout',
    'Bấm ◀ ▶ dưới khung xem để đổi phương án': 'Use ◀ ▶ under the preview to switch layouts',
    'Đổi khổ giấy, màu nền: maket tự dàn lại': 'Change paper size or background: the layout updates itself',
    'Maket lưu trong thư mục con "BeMe" cạnh ảnh': 'Layouts are saved in the "BeMe" subfolder next to the photos',
    'Ảnh động vật hoang dã': 'Wildlife photography',
    'Ảnh phong cảnh': 'Landscape photography',
    'Khử nhiễu AI ảnh ISO cao': 'AI denoise for high-ISO photos',
    'Tăng độ phân giải, tái tạo nét lông, mắt': 'Upscaling, rebuilding fur and eye detail',
    'Tạo video từ loạt ảnh chụp liên tục': 'Make a video from a burst sequence',
    'Khoá mắt con vật tại một điểm khi ghép loạt ảnh': "Lock the animal's eye in one place across the burst",
    'Cứu sáng vùng cháy, vùng tối': 'Recover blown highlights and dark areas',
    'Tái tạo vùng (xoá vật thừa, lấp mép)': 'Region rebuild (remove distractions, fill edges)',
    'Tăng độ phân giải, tăng chi tiết': 'Upscaling and more detail',
    'Tự động bố cục, cân đường chân trời': 'Auto composition, level the horizon',
    'Chuyển đổi định dạng video': 'Convert video formats',
    'Giảm nhiễu video': 'Video noise reduction',
    'Chống rung': 'Stabilisation',
    'Gõ yêu cầu, BeVe tự sửa (không phải phần mềm dựng)': 'Type what you want, BeVe does it (not an editing timeline)',
    'Làm được gì': 'What it does',
    'Bắt đầu trong 3 bước': 'Start in 3 steps',
    'Mẹo': 'Tips',
    'sắp có': 'coming soon',
    'Chào mừng bạn đến với': 'Welcome to',
    'Đây là phần mềm phát triển miễn phí. Nếu gặp lỗi hoặc muốn đóng góp ý kiến, vui lòng gửi mail về':
        'This software is developed free of charge. To report a bug or share feedback, please email',
    'Thuộc bộ BePro · phát triển bởi Lưu Thành Đạt · luuthanhdat.org': 'Part of the BePro suite · developed by Lưu Thành Đạt · luuthanhdat.org',
    'hoặc kéo thả ảnh / thư mục ảnh vào cửa sổ này': 'or drag photos / a photo folder into this window',
    'Chạy hoàn toàn trên máy · ảnh không gửi đi đâu · ảnh gốc không bao giờ bị ghi đè': 'Runs fully on your computer · photos never leave it · originals are never overwritten',
    'Mở thư mục ảnh': 'Open photo folder',
    'Trang chào': 'Welcome page',
    '＋ Thêm ảnh của bộ ảnh': '＋ Add the series photos',
    'Đang phát triển. Sẽ có trong bản cập nhật tới.': 'In development. Coming in a future update.',
    ' ảnh đầu.': ' photos.',
    '16:9 trình chiếu': '16:9 slideshow',
    '60×90 cm dọc': '60×90 cm portrait',
    '90×60 cm ngang': '90×60 cm landscape',
    'A3 dọc (297×420 mm)': 'A3 portrait (297×420 mm)',
    'A3 ngang (420×297 mm)': 'A3 landscape (420×297 mm)',
    'A4 dọc (210×297 mm)': 'A4 portrait (210×297 mm)',
    'A4 ngang (297×210 mm)': 'A4 landscape (297×210 mm)',
    'BeMe · maket bộ ảnh dự thi · phát triển bởi Lưu Thành Đạt': 'BeMe · contest photo-series layouts · developed by Lưu Thành Đạt',
    'Bỏ ảnh': 'Remove',
    'Chọn ảnh của bộ ảnh': 'Choose the series photos',
    'Không được lưu đè lên ảnh gốc. Hãy chọn tên khác.': 'You cannot save over an original photo. Please choose another name.',
    'Không đọc được ảnh.': 'Could not read the photos.',
    'Không đọc được: ': 'Could not read: ',
    'Khổ': 'Size',
    'Lưu maket': 'Save layout',
    'Mô tả': 'Description',
    'Mô tả ngắn: bộ ảnh kể chuyện gì, chụp ở đâu, khi nào…': 'Short description: what story the series tells, where and when it was shot…',
    'Một bộ ảnh dự thi tối đa 12 ảnh. BeMe chỉ thêm ': 'A contest series has at most 12 photos. BeMe only added the first ',
    'Phương án': 'Layout',
    'Thả 2–12 ảnh đơn của bộ ảnh vào đây.\nBeMe tự đưa ra maket tối ưu, ảnh không bị cắt.': 'Drop the 2–12 photos of the series here.\nBeMe proposes the best layout; photos are never cropped.',
    'Tiêu đề': 'Title',
    'Tác giả': 'Author',
    'Tác giả: …': 'Author: …',
    'Tên bộ ảnh': 'Series title',
    'Vuông 1:1 (mạng xã hội)': 'Square 1:1 (social media)',
    'Xuất PDF': 'Export PDF',
    'Xuất không thành công: ': 'Export failed: ',
    'Xuất maket JPG': 'Export layout JPG',
    'Xám nhạt': 'Light grey',
    'Xám đậm': 'Dark grey',
    'bấm đúp một ảnh để chọn làm ảnh chính': 'double-click a photo to make it the main one',
    'một ảnh': 'single photo',
    'tối ưu nhất': 'best',
    'Đang xuất: ': 'Exporting: ',
    'Đang đọc ảnh: ': 'Reading photo: ',
    'Đang đọc ảnh…': 'Reading photos…',
    'Đánh số ảnh': 'Number the photos',
    'Đã xuất maket: ': 'Layout exported: ',
    'Độ nét in': 'Print resolution',
    'đang ghép maket': 'assembling layout',
    'Ảnh': 'Photos',
    'Ảnh chính': 'Main photo',
    'Ảnh của bộ (kéo để sắp thứ tự kể chuyện)': 'Series photos (drag to set the story order)',
    'ảnh': 'photos',
    'ảnh chính bên dưới': 'main photo at the bottom',
    'ảnh chính bên phải': 'main photo on the right',
    'ảnh chính bên trái': 'main photo on the left',
    'ảnh chính bên trên': 'main photo on top',
    'chữ dưới': 'text below',
    'chữ trên': 'text on top',
    'chữ phải': 'text on the right',
    '★ Đặt làm ảnh chính': '★ Set as main photo',
    '＋ Thêm ảnh': '＋ Add photos',
    '300 dpi (in đẹp)': '300 dpi (best print)',
    '150 dpi (gửi qua mạng)': '150 dpi (for sending online)',
    'Thư mục': 'Folder',
    'Xuất': 'Export',
    'Sửa ảnh chân dung': 'Portrait retouching',
    'Maket ảnh dự thi': 'Contest photo-series layouts',
    'Động vật hoang dã': 'Wildlife',
    'Video': 'Video',
    'Làm lại': 'Redo',
    'Hoàn tác': 'Undo',
    'Điều khoản sử dụng': 'Terms of use',
    'Giấy phép bên thứ ba': 'Third-party licences',
    'Mở file': 'Open file',
    '↺ Khôi phục gốc': '↺ Restore original',
    '↺ Gốc': '↺ Original',
    'Bỏ mọi chỉnh sửa của ảnh đang xem, đưa về đúng ảnh gốc. Ctrl+Z để lấy lại.': 'Remove every edit of the current photo and go back to the original. Ctrl+Z brings the edits back.',
    'Đã khôi phục ảnh gốc. Bấm Ctrl+Z nếu muốn lấy lại chỉnh sửa.': 'Original restored. Press Ctrl+Z to bring your edits back.',
    'Tất cả': 'All', 'Nhẹ': 'Light', 'Vừa': 'Medium', 'Đậm': 'Strong', 'Mức BeSe: ': 'BeSe level: ',
    'Mức của nút BeSe. Đổi mức thì ảnh vừa bấm BeSe được chỉnh lại theo mức mới.': 'Strength of the BeSe button. Changing it re-applies BeSe to the current photo.',
    'Ánh sáng ảnh này đã chuẩn, BeSe giữ nguyên.': 'The light in this photo is already right; BeSe leaves it.',
    'Chỗ này cháy trắng, không còn màu để cân. Chấm vào chỗ trắng / xám còn chi tiết (hơi tối hơn).': 'This spot is blown out, there is no colour left to balance. Click a white / grey spot that still has detail.',
    'Chỗ này quá tối. Chấm vào chỗ trắng hoặc xám sáng hơn.': 'This spot is too dark. Click a brighter white or grey spot.',
    'Chỗ này có màu đậm (da, áo màu…), không phải trắng / xám. Chấm vào tường, áo trắng, phông xám.': 'This spot is strongly coloured (skin, coloured clothes…), not white / grey. Click a wall, white shirt or grey backdrop.',
    'Chấm vào chỗ lẽ ra màu trắng hoặc xám (áo trắng, tường, phông xám) để cân trắng. Chấm được nhiều lần; Esc để thôi.': 'Click a spot that should be white or grey (white shirt, wall, grey backdrop) to set white balance. You can click several times; Esc to stop.',
    'Tự động': 'Auto', 'BeSe đang tự chỉnh…': 'BeSe is auto-adjusting…', 'Tự động chỉnh riêng mục này cho ảnh đang xem': 'Auto-adjust just this section for the current photo',
    'Đồng bộ mục này sang ảnh khác': 'Sync this section to other photos', '⇉ Đồng bộ thông số…': '⇉ Sync settings…',
    'Chép thông số của ảnh này sang các ảnh khác: chọn mục nào cần đồng bộ, sang tất cả ảnh hoặc các ảnh đang chọn ở dải dưới (Ctrl / Shift + bấm)':
        'Copy this photo\'s settings to other photos: pick which sections to sync, to all photos or the photos selected in the strip (Ctrl / Shift + click)',
    'Đồng bộ thông số': 'Sync settings', 'Chép thông số của ảnh đang xem sang ảnh khác. Chọn các mục cần đồng bộ:':
        'Copy the current photo\'s settings to other photos. Choose the sections to sync:',
    'Chọn hết': 'Select all', 'Bỏ hết': 'Select none', 'Sang tất cả ảnh': 'To all photos',
    'Sang các ảnh đang chọn ở dải dưới': 'To the photos selected in the strip', 'Đồng bộ': 'Sync', 'Hủy': 'Cancel',
    'Mẹo: giữ Ctrl hoặc Shift rồi bấm ảnh ở dải dưới để chọn nhiều ảnh. Mở mắt và khung cắt riêng của từng ảnh không bị chép.':
        'Tip: hold Ctrl or Shift and click photos in the strip to select several. Open-eyes and each photo\'s own crop frame are not copied.',
    '✦ Bố cục tự động': '✦ Auto composition',
    'Xoay thẳng theo đường ngang / dọc trong ảnh, đặt người theo quy tắc một phần ba, chừa khoảng trên đầu, không cắt vào mặt':
        'Straighten using horizontal / vertical lines, place people on the rule of thirds, keep headroom, never cut through faces',
    'Mở một ảnh trước rồi bấm tự động.': 'Open a photo first, then press Auto.',
    'Chỉ có một ảnh, không có ảnh nào để đồng bộ.': 'Only one photo: nothing to sync to.',
    'Chưa chọn mục nào để đồng bộ.': 'No section chosen to sync.',
    'Ctrl+Z để hoàn tác.': 'Ctrl+Z to undo.',
    'Bố cục ảnh này đã ổn, BeSe giữ nguyên khung.': 'The composition is already fine; BeSe keeps the frame.',
    'Không thấy da mặt người trong ảnh.': 'No facial skin found in this photo.',
    'Không thấy mặt người trong ảnh.': 'No face found in this photo.',
    'Không thấy người trong ảnh.': 'No person found in this photo.',
    'Không thấy tóc rõ trong ảnh.': 'No clear hair found in this photo.',
    'Mặt quá nhỏ trong khung, không nắn mặt (dễ méo).': 'The face is too small in the frame; no face reshaping (it would distort).',
    'Ảnh cận mặt, không có dáng người để nắn.': 'Close-up face: no body to reshape.',
    'Đã thon mặt, gọn hàm, mũi gọn ở mức tự nhiên.': 'Face slimmed, jaw and nose refined at a natural level.',
    'Đã thon eo, bóp bụng, thon người nhẹ.': 'Waist, belly and body slimmed lightly.',
    'Đã làm tóc bóng mượt nhẹ.': 'Hair given a light shine.',
    'Đã thêm viền tối nhẹ để hướng mắt vào người.': 'Light vignette added to draw the eye to the person.',
    'Ảnh không có người: không thêm hiệu ứng.': 'No person: no effect added.',
    'Đã bù tối góc ống kính và khử viền tím.': 'Lens vignetting corrected and purple fringing removed.',
    'Đã chỉnh độ rực, độ trong, khử ám mờ tự động.': 'Vibrance, clarity and dehaze set automatically.',
    'Ảnh đã đủ tương phản, đường cong để phẳng.': 'The photo already has enough contrast; curve left flat.',
    'Đã đặt đường cong chữ S nhẹ cho ảnh có chiều sâu.': 'A gentle S-curve added for depth.',
    'Đã chỉnh HSL cho màu da theo gu ảnh đã sửa (Cam, Đỏ).': 'HSL adjusted for skin tone to match the learned style (Orange, Red).',
    'Ảnh không có người: tăng nhẹ màu trời xanh.': 'No person: blue sky boosted slightly.',
    'Không có da người để chỉnh HSL, giữ nguyên.': 'No skin to adjust with HSL; unchanged.',
    'Ảnh anh giao không dùng chỉnh màu 3 vùng nên BeSe giữ nguyên.': 'The learned photos use no colour grading, so BeSe leaves it unchanged.',
    'Đã chỉnh màu 3 vùng theo gu ảnh đã sửa (vùng sáng / tối).': 'Colour grading set to the learned style (highlights / shadows).',
    'Đã cân sáng tự động (phơi sáng, tương phản, vùng sáng/tối, điểm trắng/đen) theo gu ảnh đã sửa.':
        'Light balanced automatically (exposure, contrast, highlights/shadows, whites/blacks) in the learned style.',
}

PATTERNS = [  # câu có số / tên thay đổi
    (r'^Đang tự chỉnh mục (.+)…$', r'Auto-adjusting \1…'),
    (r'^Đã cân trắng theo điểm chấm: nhiệt độ (-?\d+), sắc (-?\d+)\. Chấm chỗ khác để thử lại; bấm lại nút hoặc Esc để thôi chấm\.', r'White balance set from the clicked spot: temperature \1, tint \2. Click elsewhere to retry; press the button again or Esc to stop.'),
    (r'^Đã cân sáng: (.+)\.$', r'Light balanced: \1.'),
    (r'phơi sáng (?=[+-]\d)', 'exposure '),
    (r'tương phản (?=[+-]\d)', 'contrast '),
    (r'vùng sáng (?=[+-]\d)', 'highlights '),
    (r'vùng tối (?=[+-]\d)', 'shadows '),
    (r'điểm trắng (?=[+-]\d)', 'whites '),
    (r'điểm đen (?=[+-]\d)', 'blacks '),
    (r'^Đã đồng bộ (\d+) mục sang (\d+) ảnh\.$', r'Synced \1 sections to \2 photos.'),
    (r'^Đã cân trắng tự động theo gu ảnh đã sửa: nhiệt độ (-?\d+), sắc (-?\d+)\.', r'Auto white balance in the learned style: temperature \1, tint \2.'),
    (r'^Đã tự bố cục: xoay thẳng ([+-][\d.]+)°', r'Auto composition: straightened \1°'),
    (r'^Đã tự bố cục', r'Auto composition'),
    (r', cắt theo quy tắc một phần ba', r', cropped to the rule of thirds'),
    (r'^Đã làm nét và khử nhiễu theo độ nhiễu của ảnh \(nhiễu ([\d.]+)\)\.', r'Sharpening and noise reduction set from the image noise (\1).'),
    (r'^Đã làm nét và khử nhiễu theo độ nhiễu của ảnh \(nhiễu ([\d.]+), ISO (\d+)\)\.', r'Sharpening and noise reduction set from the image noise (\1, ISO \2).'),
    (r'^Ảnh nhiễu \(ISO (\d+)\): bật khử nhiễu AI mức (\d+) và tái tạo chi tiết\. Ảnh gốc cỡ lớn cần khoảng 1–2 phút để khử nhiễu khi phóng to hoặc xuất\.',
     r'Noisy photo (ISO \1): AI denoise \2 and detail recovery turned on. A large original needs about 1–2 minutes to denoise when zooming or exporting.'),
    (r'^Ảnh nhiễu rõ: bật khử nhiễu AI mức (\d+) và tái tạo chi tiết\.', r'Visibly noisy photo: AI denoise \1 and detail recovery turned on.'),
    (r'^Đã làm sáng mặt \(mức (\d+)\) theo độ sáng da trong ảnh đã sửa\.', r'Face brightened (level \1) to the learned skin brightness.'),
    (r'^Đã làm mắt sáng, lòng trắng sạch, răng trắng\.', r'Eyes brightened, whites cleaned, teeth whitened.'),
    (r'^Đã làm mắt sáng, lòng trắng sạch\.', r'Eyes brightened, whites cleaned.'),
    (r'^Đã đo da \(độ sần ([\d.]+), đốm ([\d.]+)%, bóng (\d+)%\) và chọn mức xóa mụn (\d+), mịn da (\d+), giảm bóng (\d+)\. Vân da vẫn giữ\.',
     r'Skin measured (roughness \1, spots \2%, shine \3%): blemish \4, smoothing \5, shine \6. Pores are kept.'),
    (r' Ctrl\+Z để hoàn tác\.$', r' Ctrl+Z to undo.'),
    (r'^Đã cân trắng theo điểm chấm: nhiệt độ (-?\d+), sắc (-?\d+)\. Ctrl\+Z để hoàn tác\.$',
     r'White balance set from the picked point: temperature \1, tint \2. Ctrl+Z to undo.'),
    (r'^Đã xuất 1 ảnh \(trung bình ([\d.]+)s/ảnh\)\.', r'Exported 1 photo (\1 s).'),
    (r'^Đã xuất (\d+) ảnh \(trung bình ([\d.]+)s/ảnh\)\.', r'Exported \1 photos (average \2 s/photo).'),
    (r'^Đang phân tích (.*)…$', r'Analyzing \1…'),
    (r'^Đang xuất (.*)…$', r'Exporting \1…'),
    (r'^Đã áp cài đặt hiện tại cho (\d+) ảnh', r'Current settings applied to \1 photos'),
    (r'^(\d+) ảnh$', r'\1 photos'),
    (r' · 1 khuôn mặt · ', r' · 1 face · '),
    (r' · (\d+) khuôn mặt · ', r' · \1 faces · '),
    (r'\nThư mục: ', r'\nFolder: '),
    (r'^Lưu vào: ', r'Save to: '),
    (r'^Lấy mắt từ: ', r'Eyes from: '),
    (r'^Đã mở mắt bằng đôi mắt từ ảnh (.+)\. Ctrl\+Z để hoàn tác\.$', r'Eyes opened using the eyes from \1. Ctrl+Z to undo.'),
    (r'^Đạt (\d+) · Cân nhắc (\d+) · Loại (\d+)$', r'Keep \1 · Maybe \2 · Reject \3'),
    (r'^nhắm mắt \((\d+)/(\d+) người\)$', r'eyes closed (\1/\2 people)'),
    (r'^trùng loạt chụp, tấm tốt hơn: ', r'same burst, better shot: '),
    (r'^Đã chép (\d+) ảnh đạt \((\d+) ảnh lỗi\) vào (.+)$', r'Copied \1 keepers (\2 failed) to \3'),
    (r'^Đã chép (\d+) ảnh đạt vào (.+)$', r'Copied \1 keepers to \2'),
    (r'^Lọc ảnh lỗi: ', r'Culling error: '),
    (r'^Đã cân phông \(mức (\d+)\): phông đều sáng, đều màu, sạch nếp và vết bẩn\. Kéo thanh "Cân phông" để chỉnh thêm, Ctrl\+Z để hoàn tác\.$', r'Backdrop evened (level \1): even light and colour, wrinkles and stains removed. Drag "Even backdrop" to fine-tune, Ctrl+Z to undo.'),
    (r'^Preset "(.+)" đã có\. Ghi đè\?$', r'Preset "\1" already exists. Overwrite?'),
    (r'^Đã lưu preset "(.+)"\.$', r'Saved preset "\1".'),
    (r'^Không đọc được preset "(.+)" \(file hỏng hoặc đã bị xóa\)\.$', r'Could not read preset "\1" (damaged or deleted).'),
    (r': file hỏng hoặc không phải ảnh(?=\n|$)', r': damaged file or not an image'),
    (r': không ghi được vào thư mục xuất \(thiếu quyền\)', r': cannot write to the export folder (no permission)'),
    (r': ổ đĩa đầy', r': disk is full'),
    (r': file hỏng hoặc không đọc được', r': damaged or unreadable file'),
    (r'\n\nLỗi:\n', r'\n\nErrors:\n'),
    (r'^Không mở được (.+): file hỏng hoặc không phải ảnh\.$', r'Cannot open \1: the file is damaged or not an image.'),
    (r'^Đang xuất (.+)…$', r'Exporting \1…'),
    (r'^Ảnh nét 100% · (.+)$', r'Full detail 100% · \1'),
    (r'^Ảnh \(', r'Images ('),
]


def tr(s):
    """Dịch một câu giao diện sang ngôn ngữ đang chọn (giữ nguyên nếu chưa có bản dịch)."""
    if LANG == 'vi' or not isinstance(s, str) or not s:
        return s
    if LANG != 'en':
        from . import lang_nhieu
        out = lang_nhieu.get(s, LANG)
        if out is not None:
            return out
    return _en(s)


def set_lang(code):
    """Lưu ngôn ngữ mới rồi mở lại phần mềm (chữ giao diện dịch lúc dựng cửa sổ nên phải mở lại)."""
    import sys
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QApplication
    c = load_config()
    if c.get('lang') == code:
        return
    c['lang'] = code
    save_config(c)
    from .he_may import restart_args
    QProcess.startDetached(*restart_args())
    QApplication.quit()


def lang_box(parent=None):
    """Ô chọn ngôn ngữ dùng chung (trang chủ BePro, màn hình chào, cài đặt)."""
    from PySide6.QtWidgets import QComboBox
    b = QComboBox(parent)
    for code, name in LANGS:
        b.addItem('🌐 ' + name, code)
    b.setCurrentIndex([c for c, _ in LANGS].index(LANG))
    b.setToolTip('Ngôn ngữ / Language')
    b.currentIndexChanged.connect(lambda i: set_lang(b.itemData(i)))
    return b


def _en(s):
    if s in EN:
        return EN[s]
    from . import lang_nhieu
    t = lang_nhieu.get(s, 'en')
    if t is not None:
        return t
    out = s
    for pat, rep in PATTERNS:
        out = re.sub(pat, rep, out)
    for vi, en in ((' · không có mặt người: chỉ chỉnh màu', EN[' · không có mặt người: chỉ chỉnh màu']),
                   (' · RAW của máy ảnh quá mới, đang dùng ảnh JPEG nhúng trong file',
                    EN[' · RAW của máy ảnh quá mới, đang dùng ảnh JPEG nhúng trong file'])):
        out = out.replace(vi, en)
    return out
