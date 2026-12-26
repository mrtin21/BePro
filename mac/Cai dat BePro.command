#!/bin/bash
# Cài bộ BePro trên macOS từ mã nguồn (không cần đóng gói). Bấm đúp file này trong Finder.
# Lần đầu macOS chặn: chuột phải file > Mở > Mở. Cần mạng MỘT LẦN để tải thư viện Python (~400 MB);
# sau đó phần mềm chạy hoàn toàn offline, không gửi ảnh đi đâu.
#
# Làm gì:
#   1. Tìm Python 3.12 (cài từ python.org nếu chưa có).
#   2. Tạo môi trường riêng ở ~/Library/Application Support/BePro/venv, cài thư viện theo requirements-mac.txt.
#   3. Tạo 6 ứng dụng nhỏ BePro, BeSe, BeMe, BeWe, BeLe, BeVe trong thư mục ~/Applications (có biểu tượng),
#      mở như app bình thường từ Launchpad / Spotlight / Finder.
# Gỡ: xoá ~/Applications/Be*.app và thư mục ~/Library/Application Support/BePro.
set -e
cd "$(dirname "$0")/.."
SRC="$(pwd)"
DATA="$HOME/Library/Application Support/BePro"
VENV="$DATA/venv"
APPS="$HOME/Applications"

echo "== Cài BePro từ: $SRC"
PY=""
for c in python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  echo ""
  echo "Chưa có Python 3.12. Hãy tải bản 'macOS 64-bit universal2 installer' tại:"
  echo "    https://www.python.org/downloads/release/python-3120/  (hoặc bản 3.12.x mới nhất)"
  echo "cài xong rồi bấm đúp lại file này."
  open "https://www.python.org/downloads/macos/"
  read -n 1 -s -r -p "Bấm phím bất kỳ để đóng."
  exit 1
fi
echo "== Python: $PY"

mkdir -p "$DATA" "$APPS"
if [ ! -x "$VENV/bin/python" ]; then
  "$PY" -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip >/dev/null
grep -v -i pyinstaller requirements-mac.txt > "$DATA/req.txt"
"$VENV/bin/python" -m pip install -r "$DATA/req.txt"

make_app () {   # $1 tên app, $2 file chạy (tương đối với mã nguồn)
  local NAME="$1" ENTRY="$2" A="$APPS/$1.app"
  rm -rf "$A"
  mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources"
  cat > "$A/Contents/MacOS/$NAME" <<EOS
#!/bin/bash
cd "$SRC"
exec "$VENV/bin/python" "$SRC/$ENTRY" "\$@"
EOS
  chmod +x "$A/Contents/MacOS/$NAME"
  cp "$SRC/assets/icon_$NAME.icns" "$A/Contents/Resources/icon.icns" 2>/dev/null || true
  VER=$(sed -n "s/^VERSION = '\(.*\)'/\1/p" "$SRC/engine/version.py")
  cat > "$A/Contents/Info.plist" <<EOS
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$NAME</string>
  <key>CFBundleDisplayName</key><string>$NAME</string>
  <key>CFBundleIdentifier</key><string>org.luuthanhdat.$(echo $NAME | tr A-Z a-z)</string>
  <key>CFBundleExecutable</key><string>$NAME</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Ảnh, video, thư mục</string>
    <key>CFBundleTypeRole</key><string>Editor</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>LSItemContentTypes</key><array>
      <string>public.image</string><string>public.camera-raw-image</string>
      <string>public.movie</string><string>public.folder</string></array>
  </dict></array>
</dict></plist>
EOS
  echo "   tạo $A"
}
make_app BePro bepro.py
make_app BeSe  app.py
make_app BeMe  apps/beme_dethi.py
make_app BeWe  apps/bewe.py
make_app BeLe  apps/bele.py
make_app BeVe  apps/beve.py

if ! command -v ffmpeg >/dev/null 2>&1 && [ ! -x "$SRC/ffmpeg/ffmpeg" ]; then
  echo ""
  echo "Lưu ý: BeVe và video timelapse của BeWe cần ffmpeg. Cài bằng Homebrew (brew.sh):  brew install ffmpeg"
  echo "hoặc chép ffmpeg + ffprobe (bản tĩnh cho Mac) vào thư mục: $SRC/ffmpeg"
fi
echo ""
echo "== Xong. Mở BePro trong ~/Applications (hoặc gõ BePro vào Spotlight)."
echo "   Đừng xoá / di chuyển thư mục mã nguồn: $SRC"
open "$APPS/BePro.app" || true
read -n 1 -s -r -p "Bấm phím bất kỳ để đóng."
