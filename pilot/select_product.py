"""Extract the S3 operation from the reviewed EU10 Swagger snapshot."""
import hashlib
import json
import sys
from pathlib import Path

raw = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(raw).hexdigest() != "a6d5d7dc77c505f49642ee4da48ff05ffacf5bf9eae18f8ccaf8637ec1567398":
    sys.exit("Unexpected PIM specification. Review upstream changes before regenerating.")
spec = json.loads(raw)
operation = spec["paths"]["/v1/product"]["get"]
# Swagger 2 has no uint primitive. Preserve the count and its unsigned range.
count = operation["responses"]["200"]["headers"]["X-Total-Count"]
assert count["type"] == "uint"
count.update(type="integer", minimum=0)
operation.setdefault("operationId", "get_v1_product")
spec["paths"] = {"/v1/product": {"get": operation}}
definitions = spec.pop("definitions")
selected = spec["definitions"] = {}


def collect(node):
    if isinstance(node, list):
        for item in node:
            collect(item)
    elif isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].removeprefix("#/definitions/")
            if name not in selected:
                selected[name] = definitions[name]
                collect(selected[name])
        for item in node.values():
            collect(item)


collect(operation)
assert "products.ProductResponse" in selected
json.dump(spec, sys.stdout, sort_keys=True)
