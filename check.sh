#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
./build.sh "$@"
python3 -m unittest discover -s tests -v
python3 tests/mutations.py
