#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

. .venv-wsl/bin/activate
export PYTHONPATH="$ROOT_DIR"

exec python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000 "$@"
