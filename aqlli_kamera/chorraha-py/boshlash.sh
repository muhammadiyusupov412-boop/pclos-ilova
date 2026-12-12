#!/usr/bin/env bash
# Hammasini bir buyruq bilan tayyorlaydi va sinab ko'radi.
#
#   ./boshlash.sh
#
set -e
cd "$(dirname "$0")"

echo "── 1/4  ffmpeg tekshirilmoqda"
if ! command -v ffmpeg >/dev/null; then
  echo "   XATO: ffmpeg topilmadi. O'rnating:  sudo apt install ffmpeg"
  exit 1
fi
echo "   ✓ $(ffmpeg -version 2>/dev/null | head -1 | cut -c1-40)"

echo "── 2/4  Python muhiti"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r talablar.txt
echo "   ✓ kutubxonalar o'rnatildi"

echo "── 3/4  modellar"
for m in yolo11n_416.onnx pa100k_attr.onnx; do
  if [ ! -f "modellar/$m" ]; then
    echo "   XATO: modellar/$m topilmadi"
    exit 1
  fi
done
echo "   ✓ ikkala model joyida"

echo "── 4/4  testlar"
.venv/bin/python tests/test_core.py | tail -2

cat <<'TXT'

Tayyor. Endi:

  # videoni tahlil qilish
  .venv/bin/python -m kamera.cli VIDEO.mp4 --out natija/ \
      --tile 2 --video natija/belgilangan.mp4

  # brauzerda ko'rish
  ./veb/ishga-tushir.sh        ->  http://127.0.0.1:8787

Batafsil: README.md    Qisqacha holat: HOLAT.md
TXT
