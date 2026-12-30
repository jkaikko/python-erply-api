"""Offline checks against the checksum-pinned PIM input."""
import json
import unittest
from unittest.mock import patch

from select_product import pim, select, snapshot
from update_specs import baseline, contract


class ContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = json.loads(snapshot.read_bytes())
        self.op = self.spec["paths"]["/v1/product"]["get"]

    def test_selection(self) -> None:
        selected = select(self.spec)
        self.assertEqual(list(selected["paths"]), ["/v1/product"])
        self.assertEqual(list(selected["paths"]["/v1/product"]), ["get"])
        self.assertEqual(self.op["operationId"], "get_v1_product")
        count = self.op["responses"]["200"]["headers"]["X-Total-Count"]
        self.assertEqual((count["type"], count["minimum"]), ("integer", 0))
        self.assertEqual(len(selected["definitions"]), 5)

    def test_duplicate(self) -> None:
        with patch.dict(pim, operations=pim["operations"] * 2):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                select(self.spec)

    def test_missing_schema(self) -> None:
        del self.op["responses"]["200"]["schema"]
        with self.assertRaisesRegex(ValueError, "response schema"):
            select(self.spec)

    def test_removed_operation(self) -> None:
        del self.spec["paths"]["/v1/product"]
        self.assertIn("REMOVED GET /v1/product", contract(self.spec))

    def test_field_and_parameter_drift(self) -> None:
        before = baseline.read_text().splitlines()
        product = self.spec["definitions"]["products.ProductResponse"]
        del product["properties"]["code2"]
        product["required"] = ["id"]
        self.op["parameters"][0]["required"] = True
        after = contract(self.spec)
        self.assertIn("products.ProductResponse.code2 string optional", set(before) - set(after))
        self.assertIn("products.ProductResponse.id integer required", set(after) - set(before))
        self.assertIn("GET /v1/product query fields string required", set(after) - set(before))
