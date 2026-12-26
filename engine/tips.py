"""Ô hướng dẫn khi rê chuột (tooltip) cho mọi nút, ô chọn, thanh trượt của BePro / BeSe / BeMe.

Mỗi mục: (tiếng Việt, tiếng Anh). apply_tips(root) gắn chú thích cho mọi điều khiển chưa có,
dựa vào khóa thông số (thanh trượt) hoặc chữ trên nút / objectName.
"""
import re

from engine import i18n

# ---- thanh trượt / ô chọn thông số: theo khóa ----
PARAM = {
    # Sáng
    'temp': ('Kéo trái cho ảnh lạnh (xanh), kéo phải cho ảnh ấm (vàng). Dùng khi ảnh bị ám màu do đèn.',
             'Left makes the photo cooler (blue), right warmer (yellow). Use it to fix a colour cast from the lights.'),
    'tint': ('Kéo trái thêm xanh lá, kéo phải thêm hồng. Sửa ám xanh của đèn huỳnh quang hay ám hồng.',
             'Left adds green, right adds magenta. Fixes a fluorescent green cast or a magenta cast.'),
    'exposure': ('Sáng / tối cả ảnh, tính theo khẩu (EV). +1 là sáng gấp đôi.',
                 'Brightens or darkens the whole photo in stops (EV). +1 is twice as bright.'),
    'contrast': ('Tăng: sáng sáng hơn, tối tối hơn, ảnh "đanh". Giảm: ảnh mềm, nhẹ.',
                 'Up: brights brighter and darks darker, a punchier look. Down: softer, flatter.'),
    'highlights': ('Kéo xuống để lấy lại chi tiết vùng cháy sáng (trời, áo trắng, da bóng).',
                   'Pull down to recover detail in bright areas (sky, white clothes, shiny skin).'),
    'shadows': ('Kéo lên để mở vùng tối (tóc đen, bóng dưới cằm) mà không làm sáng cả ảnh.',
                'Pull up to open the shadows (dark hair, under the chin) without brightening everything.'),
    'whites': ('Đặt điểm trắng nhất của ảnh. Tăng cho ảnh trong, giảm nếu bị cháy.',
               'Sets the whitest point. Raise for a clean look, lower if highlights clip.'),
    'blacks': ('Đặt điểm đen nhất. Giảm cho ảnh sâu, tăng cho ảnh bạc kiểu film.',
               'Sets the darkest point. Lower for depth, raise for a faded film look.'),
    'texture_g': ('Làm rõ hoặc mềm các chi tiết nhỏ (vải, tóc). Giữ thấp với da mặt.',
                  'Brings out or softens fine detail (fabric, hair). Keep it low on skin.'),
    'clarity': ('Tương phản ở trung tông: tăng cho ảnh có khối, giảm cho ảnh mơ mềm.',
                'Midtone contrast: raise for more shape, lower for a dreamy soft look.'),
    'dehaze': ('Khử lớp mờ sương, ngược sáng. Kéo âm để thêm sương khói.',
               'Removes haze and backlight veil. Negative adds haze.'),
    'vibrance': ('Tăng độ rực cho màu nhạt mà ít đụng vào màu da. An toàn cho chân dung.',
                 'Boosts muted colours while protecting skin tones. Safe for portraits.'),
    'saturation': ('Tăng / giảm độ đậm của mọi màu như nhau. Kéo hết về trái là đen trắng.',
                   'Raises or lowers every colour equally. All the way left is black and white.'),
    'curve_hl': ('Đường cong: chỉnh riêng vùng sáng nhất.', 'Tone curve: adjusts only the brightest tones.'),
    'curve_lt': ('Đường cong: chỉnh vùng sáng vừa.', 'Tone curve: adjusts the light midtones.'),
    'curve_dk': ('Đường cong: chỉnh vùng tối vừa.', 'Tone curve: adjusts the dark midtones.'),
    'curve_sh': ('Đường cong: chỉnh riêng vùng tối nhất.', 'Tone curve: adjusts only the darkest tones.'),
    # Màu
    'cg_sh_hue': ('Chọn màu phủ vào vùng tối (vd. xanh lơ cho tông điện ảnh).',
                  'Picks the colour tinted into the shadows (e.g. teal for a cinematic look).'),
    'cg_sh_sat': ('Độ đậm của màu phủ vùng tối.', 'Strength of the shadow tint.'),
    'cg_mid_hue': ('Chọn màu phủ vào trung tông.', 'Picks the colour tinted into the midtones.'),
    'cg_mid_sat': ('Độ đậm của màu phủ trung tông.', 'Strength of the midtone tint.'),
    'cg_hi_hue': ('Chọn màu phủ vào vùng sáng (vd. cam ấm).', 'Picks the colour tinted into the highlights (e.g. warm orange).'),
    'cg_hi_sat': ('Độ đậm của màu phủ vùng sáng.', 'Strength of the highlight tint.'),
    'cg_balance': ('Lệch phần pha màu về phía vùng tối hay vùng sáng.', 'Shifts the grading toward the shadows or the highlights.'),
    'look': ('Áp một bộ màu có sẵn (hoặc bộ màu học từ ảnh mẫu của bạn).',
             'Applies a ready colour look (or one learned from your sample photos).'),
    'look_amt': ('Độ đậm của bộ màu đang áp: 100 là đầy đủ, thấp hơn là nhẹ đi.',
                 'Strength of the applied look: 100 is full, lower is subtler.'),
    'sun': ('Thêm vệt nắng ấm chiếu vào ảnh. Chọn hướng nắng ở hàng nút bên dưới.',
            'Adds a warm sun glow. Pick the sun direction with the buttons below.'),
    'sun_pos': ('Hướng nắng chiếu vào: góc trái, trên, góc phải, bên trái hoặc bên phải ảnh.',
                'Where the sun comes from: top-left, top, top-right, left or right.'),
    'bw': ('Chuyển ảnh sang đen trắng.', 'Converts the photo to black and white.'),
    'grain': ('Thêm hạt kiểu phim nhựa.', 'Adds film-like grain.'),
    'vignette': ('Âm: làm tối 4 góc để dồn mắt vào chủ thể. Dương: làm sáng góc.',
                 'Negative darkens the corners to draw the eye in. Positive lightens them.'),
    # Chi tiết
    'ai_nr': ('Khử nhiễu bằng AI (SCUNet), giữ chi tiết tốt hơn khử nhiễu thường. Hợp ảnh ISO cao. Lần đầu chạy mất vài giây.',
              'AI noise reduction (SCUNet), keeps more detail than the classic sliders. Best for high ISO. Takes a few seconds the first time.'),
    'ai_detail': ('Tái tạo lại nét nhỏ sau khi khử nhiễu AI (tóc, lông mi, vải).',
                  'Rebuilds fine detail after AI noise reduction (hair, lashes, fabric).'),
    'sharpen': ('Làm nét ảnh. Với chân dung để vừa phải để da không bị sạn.',
                'Sharpens the photo. Keep it moderate on portraits so skin stays smooth.'),
    'sharpen_mask': ('Tăng để chỉ làm nét ở cạnh (mắt, tóc), không làm nét vùng phẳng như da, trời.',
                     'Raise to sharpen only edges (eyes, hair), not flat areas like skin or sky.'),
    'nr_luma': ('Khử hạt nhiễu sáng tối kiểu cũ. Nhanh, nhưng mạnh quá sẽ mất nét.',
                'Classic luminance noise reduction. Fast, but too much loses detail.'),
    'nr_color': ('Khử các đốm nhiễu màu (xanh đỏ lấm tấm) ở vùng tối.',
                 'Removes colour speckles (red/green dots) in dark areas.'),
    'lens_vig': ('Bù phần tối ở 4 góc do ống kính gây ra.', 'Corrects corner darkening caused by the lens.'),
    'defringe': ('Xóa viền tím / xanh ở mép vật sáng (lỗi ống kính).', 'Removes purple/green fringes on bright edges (lens fault).'),
    # Da
    'beauty': ('Một thanh chỉnh chung cho mọi mục làm đẹp da: kéo phải đậm lên, trái nhẹ đi.',
               'One master control for all skin retouching: right for more, left for less.'),
    'blemish': ('Tự tìm và xóa mụn, đốm thâm nhỏ trên da.', 'Finds and removes spots and small blemishes.'),
    'smooth': ('Làm mịn da nhưng vẫn giữ lỗ chân lông.', 'Smooths skin while keeping the pores.'),
    'texture': ('Âm: da mịn hơn. Dương: vân da rõ hơn, tự nhiên hơn.', 'Negative: smoother skin. Positive: more visible, natural texture.'),
    'even': ('Làm đều các mảng màu da loang (đỏ, thâm).', 'Evens out blotchy skin colour (redness, dark patches).'),
    'shine': ('Giảm chỗ da bóng dầu ở trán, mũi.', 'Reduces oily shine on the forehead and nose.'),
    'dark_circle': ('Làm sáng quầng thâm dưới mắt.', 'Lightens dark circles under the eyes.'),
    'dnb': ('Dodge & burn: cân lại chỗ sáng chỗ tối trên da cho mặt mịn, có khối.',
            'Dodge & burn: balances light and dark patches on the skin for a smooth, sculpted face.'),
    'flyaway': ('Xóa các sợi tóc con vắt ngang qua da mặt, trán.', 'Removes stray hairs crossing the face and forehead.'),
    'face_shadow': ('Làm nhẹ bóng đổ trên mặt (bóng mũi, bóng tóc).', 'Softens shadows on the face (nose and hair shadows).'),
    'body_skin': ('Áp phần làm đẹp da cho cả da cổ, tay, người, không chỉ mặt.',
                  'Applies skin retouching to the neck, arms and body too, not just the face.'),
    'face_light': ('Làm sáng riêng khuôn mặt cho nổi lên khỏi nền.', 'Brightens just the face so it stands out.'),
    'skin_bright': ('Làm da trắng sáng hơn.', 'Makes the skin brighter and fairer.'),
    'rosy': ('Thêm chút hồng cho da tươi tắn.', 'Adds a touch of pink for fresher skin.'),
    'open_eyes': ('Ảnh bị nhắm mắt: ghép đôi mắt mở từ một ảnh khác cùng người trong thư mục.',
                  'Closed eyes: borrows open eyes of the same person from another photo in the folder.'),
    'eyes': ('Làm mắt sáng và nét hơn.', 'Makes the eyes brighter and sharper.'),
    'eye_white': ('Làm trắng lòng trắng mắt, bớt tơ máu.', 'Whitens the eye whites and reduces red veins.'),
    'teeth': ('Làm răng trắng hơn.', 'Whitens teeth.'),
    'lips': ('Tăng màu môi cho tươi.', 'Adds colour to the lips.'),
    'hair_shine': ('Làm tóc bóng mượt.', 'Makes hair glossy.'),
    'hair_tone': ('Âm: tóc đen sâu hơn. Dương: tóc nâu sáng hơn.', 'Negative: deeper black hair. Positive: lighter brown.'),
    # Nắn
    'face_slim': ('Thon gọn khuôn mặt.', 'Slims the face.'),
    'jaw': ('Gọn đường hàm thành V-line.', 'Tightens the jawline into a V-line.'),
    'chin': ('Âm: cằm ngắn lại. Dương: cằm dài ra.', 'Negative shortens the chin, positive lengthens it.'),
    'eye_size': ('Làm mắt to hơn một chút.', 'Makes the eyes slightly bigger.'),
    'nose': ('Thu gọn cánh mũi.', 'Narrows the nose.'),
    'waist': ('Thon eo.', 'Slims the waist.'),
    'belly': ('Bóp gọn bụng.', 'Flattens the belly.'),
    'body_slim': ('Thon cả người.', 'Slims the whole body.'),
    'legs': ('Kéo dài chân (dùng với ảnh toàn thân).', 'Lengthens the legs (full-body photos).'),
    'height': ('Tăng chiều cao người (ảnh toàn thân).', 'Makes the person taller (full-body photos).'),
    # Nền
    'bg_mode': ('Giữ nền gốc, thay bằng màu trơn hoặc ảnh nền khác. AI tự tách người ra khỏi nền.',
                'Keep the original background, or replace it with a colour or another image. AI cuts the person out.'),
    'bg_even': ('Cân phông studio: làm nền đều sáng, xóa nếp nhăn, vết bẩn trên phông.',
                'Studio backdrop clean-up: evens the light and removes wrinkles and marks.'),
    'bg_blur': ('Làm mờ nền cho chủ thể nổi lên (như chụp khẩu lớn).', 'Blurs the background so the subject pops (like a wide aperture).'),
    'bg_light': ('Làm nền sáng hơn hoặc tối hơn.', 'Makes the background lighter or darker.'),
    'bg_sat': ('Tăng / giảm độ đậm màu của nền.', 'Raises or lowers the background colour saturation.'),
    # Cắt
    'crop_ratio': ('Tỉ lệ khung cắt. Kéo khung trên ảnh để chọn vùng giữ lại.',
                   'Crop aspect ratio. Drag the frame on the photo to choose what to keep.'),
    'rotate': ('Xoay thẳng ảnh, mỗi nấc 0,1°. Dùng khi đường chân trời bị nghiêng.',
               'Straightens the photo in 0.1° steps. Use when the horizon is tilted.'),
    'flip_h': ('Lật ảnh ngang như soi gương.', 'Flips the photo horizontally like a mirror.'),
    # Logo
    'wm_on': ('Bật / tắt logo hoặc chữ ký đóng lên ảnh khi xuất.', 'Turns the logo or signature on the exported photos on or off.'),
    'wm_size': ('Cỡ logo, tính theo % bề ngang ảnh.', 'Logo size, as % of the photo width.'),
    'wm_opacity': ('Độ đậm của logo: thấp là mờ chìm.', 'Logo opacity: lower is more see-through.'),
    'wm_margin': ('Khoảng cách từ logo đến mép ảnh.', 'Distance from the logo to the edge.'),
    'wm_pos': ('Chọn góc đặt logo.', 'Pick which corner the logo goes in.'),
    'wm_color': ('Màu của chữ ký (khi không dùng logo PNG).', 'Colour of the text signature (when not using a PNG logo).'),
}

