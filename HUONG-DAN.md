# BeSe: hướng dẫn dùng
Phần mềm sửa ảnh AI chạy offline. Phát triển bởi Lưu Thành Đạt.

## Mở phần mềm
- Bấm đúp biểu tượng **BeSe** ngoài màn hình Desktop
  (hoặc file `Mo BeSe.bat` trong thư mục này).
- Không cần mạng. Mọi xử lý chạy trên máy, dùng card RTX 3070 qua DirectML.

## Giao diện
- Trên cùng: Mở thư mục, Mở ảnh, **↶ Hoàn tác (Ctrl+Z)**, **↷ Làm lại (Ctrl+Y)**, nút cam **✦ BeSe (Ctrl+T)**,
  chế độ xem (Sau / Trước / Chia đôi), định dạng xuất, nút **Xuất ảnh này / Xuất tất cả**, **?** (F1) hướng dẫn, **Giới thiệu** (thông tin phần mềm, tác giả, liên hệ; bấm vào logo góc trái cũng mở).
- Bên phải: Preset và 6 tab **Da · Mặt·Dáng · Nền · Màu · Cắt · Logo**.
- Dưới cùng: dải ảnh của thư mục, bấm để chuyển ảnh.

## Phóng to nét, nơi lưu ảnh xuất
- Phóng to (lăn chuột, bấm đúp = 100% điểm ảnh gốc): sau vài giây BeSe tự thay bằng ảnh nét dựng từ ảnh gốc. Thanh dưới cùng báo "Ảnh nét 100%".
- Ô "Lưu vào" cạnh JPEG/TIFF: mặc định thư mục con BeSe cạnh ảnh gốc, hoặc "Chọn thư mục lưu khác…". BeSe nhớ lựa chọn cho lần sau.
- Lưu vào đúng thư mục ảnh gốc thì tên file có thêm đuôi _BeSe; ảnh gốc không bao giờ bị ghi đè.
- Xuất xong BeSe tự mở thư mục chứa ảnh.

## Sáng, Màu (kiểu phòng tối)
- Cột icon bên phải: **Sáng · Màu · Da · Nắn · Nền · Cắt · Logo**.
- **Sáng**:
  - Nhóm Tự động: ⊕ Chấm điểm trắng (phím W) rồi bấm vào chỗ lẽ ra màu trắng/xám; Cân trắng tự động; Ánh sáng tự động; Đặt lại.
  - Cân bằng trắng, Ánh sáng (phơi sáng ±3 EV, tương phản, vùng sáng, vùng tối, điểm trắng, điểm đen).
  - Hiện diện (kết cấu, độ trong, khử ám mờ, độ rực, bão hòa), Đường cong 4 vùng.
- **Màu**: HSL 8 màu (sắc độ, bão hòa, độ sáng), Chỉnh màu 3 vùng, Chi tiết (làm nét, khử nhiễu), Ống kính (bù tối góc, khử viền tím), Hiệu ứng (viền tối, hạt film, đen trắng).
- **Cài đặt** (nút bánh răng): đổi Tiếng Việt / English, chọn hiệu năng (Tự động / Máy mạnh / Máy yếu). Đổi xong mở lại BeSe.

## Sáng da, RAW
- Tab Da có nhóm **Sáng da**: Sáng mặt (như rọi thêm đèn mềm vào mặt), Sáng da (trắng sáng, bớt vàng), Hồng hào.
- Kéo thanh trượt thấy ảnh đổi ngay (bản xem nhanh), thả tay ảnh nét lại sau khoảng nửa giây.
- RAW: đọc 16-bit, giữ vùng sáng, độ sáng giống ảnh JPEG của máy, giữ thông tin chụp (EXIF) khi xuất.
  - Máy quá mới (vd Sony A7 V) mà phần mềm chưa đọc được RAW thì BeSe dùng ảnh JPEG nhúng trong file và báo ở dưới cùng.
  - Cài Adobe DNG Converter (miễn phí) thì BeSe tự đọc RAW đầy đủ.

## Tự cân phông (mục Nền)
- Bấm "✦ Tự cân phông": BeSe dò phông studio (giấy, vải, tường trơn) rồi làm phông đều sáng (hết tối góc, hết
  loang đèn), đều màu, mờ nếp nhăn và xóa vết bẩn nhỏ (chấm, vết giày, băng dính trên sàn).
