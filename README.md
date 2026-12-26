<p align="center"><img src="assets/logo_BePro.png" width="120" alt="BePro"></p>

<h1 align="center">BePro</h1>

<p align="center">
Bộ phần mềm AI chỉnh ảnh và video <b>miễn phí, mã nguồn mở, chạy hoàn toàn trên máy</b> · phát triển bởi <a href="https://luuthanhdat.org">Lưu Thành Đạt</a><br>
Free, open-source, fully offline AI photo &amp; video tools for photographers
</p>

<p align="center">
<a href="https://luuthanhdat.org/#phan-mem"><b>⬇ Tải về / Download</b></a> ·
<a href="https://www.youtube.com/@bepro.luuthanhdat">▶ YouTube BePro</a> ·
<a href="../../releases">Releases</a> ·
<a href="NHAT-KY-PHIEN-BAN.txt">Nhật ký phiên bản / Changelog</a>
</p>

---

## Tiếng Việt

BePro gồm 5 phần mềm, mỗi phần mềm lo trọn một việc. Ảnh và video **không gửi đi đâu**: mọi xử lý AI chạy ngay trên máy, không cần mạng, không tài khoản, không quảng cáo, ảnh gốc không bao giờ bị ghi đè. Giao diện 10 thứ tiếng, chạy trên Windows 10/11 và macOS.

| Phần mềm | Làm gì | Trạng thái |
|---|---|---|
| **BeWe** · ảnh động vật hoang dã | Thả cả thư mục ảnh chụp liên tục → tự tách thành từng video timelapse, **khoá mắt con vật vào giữa khung**, đo độ nét, bỏ ảnh out nét, bù viền, xuất ngang 4K + dọc 9:16, logo, thông số máy, tiếng màn trập. Làm ảnh: khử nhiễu AI, làm nét. | Đã phát hành |
| **BeSe** · chân dung | Làm mịn da giữ lỗ chân lông, sáng mắt, nắn dáng, tách nền, lọc ảnh, đồng bộ cho cả loạt. | Sắp phát hành |
| **BeVe** · xử lý video | Trò chuyện bằng lời: "ghép 6 video này thành 1, chuyển cảnh mờ, xuất dọc TikTok" → tự làm. Cắt, chống rung, giảm nhiễu, đổi tốc độ, tách tiếng. | Thử nghiệm |
| **BeLe** · phong cảnh | Cứu trời cháy sáng, khử sương, cân đường chân trời. | Thử nghiệm |
| **BeMe** · dàn trang ảnh dự thi | Thả 2–12 ảnh → gợi ý bố cục bộ ảnh. | Thử nghiệm |