HSL = {'h': ('Đổi sắc của riêng nhóm màu {c} (vd. lá xanh ngả vàng).', 'Shifts the hue of the {c} colours only.'),
       's': ('Tăng / giảm độ đậm của riêng nhóm màu {c}.', 'Raises or lowers the saturation of the {c} colours only.'),
       'l': ('Làm sáng / tối riêng nhóm màu {c}.', 'Lightens or darkens the {c} colours only.')}
HSL_C = {'red': ('đỏ', 'red'), 'orange': ('cam (gồm cả màu da)', 'orange (includes skin)'), 'yellow': ('vàng', 'yellow'),
         'green': ('lục', 'green'), 'aqua': ('lam ngọc', 'aqua'), 'blue': ('lam (trời, nước)', 'blue (sky, water)'),
         'purple': ('tím', 'purple'), 'magenta': ('hồng', 'magenta')}

# ---- nút / ô theo chữ trên nút (bỏ dấu ✦ ＋ ★ và khoảng trắng) hoặc objectName ----
TEXT = {
    'Mở thư mục': ('Mở cả thư mục ảnh để sửa hàng loạt (Ctrl+O). Có thể kéo thả thư mục vào cửa sổ.',
                   'Open a whole folder of photos (Ctrl+O). You can also drag a folder onto the window.'),
    'Thư mục': ('Mở cả thư mục ảnh (Ctrl+O).', 'Open a whole folder of photos (Ctrl+O).'),
    'Mở thư mục ảnh': ('Mở cả thư mục ảnh để sửa hàng loạt (Ctrl+O).', 'Open a whole folder of photos (Ctrl+O).'),
    'Mở ảnh': ('Chọn một hay vài ảnh để sửa (Ctrl+Shift+O).', 'Pick one or a few photos to edit (Ctrl+Shift+O).'),
    'Ảnh': ('Chọn một hay vài ảnh để sửa (Ctrl+Shift+O).', 'Pick one or a few photos to edit (Ctrl+Shift+O).'),
    'Preset': ('Bộ thông số đã lưu. Chọn để áp ngay cho ảnh đang xem.', 'Saved settings. Pick one to apply it to the current photo.'),
    '— chọn —': ('Bộ thông số đã lưu. Chọn để áp ngay cho ảnh đang xem.', 'Saved settings. Pick one to apply it to the current photo.'),
    'Lưu': ('Lưu thông số hiện tại thành một preset để dùng lại.', 'Save the current settings as a preset to reuse.'),
    'Xem: Sau': ('Xem ảnh đã sửa, ảnh gốc, hoặc chia đôi trước / sau. Giữ phím \\ để xem nhanh ảnh gốc.',
                 'Show the edited photo, the original, or a before/after split. Hold \\ to peek at the original.'),
    'JPEG 95%': ('Định dạng ảnh xuất: JPEG 95% (nhẹ, đẹp) hoặc TIFF 16-bit (giữ tối đa để in, hậu kỳ tiếp).',
                 'Export format: JPEG 95% (small, high quality) or 16-bit TIFF (maximum quality for print or more editing).'),
    'Mức: Vừa': ('Mức đậm nhạt của nút ✦ BeSe: Nhẹ / Vừa / Đậm.', 'How strong the ✦ BeSe button is: Light / Medium / Strong.'),
    'Về mặc định': ('Đưa mọi thông số của ảnh này về 0 (vẫn hoàn tác được bằng Ctrl+Z).',
                    'Reset every setting of this photo to 0 (Ctrl+Z still undoes it).'),
    'Cân trắng tự động': ('AI tự tìm màu trắng chuẩn cho ảnh, dựa vào da và vùng trung tính.',
                          'AI finds the right white balance from the skin and neutral areas.'),
    'Ánh sáng tự động': ('Tự cân phơi sáng, vùng sáng, vùng tối cho ảnh vừa mắt.',
                         'Automatically balances exposure, highlights and shadows.'),
    'Đặt lại sáng · màu': ('Chỉ đưa phần ánh sáng và màu về 0, giữ nguyên phần da, nắn, nền.',
                           'Resets only light and colour, keeping skin, shaping and background edits.'),
    'Chấm điểm trắng': ('Bấm rồi chấm vào một chỗ lẽ ra màu trắng / xám trên ảnh để cân màu theo chỗ đó (phím W).',
                        'Click, then click a spot that should be white or grey to balance the colour from it (W key).'),
    'Khung về toàn ảnh': ('Bỏ khung cắt, lấy lại toàn bộ ảnh.', 'Remove the crop and get the full photo back.'),
    'Chọn ảnh nền…': ('Chọn một ảnh làm nền mới thay cho nền gốc.', 'Pick an image to use as the new background.'),
    'Chọn logo PNG…': ('Chọn logo PNG (nền trong suốt) để đóng lên ảnh khi xuất.',
                       'Pick a PNG logo (transparent background) to stamp on exported photos.'),
    'Bỏ logo': ('Bỏ logo PNG, quay về dùng chữ ký.', 'Remove the PNG logo and use the text signature instead.'),
    'vd. © Lưu Thành Đạt': ('Chữ ký đóng lên ảnh khi chưa chọn logo PNG.', 'Text signature stamped on photos when no PNG logo is chosen.'),
    'Lọc ảnh AI': ('AI chấm điểm cả thư mục (nét, mắt mở, phơi sáng) và chia ảnh thành Đạt / Cân nhắc / Loại.',
                   'AI scores the whole folder (sharpness, open eyes, exposure) and sorts photos into Keep / Maybe / Reject.'),
    'Tất cả': ('Hiện mọi ảnh trong dải ảnh.', 'Show every photo in the strip.'),
    'Đạt': ('Chỉ hiện các ảnh AI đánh giá Đạt.', 'Show only the photos AI marked Keep.'),
    'Cân nhắc': ('Chỉ hiện các ảnh cần bạn xem lại.', 'Show only the photos to double-check.'),
    'Loại': ('Chỉ hiện các ảnh AI đề nghị loại (mờ, nhắm mắt, sai sáng).', 'Show only the photos AI suggests rejecting (blurry, closed eyes, bad exposure).'),
    'Chép ảnh đạt ra thư mục...': ('Chép các ảnh Đạt sang một thư mục khác (ảnh gốc không bị di chuyển).',
                                    'Copy the Keep photos to another folder (originals stay where they are).'),
    'film': ('Dải ảnh: bấm để xem, Ctrl/Shift để chọn nhiều ảnh rồi Đồng bộ thông số.',
             'Photo strip: click to view, Ctrl/Shift to select several, then Sync settings.'),
    'Xem tất cả': ('Lọc dải ảnh theo kết quả Lọc ảnh AI.', 'Filter the photo strip by the AI cull result.'),
    'Một phần ba': ('Lưới bố cục vẽ trên khung cắt: một phần ba, đường chéo, tỉ lệ vàng… giúp đặt chủ thể đẹp.',
                    'Composition grid drawn on the crop frame: thirds, diagonals, golden ratio… to place the subject well.'),
    # BeMe
    'Thêm ảnh': ('Thêm các ảnh đơn của bộ ảnh (tối đa 12). Có thể kéo thả ảnh vào cửa sổ.',
                 'Add the photos of the series (up to 12). You can also drag photos onto the window.'),
    'Thêm ảnh của bộ ảnh': ('Thêm các ảnh đơn của bộ ảnh (tối đa 12).', 'Add the photos of the series (up to 12).'),
    'Đặt làm ảnh chính': ('Chọn ảnh đang chọn làm ảnh chính: ảnh to nhất trên maket (hoặc bấm đúp vào ảnh).',
                          'Make the selected photo the main one, the largest on the layout (or double-click it).'),
    'Bỏ ảnh': ('Bỏ ảnh đang chọn khỏi bộ (không xóa file).', 'Remove the selected photo from the series (the file is not deleted).'),
    'PhotoList': ('Ảnh của bộ: kéo để đổi thứ tự kể chuyện, bấm đúp để chọn ảnh chính.',
                  'Series photos: drag to change the story order, double-click to pick the main photo.'),
    'Tên bộ ảnh': ('Tiêu đề bộ ảnh, in to trên maket.', 'Series title, printed large on the layout.'),
    'Tác giả: …': ('Tên tác giả in dưới tiêu đề. Để trống nếu cuộc thi chấm ẩn danh.',
                   'Author name printed under the title. Leave empty for anonymous judging.'),
    'Mô tả ngắn: bộ ảnh kể chuyện gì, chụp ở đâu, khi nào…': ('Vài câu mô tả bộ ảnh, in dưới tiêu đề.',
                                                              'A few lines about the series, printed under the title.'),
    'A3 ngang (420×297 mm)': ('Khổ giấy của maket. Đổi khổ thì bố cục tự xếp lại.', 'Paper size of the layout. Changing it re-arranges the layout.'),
    'Trắng': ('Màu nền của maket.', 'Background colour of the layout.'),
    '300 dpi (in đẹp)': ('300 dpi để in, 150 dpi cho file nhẹ gửi qua mạng.', '300 dpi for print, 150 dpi for a light file to send online.'),
    'Đánh số ảnh': ('In số thứ tự nhỏ cạnh mỗi ảnh.', 'Prints a small number next to each photo.'),
    'Xuất maket JPG': ('Xuất maket ra JPG đúng khổ in, vào thư mục con "BeMe" cạnh ảnh.',
                       'Export the layout as a JPG at print size, into a "BeMe" subfolder next to the photos.'),
    'Xuất PDF': ('Xuất maket ra PDF đúng khổ giấy để gửi in.', 'Export the layout as a PDF at paper size, ready to print.'),
    '◀': ('Phương án bố cục trước.', 'Previous layout option.'),
    '▶': ('Phương án bố cục sau.', 'Next layout option.'),
    '⌂': ('Về trang chào / quay lại ảnh đang làm.', 'Go to the welcome page / back to your photos.'),
    'ScrollLeftButton': ('Cuộn sang trái.', 'Scroll left.'),
    'ScrollRightButton': ('Cuộn sang phải.', 'Scroll right.'),
    # BePro
    'BeSe': ('BeSe: sửa ảnh chân dung bằng AI.', 'BeSe: AI portrait retouching.'),
    'BeMe': ('BeMe: dàn maket bộ ảnh dự thi.', 'BeMe: contest photo-series layouts.'),
    'BeWe': ('BeWe: ảnh động vật hoang dã: khử nhiễu AI, timelapse khoá mắt.', 'BeWe: wildlife photos: AI denoise, eye-locked timelapse.'),
    'BeLe': ('BeLe: ảnh phong cảnh: cứu sáng, xoá vật thừa, cân chân trời.', 'BeLe: landscape photos: recover light, remove objects, level horizon.'),
    'BeVe': ('BeVe: xử lý video tự động: gõ yêu cầu, BeVe tự làm.', 'BeVe: automatic video fixing: type what you want.'),
}
SLIDER_HINT = ('Bấm đúp vào tên để về mặc định.', 'Double-click the name to reset.')