- Thanh "Cân phông" để chỉnh mức (0 là tắt). Từ mức 40 vết bẩn nhỏ được xóa hẳn.
- Vật lớn trong nền (ghế, cuộn phông, chân đèn) được giữ nguyên chi tiết.
- Ảnh chụp ngoài trời hoặc trong phòng có đồ đạc: nút không tự cân (sẽ làm nhòe cảnh). Vẫn kéo tay được nếu muốn.
- Chỉ dùng khi "Kiểu nền" là "Giữ nền gốc". Chụp cả loạt cùng phông: cân một ảnh rồi bấm "Áp cho tất cả ảnh".

## Lọc ảnh AI (thanh ngay trên dải ảnh)
- Mở thư mục, bấm **Lọc ảnh AI**: BeSe chấm từng ảnh (JPEG, RAW, HEIC), khoảng 0,3–0,8 giây một ảnh.
- Dấu trên ảnh nhỏ: ✓ xanh = đạt, ? vàng = cân nhắc, ✗ đỏ = loại. Rê chuột lên ảnh để xem lý do: mờ / trượt nét, hơi mềm nét, nhắm / híp mắt, quá tối, cháy sáng, trùng loạt chụp (giữ tấm tốt nhất).
- Ô lọc: Xem tất cả / Chỉ ảnh đạt / Chỉ ảnh cân nhắc / Chỉ ảnh loại. Đang lọc mà bấm **Xuất tất cả** thì chỉ xuất các ảnh đang hiện.
- **Chép ảnh đạt ra thư mục…** chỉ sao chép, không di chuyển hay xoá ảnh nào; trùng tên thì thêm _2, không ghi đè.
- Lưu ý: người đeo kính thì BeSe không kết luận nhắm mắt (AI khó thấy mắt sau kính). Ảnh đông người mặt nhỏ thì chỉ xét nét cả ảnh.

## Áp màu, LUT, ánh nắng (tab Màu)
- **Bộ màu**: 12 bộ (Trong trẻo, Hàn Quốc sáng, Phim Nhật, Nắng vàng ấm, Điện ảnh xanh – cam, Phim cổ điển, Cưới pastel, Kem sữa, Lạnh trầm, Rực rỡ, 2 kiểu đen trắng). Chọn bộ màu thì độ đậm tự đặt 80, kéo **Độ đậm** để nhẹ hơn. Bộ màu giữ tông da, không làm da xanh xám.
- **Nạp LUT (.cube)…**: dùng LUT 3D của anh (từ Lightroom, Premiere, DaVinci hoặc mua ngoài).
- **Ánh nắng** + **Hướng nắng**: thêm nắng chiếu xiên, quầng sáng ấm từ góc chọn.

## Mở mắt cho ảnh nhắm mắt (tab Da → Mắt · Miệng)
- Mở **cả thư mục loạt chụp**, chọn ảnh nhắm mắt, bấm **👁 Mở mắt tự động**. BeSe xét khoảng 12 tấm chụp gần nhất (theo giờ chụp), chọn tấm có mắt mở mà tư thế đầu, nét mặt, độ nghiêng và vị trí từng mắt gần như y hệt, rồi ghép đúng khe mắt + mí + hàng mi. Da quanh mắt và lông mày giữ nguyên của ảnh gốc; ánh sáng, màu và độ nét tự khớp.
- Không có tấm đủ giống thì BeSe **từ chối** ("Không tìm thấy ảnh có mắt mở… tư thế đầu gần giống"), không ghép bừa. Có thể bấm **Chọn ảnh lấy mắt…** để chọn tay; ảnh chọn tay cũng phải qua cùng phép kiểm tra.
- Thanh **Mở mắt** chỉnh độ hòa (100 = ghép hẳn). Ctrl+Z để hoàn tác. Thông số mở mắt là riêng từng ảnh: không truyền sang ảnh khác, không vào preset, "Áp cho tất cả ảnh" không chép sang.
- Thử trên ảnh gia đình chị Tâm và Linh beauty: ghép tự nhiên với tấm chụp cách 0,5–2 giây (cười nhắm tịt, đang chớp mắt). Mặt quay nghiêng mạnh hoặc hướng nhìn khác hẳn thì BeSe bỏ qua.

## Tóc, bóp bụng, tăng chiều cao
- Tab Da → **Tóc**: Tóc bóng mượt (tăng độ bóng theo sợi), Màu tóc (− đen sâu, + nâu sáng). Chỉ đổi vùng tóc, không đụng da mặt.
- Tab Nắn → Nắn dáng: **Bóp bụng** (chỉ thu phần bụng phình, bỏ qua tay và đồ cầm trước bụng), **Tăng chiều cao** (ảnh toàn thân thấy rõ bàn chân: kéo dài thân và chân, giữ nguyên đầu; khoảng trời và sàn co lại).

