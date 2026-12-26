#!/bin/sh
set -eu
export UV_CACHE_DIR=/tmp/qa-uv
uv sync --locked
.venv/bin/python infra/configure.py
command -v chromium
mkdir -p .browsers/ffmpeg-1013
ln -sf "$(command -v ffmpeg)" .browsers/ffmpeg-1013/ffmpeg-linux
