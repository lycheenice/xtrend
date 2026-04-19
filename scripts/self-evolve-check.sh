#!/usr/bin/env bash
# Run before any auto-merge from an `auto/*` branch. Fails = block merge.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "[self-evolve] running pytest..."
uv run pytest -q

echo "[self-evolve] running tick dry-run (mock adapters)..."
XTREND_DRY_RUN=1 uv run xtrend tick --since-hours 1 || {
    echo "[self-evolve] dry-run failed"
    exit 1
}

echo "[self-evolve] ok"