## Nút BeSe (một chạm)
- Mở app, mọi thanh trượt đều ở **0**: ảnh hiện y như gốc, anh kéo mục nào thì mới đổi mục đó.
- Bấm **✦ BeSe** (Ctrl+T) = bấm cùng lúc các nút ✦ của Cân bằng trắng, Ánh sáng, Da, Sáng da, Mắt · Miệng (học từ ảnh anh giao):
  da tự nhiên (xóa mụn, mịn nhẹ giữ lỗ chân lông, đều màu, giảm bóng dầu, quầng thâm), mặt sáng, mắt sáng,
  và chỉ cân sáng, màu khi ảnh lệch rõ.
  Bấm xong vẫn kéo thêm tùy ý; Ctrl+Z để quay lại. Nắn mặt/dáng, nền, cắt, logo không bị nút này đụng tới.
- **Mức làm đẹp (tổng, ±)**: 0 là giữ nguyên các mục da; kéo âm để nhẹ tay hơn, dương để đậm hơn.
- **Vân da**: 0 là giữ nguyên lỗ chân lông; âm cho da mịn hơn, dương cho vân rõ hơn.

## Nút ✦ Tự động trên từng mục, Bố cục tự động, Đồng bộ thông số (24/12/2026)
- Mỗi mục (Cân bằng trắng, Ánh sáng, Hiện diện, Đường cong, HSL, Chi tiết, Ống kính, Hiệu ứng, Da, Sáng da,
  Mắt · Miệng, Tóc, Nắn mặt, Nắn dáng, Nền, Cắt ảnh) có nút **✦ Tự động** ở góc tiêu đề: chỉ chỉnh riêng mục đó cho ảnh đang xem.
  Ctrl+Z để hoàn tác.
- Sáng, màu và da được **học từ ảnh anh Đạt đã giao** (khoảng 900 cặp gốc ↔ MagiMir Export, 433 cặp RAW ↔ JPG máy ảnh):
  - ảnh đã chuẩn thì gần như không đổi (anh giữ màu, sáng của máy ảnh);
  - ảnh tối, cháy, lệch màu thì kéo về gần ảnh anh giao;
  - da mịn nhẹ, giữ vân, da càng sần thì càng làm ít;
  - mặt sáng cỡ ảnh anh giao.
- **✦ Bố cục tự động** (tab Cắt):
  - xoay thẳng theo đường chân trời, mép bàn, khung cửa; chỉ xoay khi chắc chắn;
  - đặt mắt người lên đường một phần ba; nhóm người thì vào giữa;
  - chừa khoảng trên đầu, không bao giờ cắt vào mặt; giữ tỉ lệ khung đang chọn.
- **⇉ Đồng bộ thông số…** (dưới bảng chỉnh) hoặc nút **⇉** trên từng mục:
  - chọn các mục cần chép;
  - chép sang tất cả ảnh, hoặc sang các ảnh đang chọn ở dải dưới (giữ **Ctrl** hoặc **Shift** rồi bấm ảnh);
  - mở mắt và khung cắt riêng của từng ảnh không bị chép.
- Muốn BeSe học thêm từ ảnh mới: chạy các công cụ trong thư mục `tools` (xem CLAUDE.md, mục "Học tự động").

## Bổ sung 24/12/2026
- **Mức BeSe** (ô cạnh nút ✦ BeSe): Nhẹ / Vừa / Đậm. Đổi mức thì ảnh vừa bấm BeSe được chỉnh lại theo mức mới.
- **Ánh sáng tự động**: cân sáng rõ ràng (mặt sáng, đủ dải sáng tối), giữ phông trắng, giữ ảnh low-key nền đen.
- **Chấm điểm trắng**: chấm vào áo trắng, tường, phông xám; chấm được nhiều lần, Esc để thôi.
  Chấm phải chỗ cháy, chỗ quá tối, da mặt hay vật có màu thì BeSe báo và không đổi màu.
