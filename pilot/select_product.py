"""Select the reviewed PIM read contract and its local dependencies."""
import hashlib
import json
import re
import subprocess
import sys
from importlib.metadata import version
import tomllib
from pathlib import Path
from typing import Any

manifest = tomllib.loads(Path("specs/manifest.toml").read_text())
pim = manifest["pim"]
snapshot = Path("specs/pim.json")


def select(spec: dict[str, Any]) -> dict[str, Any]:
    paths = spec.pop("paths")
    spec["paths"] = {}
    definitions = spec.pop("definitions")
    selected = spec["definitions"] = {}
    spec.pop("tags", None)
    spec["info"].pop("description", None)

    def collect(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                collect(item)
        elif isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"]
                if not ref.startswith("#/definitions/"):
                    raise ValueError(f"Unsupported reference {ref}")
                name = ref.removeprefix("#/definitions/")
                if name not in selected:
                    selected[name] = definitions[name]
                    collect(selected[name])
            for value in node.values():
                collect(value)

    ids = set()
    for entry in pim["operations"]:
        method, path = entry.lower().split()
        op = paths[path][method]
        key = op.setdefault("operationId", re.sub(r"[^a-z0-9]+", "_", method + path))
        if not key or key in ids:
            raise ValueError(f"Invalid or duplicate operation ID {key}")
        ids.add(key)
        response = op["responses"]["200"]
        if response.get("schema") != {"type": "array", "items": {"$ref": "#/definitions/products.ProductResponse"}}:
            raise ValueError(f"Review changed response schema for {entry}")
        count = response["headers"]["X-Total-Count"]
        if count["type"] != "uint":
            raise ValueError("Review changed X-Total-Count type")
        count.update(type="integer", minimum=0)
        spec["paths"].setdefault(path, {})[method] = op
        collect(op)
    return spec


if __name__ == "__main__":
    raw = snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pim["sha256"]:
        sys.exit("Unexpected PIM specification. Review upstream changes before regenerating.")
    spec = json.loads(raw)
    if spec["info"]["version"] != pim["version"]:
        sys.exit("Snapshot version differs from manifest")
    g = manifest["generator"]
    if version("openapi-generator-cli") != g["version"]:
        sys.exit("Generator version mismatch")
    work = Path(sys.argv[1])
    source = work / "selected.json"
    source.write_text(json.dumps(select(spec), sort_keys=True))
    subprocess.run([
        ".venv/bin/openapi-generator-cli", "generate", "-i", source,
        "-g", g["language"], "-o", work / "client",
        "--additional-properties=" + g["properties"],
    ], check=True)
    # shortcut: read-only pilot, review wire encoding before generating writes.
    package = work / "client/erply_pim"
    for file in package.rglob("*.py"):
        text = file.read_text()
        if file.name == "api_client.py":
            text = text.replace("import json\n", "import json\nfrom decimal import Decimal\n")
            text = text.replace("json.loads(response_text)", "json.loads(response_text, parse_float=Decimal)")
        if file.name == "products_product_response.py":
            text = text.replace(
                "from pydantic import BaseModel",
                "from decimal import Decimal\nfrom typing import Annotated\nfrom pydantic import Strict, BaseModel",
            )
            text = text.replace("Union[StrictFloat, StrictInt]", "Union[Annotated[Decimal, Strict()], StrictInt]")
        file.write_text("\n".join(line.rstrip() for line in text.rstrip().splitlines()) + "\n")
