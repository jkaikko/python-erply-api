#!/bin/sh
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
uv build --out-dir "$work/dist"
uv export --locked --no-dev --group typing --no-emit-project --output-file "$work/requirements.txt" >/dev/null
cp pilot/check_product.py "$work/"
cp tests/test_transport.py "$work/"
cd "$work"
uv venv --python 3.13
uv pip install --require-hashes -r requirements.txt
uv pip install --no-deps dist/*.whl
uv pip check
.venv/bin/python -I -c 'from erply_api import Erply, ErplyAuth, ErplyBulkRequest, ErplyAPILimitException'
.venv/bin/python -I check_product.py
.venv/bin/python -m unittest test_transport
.venv/bin/python -m mypy --strict check_product.py