- **Lọc ảnh AI**: sau khi lọc, bấm Đạt / Cân nhắc / Loại để dải ảnh chỉ hiện nhóm đó, bấm Tất cả để hiện lại.
- **Thông số chụp** (cạnh thanh lọc): máy, ống kính, tiêu cự, khẩu, tốc, ISO, ngày giờ. ISO từ 3200 hiện màu cam.
- **Phóng to**: BeSe đọc sẵn ảnh gốc ngay khi mở ảnh, nên phóng to nét nhanh hơn (RAW vẫn cần vài giây lần đầu).
- **Ánh nắng**: chọn hướng nắng bằng nút ↖ ↑ ↗ ← →.
- **Khử nhiễu AI** (mục Chi tiết): dành cho ảnh ISO cao. Kéo thanh *Khử nhiễu AI* (mức sạch) và *Tái tạo chi tiết* (làm rõ lại chi tiết nhỏ).
  Nút ✦ Tự động của mục Chi tiết tự bật khi ảnh từ ISO 3200 hoặc nhiễu rõ.
  - Ảnh xem trước: lần đầu khoảng 7–9 giây, sau đó kéo thanh gần như tức thì.
  - Phóng to 100% và xuất ảnh: ảnh 33MP mất khoảng 2 phút mỗi ảnh trên card RTX 3070 (máy không có card rời chậm hơn nhiều).

## Cách làm
1. **Mở thư mục** (Ctrl+O), hoặc kéo thả ảnh hay thư mục vào cửa sổ.
   Đọc được JPEG, PNG, TIFF và RAW (ARW, CR2/CR3, NEF, DNG, RAF...).