**Video hướng dẫn BeWe:** [Tiếng Việt](https://youtu.be/UTJIbcDbNtM) · [English](https://youtu.be/bRFpDfCYm7M)

### Dùng bản cài sẵn (khuyên dùng)
Tải tại [luuthanhdat.org/#phan-mem](https://luuthanhdat.org/#phan-mem) hoặc trang [Releases](../../releases), giải nén, chạy `BeWe.exe`. Không cần cài. Lần đầu Windows có thể báo "Windows protected your PC": bấm **More info → Run anyway** (phần mềm chưa có chữ ký số trả phí).

### Chạy từ mã nguồn
```
python 3.12
pip install -r requirements-win.txt      # macOS: requirements-mac.txt
```
Tải gói mô hình `models-<phiên bản>.zip` ở trang Releases, giải nén vào thư mục `models/`. Đặt `ffmpeg.exe` vào thư mục `ffmpeg/` (hoặc có sẵn trong PATH). Rồi chạy:
```
python bepro.py          # trang chủ BePro, tự chọn phần mềm theo việc
python apps/bewe.py      # mở thẳng BeWe
```
BeVe hiểu câu nói tự do nếu máy có [Ollama](https://ollama.com) và mô hình `qwen2.5` (chạy trên máy); không có thì hiểu theo từ khoá.

### Giấy phép
- Mã nguồn: **GNU AGPL-3.0** (xem [LICENSE](LICENSE)). Bạn được xem, sửa, phát hành lại, với điều kiện bản phát hành lại cũng mở mã nguồn theo AGPL-3.0 và giữ tên tác giả.
- **Tên và logo** BePro, BeSe, BeWe, BeVe, BeLe, BeMe không thuộc giấy phép trên (điều 7e AGPL-3.0): bản sửa đổi phát hành lại phải đổi tên và logo.
- Thư viện và mô hình AI đi kèm giữ giấy phép riêng: [licenses/THIRD-PARTY-NOTICES.txt](licenses/THIRD-PARTY-NOTICES.txt). Lưu ý: mô hình tìm mắt chim (học trên CUB-200-2011) và mô hình tách vùng mặt (CelebAMask-HQ) **chỉ được dùng phi thương mại**.
- Điều khoản sử dụng và quyền riêng tư: [licenses/DIEU-KHOAN-SU-DUNG.txt](licenses/DIEU-KHOAN-SU-DUNG.txt).

### Góp ý, báo lỗi
Mở mục [Issues](../../issues) hoặc liên hệ qua [luuthanhdat.org](https://luuthanhdat.org).

---

## English

BePro is a suite of 5 apps, each doing one job well. Your photos and videos **never leave your computer**: all AI runs locally, no internet, no account, no ads, and originals are never overwritten. 10 interface languages, Windows 10/11 and macOS.

| App | What it does | Status |
|---|---|---|
| **BeWe** · wildlife | Drop a whole folder of burst photos → auto-split into timelapse videos with the **animal's eye locked in the centre**, sharpness check, drops blurry frames, edge fill, 4K landscape + 9:16 vertical export, logo, camera data, shutter sound. Photo mode: AI denoise, sharpening. | Released |
| **BeSe** · portraits | Skin smoothing that keeps texture, eye brightening, body reshape, background removal, culling, batch sync. | Coming soon |
| **BeVe** · video | Chat in plain words: "merge these 6 videos into one with fades and export vertical for TikTok" → it does it. Trim, stabilize, denoise, speed, extract audio. | Preview |
| **BeLe** · landscapes | Recover blown skies, dehaze, level horizons. | Preview |
| **BeMe** · photo sets | Drop 2–12 photos → layout suggestions for a contest set. | Preview |

**BeWe tutorial:** [English](https://youtu.be/bRFpDfCYm7M) · [Tiếng Việt](https://youtu.be/UTJIbcDbNtM)

### Ready-to-run build (recommended)
Download from [luuthanhdat.org/#phan-mem](https://luuthanhdat.org/#phan-mem) or [Releases](../../releases), unzip and run `BeWe.exe`. No installation. If Windows shows "Windows protected your PC", click **More info → Run anyway** (the app isn't signed with a paid certificate yet).

### Run from source
```
python 3.12
pip install -r requirements-win.txt      # macOS: requirements-mac.txt
```
Download `models-<version>.zip` from Releases and unzip it into `models/`. Put `ffmpeg.exe` in `ffmpeg/` (or have it on PATH). Then:
```
python bepro.py          # BePro home, picks the right app for your task
python apps/bewe.py      # open BeWe directly
```
BeVe understands free-form requests if [Ollama](https://ollama.com) with the `qwen2.5` model is installed (runs locally); otherwise it uses keywords.

### License
- Source code: **GNU AGPL-3.0** (see [LICENSE](LICENSE)). You may read, modify and redistribute it, provided your release is also open source under AGPL-3.0 and keeps the author's name.
- The **names and logos** BePro, BeSe, BeWe, BeVe, BeLe and BeMe are not licensed (AGPL-3.0 section 7e): modified versions must use a different name and logo.
- Bundled libraries and AI models keep their own licences: [licenses/THIRD-PARTY-NOTICES.txt](licenses/THIRD-PARTY-NOTICES.txt). Note: the bird-eye model (trained on CUB-200-2011) and the face-parsing model (CelebAMask-HQ) are **for non-commercial use only**.

### Feedback
Open an [issue](../../issues) or get in touch via [luuthanhdat.org](https://luuthanhdat.org).

---

Copyright © 2026 Lưu Thành Đạt · [luuthanhdat.org](https://luuthanhdat.org)