def _l(pair):
    if i18n.LANG == 'vi':
        return pair[0]
    if i18n.LANG != 'en':
        from engine import lang_nhieu
        t = lang_nhieu.get(pair[0], i18n.LANG)
        if t:
            return t
    return pair[1]


def _key(t):
    t = re.sub(r'<[^>]+>', '', t or '').replace('&', '')
    return t.strip(' ✦＋+★↶↷\n')


def param_tip(key, label):
    """Chú thích cho một thanh trượt / ô chọn thông số: tên đậm + việc nó làm + cách về mặc định."""
    m = re.match(r'hsl_([hsl])_(\w+)$', key)
    if m:
        body = _l(HSL[m.group(1)]).format(c=_l(HSL_C.get(m.group(2), (m.group(2), m.group(2)))))
    elif key in PARAM:
        body = _l(PARAM[key])
    else:
        return ''
    name = re.sub(r'<[^>]+>', '', label or '').replace('●', '').strip()
    return f'<b>{name}</b><br>{body}' if name else body


def wrap(t):
    """Chú thích dài thì xuống dòng (Qt chỉ tự ngắt khi là rich text)."""
    if t and not t.lstrip().startswith('<'):
        t = '<p style="white-space:pre-wrap">' + t.replace('<', '&lt;').replace('\n', '<br>') + '</p>'
    return t