2. Kéo các thanh trượt bên phải. Bấm đúp vào tên một thanh trượt để đưa nó về mặc định.
3. So sánh:
   - Giữ phím `\` để xem nhanh ảnh gốc.
   - Ô "So sánh" có chế độ **Chia đôi**: kéo vạch trắng để so sánh.
   - Lăn chuột để phóng to, kéo chuột để di chuyển, bấm đúp để về vừa khung.
4. Chỉnh cả loạt:
   - Ảnh mở sau tự nhận cài đặt của ảnh vừa chỉnh.
   - Nút **Áp cho tất cả ảnh** đồng bộ cài đặt cho cả thư mục.
   - Ô **Preset**: bấm **Lưu** để giữ bộ chỉnh theo gu riêng.
5. **Xuất ảnh này** (Ctrl+E) hoặc **Xuất tất cả** (Ctrl+Shift+E). Chọn JPEG 95% hoặc TIFF 16-bit.
   - Ảnh lưu vào thư mục con `BeSe` ngay cạnh ảnh gốc.
   - **Ảnh gốc không bao giờ bị ghi đè.**
   - Cài đặt từng ảnh được ghi vào `BeSe\_retouch_settings.json`, nên lần sau mở lại vẫn còn.

## Các mục chỉnh
| Nhóm | Mục |
|---|---|
| Tổng | Mức làm đẹp (0–200, nhân cho tất cả các mục da) |
| Da | Xóa mụn/đốm, Làm mịn da, Giữ vân da, Đều màu da, Giảm bóng dầu, Giảm quầng thâm, Cân sáng da (dodge & burn), **Xóa tóc con**, Giảm bóng trên mặt, Da toàn thân |
| Mắt · Miệng | Mắt sáng/nét, Lòng trắng mắt (tơ máu), Trắng răng, Màu môi |
| Nắn mặt | Thon mặt, Gọn hàm (V-line), Cằm ngắn ↔ dài, Mắt to, Mũi gọn |
| Nắn dáng | Eo thon, Thon người, Chân dài (ảnh toàn thân) |
| Nền | Kiểu nền (giữ gốc / trắng / xám studio / đen / ảnh tự chọn), Làm mờ nền, Nền sáng ↔ tối, Màu nền |
| Ánh sáng | Phơi sáng, Tương phản, Vùng sáng, Vùng tối, Độ trong |
| Màu | Nhiệt độ màu, Sắc, Độ rực, Bão hòa |
| Hiệu ứng | Hạt film, Đen trắng |
| Cắt | Tỉ lệ khung (gốc, 1:1, 4:5, 5:4, 2:3, 3:2, 3:4, 4:3, 9:16, 16:9), Xoay thẳng, Lật ngang, Lưới bố cục |
| Logo | Chữ hoặc logo PNG, Vị trí (9 chỗ), Màu chữ, Cỡ, Độ đậm, Cách mép |

- **Da toàn thân** lấy màu da mặt làm mẫu để tìm da cổ, vai, tay... trong vùng người. Hợp với ảnh hở vai và nude nghệ thuật.
- **Nắn mặt/dáng**: 20–40 là tự nhiên; mức cao dễ lộ. Ảnh nhiều người thì nắn cho từng người.
  Nắn dáng dùng model nhận khớp cơ thể; **Chân dài** chỉ chạy khi thấy rõ hông, gối và bàn chân,
  và kéo dài đoạn hông→bàn chân, co phần sàn bên dưới (khung ảnh giữ nguyên).
- **Nền**: lần đầu dùng mục Nền ở mỗi ảnh, phần mềm mất khoảng 6 giây để tách người (chạy bằng CPU).
  Những lần kéo sau chỉ còn dưới 1 giây. Làm mờ nền kiểu ống kính: điểm sáng nở tròn.
  Khi thay nền, mép tóc được khử màu nền cũ. Bấm **Chọn ảnh nền…** để dùng ảnh nền của anh.
- **Làm mịn da** tách 3 lớp: giữ lỗ chân lông, làm phẳng chỗ sần và gồ ghề, giữ khối sáng tối của mặt.
  Sợi tóc vắt qua da được nhận ra nên không bị mờ hay bị xóa nhầm thành mụn.
- **Xóa tóc con**: xóa các sợi tóc mảnh vắt qua trán, má, cổ và vá lại bằng da xung quanh (có vân da).
  Lọn tóc dày được giữ lại. Kéo càng cao thì càng bắt cả sợi mờ.
- **Cắt**: ở tab Cắt, ảnh hiện toàn bộ kèm khung cắt. Kéo trong khung để dời, kéo góc hoặc cạnh để đổi cỡ.
  Đã chọn tỉ lệ thì khung luôn giữ đúng tỉ lệ. **Xoay thẳng** tính theo 0,1° (30 = 3°), tự phóng nhẹ để không lộ góc đen.
  Lưới bố cục (một phần ba, đường chéo, tỉ lệ vàng, 4×4) chỉ hiện để căn, không in vào ảnh.
  Rời tab Cắt là thấy ảnh đã cắt. "Áp cho tất cả ảnh" áp tỉ lệ, xoay, lật; ảnh nào chưa chỉnh khung thì được cắt giữa.
- **Logo (watermark)**: gõ chữ (vd. © Lưu Thành Đạt) hoặc **Chọn logo PNG…** (nền trong suốt). Có logo thì dùng logo.
  Chọn vị trí, cỡ (theo % bề ngang ảnh), độ đậm, cách mép. Watermark in vào ảnh xuất ra, ảnh gốc không đổi.
- **Preset có sẵn**: BeSe - Tự nhiên, Beauty, Cô dâu, Nam, Chân dung mờ nền, Đen trắng nghệ thuật.
- Ảnh không có người thì phần mềm bỏ qua các mục da và chỉ chỉnh màu.

## Tốc độ đo trên máy anh (ảnh Sony 33MP, 7008x4672)
- Mở ảnh và phân tích khuôn mặt: khoảng 0,5–1,3 giây.
- Kéo thanh trượt để xem trước: khoảng 0,5–0,7 giây.
- Xuất ở độ phân giải gốc:
  - 3–5 giây/ảnh với ảnh toàn thân hoặc ảnh nhóm.
  - Khoảng 10 giây/ảnh với ảnh chụp cận mặt (vùng da lớn).
  - Khoảng 1 giây/ảnh với ảnh không có người.

- Khi dùng mục Nền / Nắn: xuất 33MP mất khoảng 7–15 giây/ảnh (cộng 6 giây tách người nếu chưa xem trước ảnh đó).

## Lưu ý
- File hỏng hoặc không phải ảnh: BeSe báo "Không mở được…", ô ảnh nhỏ hiện dấu ⚠, các ảnh khác vẫn làm bình thường.
  Khi "Xuất tất cả", file hỏng được bỏ qua và liệt kê ở cuối thông báo.
- Ảnh PNG trong suốt được đặt lên nền trắng.
- Màn hình hẹp (laptop): thanh trên cùng tự thu gọn, nút Hoàn tác/Làm lại/Giới thiệu chỉ còn icon (rê chuột để xem tên).
- Nếu có lỗi bất ngờ, BeSe không tắt mà ghi vào file beme_log.txt trong thư mục phần mềm. Gửi file này để sửa.
- Đọc được ảnh HEIC của iPhone (mở như ảnh JPG bình thường).
- RAW của Sony A7 V (ILCE-7M5) quá mới so với thư viện đọc RAW, nên phần mềm dùng bản JPEG
  đủ độ phân giải mà máy nhúng sẵn trong file RAW. Ảnh vẫn đủ 7008x4672, nhưng màu theo
  Picture Profile lúc chụp và không mang theo EXIF.
