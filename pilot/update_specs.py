"""Fetch the public candidate explicitly. Never replace a reviewed input on drift."""
import difflib
import hashlib
import json
import sys
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from select_product import pim, select, snapshot

baseline = Path("specs/pim.contract")


def contract(spec: dict[str, Any]) -> list[str]:
    lines = []
    for entry in pim["operations"]:
        method, path = entry.split()
        op = spec["paths"].get(path, {}).get(method.lower())
        if op is None:
            lines.append(f"REMOVED {entry}")
            continue
        lines.append(f"{entry} {hashlib.sha256(json.dumps(op, sort_keys=True).encode()).hexdigest()}")
        for param in op.get("parameters", []):
            required = "required" if param.get("required") else "optional"
            lines.append(f"{entry} {param['in']} {param['name']} {param.get('type')} {required}")
    try:
        models = select(spec)["definitions"]
    except (KeyError, ValueError) as error:
        lines.append(f"BLOCKED {error}")
    else:
        for name, model in models.items():
            for field, prop in model.get("properties", {}).items():
                required = "required" if field in model.get("required", []) else "optional"
                kind = prop.get("type") or prop.get("$ref")
                lines.append(f"{name}.{field} {kind} {required}")
    return sorted(lines)


if __name__ == "__main__":
    with urlopen(pim["url"], timeout=30) as response:
        raw = response.read()
    digest = hashlib.sha256(raw).hexdigest()
    spec = json.loads(raw)
    print("PIM", spec["info"]["version"], digest)
    lines = contract(spec)
    if digest != pim["sha256"]:
        Path("specs/pim.candidate.json").write_bytes(raw)
        print("\n".join(difflib.unified_diff(
            baseline.read_text().splitlines(), lines, "reviewed", "candidate", lineterm=""
        )))
        sys.exit("Upstream changed. Review specs/pim.candidate.json before updating the pin.")
    if any(line.startswith(("REMOVED ", "BLOCKED ")) for line in lines):
        sys.exit("Invalid pinned contract")
    snapshot.write_bytes(raw)
    baseline.write_text("\n".join(lines) + "\n")
