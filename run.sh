#!/usr/bin/env bash
# 薄壳入口：完整流水线的编排在 arcpkg 包内（python -m arcpkg run）。
# 各步骤可单独执行，见 `pixi run python -m arcpkg --help`。
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"
exec pixi run python -m arcpkg run "$@"
