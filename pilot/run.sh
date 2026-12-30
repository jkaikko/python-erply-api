#!/bin/sh
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
.venv/bin/python pilot/select_product.py "$work"
out="$work/client/erply_pim"
if [ "$MODE" = check-generated ]; then
    diff -ru --exclude=__pycache__ erply/generated/erply_pim "$out"
else
    mkdir -p erply/generated
    rm -rf erply/generated/erply_pim
    mv "$out" erply/generated/
fi
