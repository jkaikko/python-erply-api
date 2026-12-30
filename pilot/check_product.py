"""Exercise the installed pilot wheel without contacting Erply."""
from decimal import Decimal
from typing import TYPE_CHECKING, assert_type
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from erply_client import Session
from erply_pim import ApiClient, Configuration
from erply_pim.api.products_api import ProductsApi
from erply_pim.models.products_product_response import ProductsProductResponse
from pydantic import ValidationError
from urllib3 import HTTPResponse

config = Configuration(host="https://example.invalid", api_key={"cc": "demo", "sk": "synthetic"})
client = ApiClient(config)
api = ProductsApi(client)
ean = '[["code2","=","00123"]]'
with patch.object(client.rest_client.pool_manager, "request") as send:
    send.return_value = HTTPResponse(
        body=b'[{"id":7,"code2":"00123","price_with_tax":1.234567890123456789}]',
        status=200, headers={"Content-Type": "application/json"},
    )
    rows: list[ProductsProductResponse] = api.get_v1_product(
        filter=ean, skip=0, take=2, _request_timeout=(2.0, 5.0)
    )
    send.assert_called_once()
    method, url = send.call_args.args[:2]
    options = send.call_args.kwargs
    assert method == "GET" and urlsplit(url).path == "/v1/product"
    assert parse_qs(urlsplit(url).query) == {"filter": [ean], "skip": ["0"], "take": ["2"]}
    assert options["headers"]["clientCode"] == "demo"
    assert options["headers"]["sessionKey"] == "synthetic"
    assert options["timeout"].connect_timeout == 2 and options["timeout"].read_timeout == 5
    assert rows[0].id == 7 and rows[0].code2 == "00123" and rows[0].name is None
    assert rows[0].price_with_tax == Decimal("1.234567890123456789")
    send.return_value = HTTPResponse(body=b'[{"id":"invalid"}]', status=200,
                                     headers={"Content-Type": "application/json"})
    try:
        api.get_v1_product()
    except ValidationError:
        pass
    else:
        raise AssertionError("invalid product ID accepted")

if TYPE_CHECKING:
    session = Session("123", "test", "synthetic", "eu10")
    assert_type(session.products(), ProductsApi)
    # Strict mypy reports unused ignores if the wheel loses these constraints.
    api.get_v1_product(skip="one")  # type: ignore[arg-type]
    rows[0].missing  # type: ignore[attr-defined]
    api.get_v1_product()[0].code2.upper()  # type: ignore[union-attr]
    wrong: str = api.get_v1_product()  # type: ignore[assignment]
    ProductsProductResponse(code2=123)  # type: ignore[arg-type]
    client.call_api()  # type: ignore[call-arg]
