#!/bin/zsh
set -eu
cd "$(dirname "$0")"
if [[ -x .venv/bin/python3 ]]; then
    python_bin=.venv/bin/python3
else
    python_bin=python3
fi
if ! "$python_bin" -B -c 'import hid' 2>/dev/null; then
    echo '请先在此目录按 README.md 的 macOS 步骤安装 hidapi。'
    exit 1
fi
exec "$python_bin" -B native.py "$@"
