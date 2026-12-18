#!/usr/bin/env bash
# Postür Ergonomisi Asistanı — Ubuntu/Linux ve macOS derleme betiği.
# scripts/build_windows.bat dosyasının Unix karşılığıdır.
#
# Kullanım:
#   bash scripts/build_unix.sh            # onedir (varsayılan, hızlı açılış)
#   bash scripts/build_unix.sh onefile    # tek dosya
#   bash scripts/build_unix.sh both       # her iki çıktı
#
# Ubuntu ön koşulu (PyQt6 ve OpenCV çalışma zamanı kütüphaneleri):
#   sudo apt install -y python3-venv libgl1 libegl1 libxkbcommon-x11-0 \
#        libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libnotify-bin

set -euo pipefail

MODE="${1:-onedir}"
case "$MODE" in
  onedir|onefile|both) ;;
  *) echo "Geçersiz mod: '$MODE'. onedir, onefile veya both kullanın." >&2; exit 1 ;;
esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VENV="$ROOT/.venv_unix"
if [ ! -d "$VENV" ]; then
  echo "==> Sanal ortam oluşturuluyor: $VENV"
  python3 -m venv "$VENV"
fi
PY="$VENV/bin/python"

echo "==> Bağımlılıklar yükleniyor"
"$PY" -m pip install --upgrade pip wheel setuptools
"$PY" -m pip install -r requirements.txt

echo "==> Uygulama ikonu üretiliyor"
"$PY" scripts/generate_icon.py

echo "==> Birim testleri çalıştırılıyor"
# Ekransız sunucularda (CI, SSH) Qt testleri için görüntü sunucusu gerekmez
QT_QPA_PLATFORM=offscreen "$PY" -m pytest -q

build_one() {
  local build_mode="$1"
  echo "==> PyInstaller derlemesi: $build_mode"
  ERGONOMI_BUILD_MODE="$build_mode" "$PY" -m PyInstaller --noconfirm --clean ergonomi_asistani.spec
}

if [ "$MODE" = "both" ]; then
  build_one onedir
  build_one onefile
else
  build_one "$MODE"
fi

# Kamerasız sunum/demo kısayolu (Demo_Modunda_Calistir.bat karşılığı)
if [ -d "dist/ErgonomiAsistani" ]; then
  cat > "dist/ErgonomiAsistani/demo_modunda_calistir.sh" <<'LAUNCHER'
#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
exec ./ErgonomiAsistani --demo
LAUNCHER
  chmod +x "dist/ErgonomiAsistani/demo_modunda_calistir.sh"
fi

echo
echo "==> Derleme tamamlandı. Çıktılar:"
[ -d "dist/ErgonomiAsistani.app" ] && echo "    dist/ErgonomiAsistani.app            (macOS uygulama paketi)"
[ -d "dist/ErgonomiAsistani" ]     && echo "    dist/ErgonomiAsistani/ErgonomiAsistani  (taşınabilir klasör)"
[ -f "dist/ErgonomiAsistani" ]     && echo "    dist/ErgonomiAsistani                (tek dosya)"
exit 0
