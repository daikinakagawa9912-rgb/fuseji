#!/bin/sh
# 初回だけ仮想環境を作り、アプリを起動する
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/ready-0.3.0 ]; then
    python3 -m venv .venv
    .venv/bin/python -m pip install -e .
    touch .venv/ready-0.3.0
fi
exec .venv/bin/python -m fuseji
