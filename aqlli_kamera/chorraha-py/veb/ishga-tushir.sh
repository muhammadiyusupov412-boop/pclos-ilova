#!/usr/bin/env bash
# Mahalliy veb interfeysni ishga tushiradi.
#   ./veb/ishga-tushir.sh          -> http://127.0.0.1:8787
#   PORT=9000 ./veb/ishga-tushir.sh
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -m veb.server --port "${PORT:-8787}"
