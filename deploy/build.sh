#!/usr/bin/env bash
set -euo pipefail
python -m pip install 'torch>=2.2,<3' --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-cloud.txt
python -m pip check
