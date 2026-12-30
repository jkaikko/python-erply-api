#!/bin/sh
# Usage: sh pilot/run.sh /path/to/eu10-pim.json
set -eu
pilot=$(dirname "$(realpath "$0")")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 "$pilot/select_product.py" "$1" > "$work/selected.json"
cd "$work"
uv venv --python 3.13
uv pip install openapi-generator-cli==7.14.0 jdk4py==25.0.5.1
for out in client repeat; do
    .venv/bin/openapi-generator-cli generate -i selected.json -g python -o "$out" \
        --additional-properties=packageName=erply_pim,hideGenerationTimestamp=true
    # The generator emits an invalid SPDX placeholder for this unlicensed input.
    sed -i '/^license = "NoLicense"$/d' "$out/pyproject.toml"
    # shortcut: read-only pilot, review wire encoding before generating writes.
    sed -i '/^import json$/a from decimal import Decimal
        s/json.loads(response_text)/json.loads(response_text, parse_float=Decimal)/g' "$out/erply_pim/api_client.py"
    sed -i '/^from pydantic import BaseModel/i from decimal import Decimal\nfrom typing import Annotated\nfrom pydantic import Strict
        s/Union\[StrictFloat, StrictInt\]/Union[Annotated[Decimal, Strict()], StrictInt]/g' \
        "$out/erply_pim/models/products_product_response.py"
done
diff -r client/erply_pim repeat/erply_pim
uv build client --wheel
uv venv --python 3.13 consumer
uv pip install --python consumer/bin/python client/dist/*.whl mypy==2.5.0
consumer/bin/python "$pilot/check_product.py"
consumer/bin/python -m mypy --strict "$pilot/check_product.py"