def apply_tips(root):
    """Gắn chú thích cho mọi nút, ô chọn, ô nhập… chưa có chú thích trong cửa sổ root."""
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit,
                                   QAbstractItemView, QSlider, QWidget)
    n = 0
    rev = {}                                           # chữ trên nút (đã dịch, bỏ ký hiệu) -> mục TEXT
    for vi, pair in TEXT.items():
        for pre in ('', '＋ ', '★ ', '✦ ', '+ '):
            rev.setdefault(_key(i18n.tr(pre + vi)), pair)
    for w in root.findChildren(QWidget):
        if i18n.LANG != 'vi' and w.toolTip():          # chú thích cũ viết thẳng tiếng Việt: dịch lại
            t = w.toolTip()
            m = re.match(r'^(.*?)( \([^()]*\))?$', t, re.S)
            t2 = i18n.tr(t)
            if t2 == t and m and m.group(2):
                t2 = i18n.tr(m.group(1)) + m.group(2)
            if '·' in t2 and t2 == t:
                t2 = ' · '.join(i18n.tr(x) for x in t.split(' · '))
            if t2 != t:
                w.setToolTip(t2)
        key = getattr(w, 'key', None)
        if key and hasattr(w, 'changed'):              # ParamSlider / ParamChoice / ParamSeg
            lab = w.name.text() if hasattr(w, 'name') else ''
            t = param_tip(key, lab)
            if t:
                if hasattr(w, 's'):
                    t += '<br><i style="color:#aaa">' + _l(SLIDER_HINT) + '</i>'
                if w.toolTip() != t:
                    w.setToolTip(t)
                for c in w.findChildren(QWidget):
                    if not c.toolTip():
                        c.setToolTip(t)
                    n += 1
            continue
        if w.toolTip() or not isinstance(w, (QAbstractButton, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit,
                                                  QAbstractItemView, QSlider)):
            continue
        cands = [w.objectName()]
        if isinstance(w, QAbstractButton):
            cands.insert(0, w.text())
        elif isinstance(w, QComboBox):
            cands.insert(0, w.itemText(0) if w.count() else '')
            cands.insert(0, w.currentText())
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            cands.insert(0, w.placeholderText())
        cands.append(type(w).__name__)
        for c in cands:
            c = _key(c)
            pair = TEXT.get(c) or rev.get(c)
            if c and pair:
                w.setToolTip(wrap(_l(pair)))
                n += 1
                break
    return n
