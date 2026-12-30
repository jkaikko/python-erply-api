"""Authenticated transport for generated operations. One session per account and worker."""
import json
import re
from collections.abc import Mapping
from decimal import Decimal
from time import monotonic
from urllib.parse import urlencode

from pydantic import TypeAdapter
from urllib3 import PoolManager, Timeout
from urllib3.exceptions import HTTPError, SSLError
from urllib3.response import BaseHTTPResponse

from erply_pim import ApiClient, Configuration
from erply_pim.api.products_api import ProductsApi
from erply_pim.models.products_product_response import ProductsProductResponse

PIM_HOSTS = {"eu10": "https://api-pim-eu10.erply.com"}
SANDBOX_LOOKUPS = ("getWarehouses", "getVatRates", "getCustomerGroups", "getAddressTypes",
                   "getProductGroups", "getCurrencies")
SANDBOX_CLUSTERS = frozenset({"t10", "t2", "p2-sb"})


class ErplyError(Exception):
    """Only sanitized errors cross this boundary."""


class AuthenticationError(ErplyError):
    pass


class PermissionDenied(ErplyError):
    pass


class RateLimited(ErplyError):
    def __init__(self, retry_after: int | None):
        super().__init__("Rate limited")
        self.retry_after = retry_after


class InvalidResponse(ErplyError):
    pass


class TransportError(ErplyError):
    pass


class TLSFailure(TransportError):
    pass


class Rejected(ErplyError):
    pass


class AmbiguousWrite(ErplyError):
    pass


def check_status(response: BaseHTTPResponse, *, write: bool) -> None:
    status = response.status
    if status == 401:
        raise AuthenticationError
    if status == 403:
        raise PermissionDenied
    if status == 429:
        delay = response.headers.get("Retry-After", "")
        raise RateLimited(int(delay) if re.fullmatch(r"[0-9]{1,9}", delay) else None)
    if write and (status >= 500 or status == 408 or 300 <= status < 400):
        raise AmbiguousWrite
    if status >= 500:
        raise TransportError
    if not 200 <= status < 300:
        raise Rejected(f"HTTP {status}")


class Session(PoolManager):
    def __init__(self, code: str, username: str, password: str, region: str) -> None:
        if not re.fullmatch(r"[0-9]{1,63}", code) or not username or not password:
            raise AuthenticationError("Invalid account credentials")
        if region not in SANDBOX_CLUSTERS and region not in PIM_HOSTS:
            raise AuthenticationError("Unapproved region")
        super().__init__(cert_reqs="CERT_REQUIRED", retries=False)
        self.code = code
        self.region = region
        self._credentials = {"username": username, "password": password}
        self._key = ""
        self._expires = 0.0

    def _send(self, method: str, url: str, *, headers: Mapping[str, str],
              write: bool, body: str | None = None) -> BaseHTTPResponse:
        try:
            response = super().request(
                method, url, body=body, headers=headers, redirect=False, retries=False,
                timeout=Timeout(connect=3.0, read=15.0), preload_content=True,
            )
        except SSLError:
            raise TLSFailure("TLS failure") from None
        except (HTTPError, OSError):
            raise (AmbiguousWrite() if write else TransportError()) from None
        check_status(response, write=write)
        return response

    def _legacy_read(self, operation: str) -> list[dict[str, object]]:
        if operation == "verifyUser":
            params = self._credentials
        elif self.region in SANDBOX_CLUSTERS and operation in SANDBOX_LOOKUPS:
            params = {"sessionKey": self.authenticate()}
        else:
            raise Rejected("Unsupported legacy operation")
        form = urlencode(dict(params, request=operation, clientCode=self.code))
        response = self._send("POST", f"https://{self.code}.erply.com/api/", body=form, write=False,
                              headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            data = json.loads(response.data)
            status = data["status"]
            error = status["errorCode"]
            if type(error) is not int or status.get("request", operation) != operation:
                raise InvalidResponse
            if error == 1002:
                raise RateLimited(60 * (60 - (int(status["requestUnixTime"]) // 60) % 60) + 1)
            if error == 1060:
                raise PermissionDenied
            if error != 0 or status["responseStatus"] != "ok":
                if operation == "verifyUser" or error == 1054:
                    self._key = ""
                    raise AuthenticationError
                raise Rejected(operation)
            records = data["records"]
            if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
                raise InvalidResponse
            return records
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            raise InvalidResponse("Invalid legacy response") from None

    def check_prerequisites(self) -> None:
        if self.region not in SANDBOX_CLUSTERS:
            raise Rejected("Unapproved sandbox cluster")
        for lookup in SANDBOX_LOOKUPS:
            if not self._legacy_read(lookup):
                raise Rejected("Missing sandbox prerequisite for " + lookup)

    def authenticate(self) -> str:
        if self._key and monotonic() < self._expires:
            return self._key
        self._key = ""
        started = monotonic()
        try:
            record, = self._legacy_read("verifyUser")
            if record["loginUrl"] != f"https://{self.region}.erply.com/{self.code}/":
                raise AuthenticationError("Account or cluster mismatch")
            key, lifetime = record["sessionKey"], record["sessionLength"]
            if not isinstance(key, str) or not re.fullmatch(r"[!-~]+", key):
                raise InvalidResponse
            if type(lifetime) is not int or not 0 < lifetime <= 2**31 - 1:
                raise InvalidResponse
        except (ValueError, KeyError, TypeError):
            raise InvalidResponse("Invalid authentication response") from None
        self._expires = started + lifetime
        self._key = key
        return key

    def request(self, method: str, url: str, body: object = None, fields: object = None,
                headers: object = None, json: object = None, **kw: object) -> BaseHTTPResponse:
        host = PIM_HOSTS.get(self.region)
        if not host or url.partition("?")[0] != host + "/v1/product" or method != "GET":
            raise Rejected("Unapproved service URL")
        if body is not None or fields or json is not None:
            raise Rejected("Unexpected read payload")
        auth_headers = {"Accept": "application/json"}
        for attempt in range(2):
            auth_headers.update(clientCode=self.code, sessionKey=self.authenticate())
            try:
                response = self._send(method, url, headers=auth_headers, write=False)
            except AuthenticationError:
                self._key = ""
                if attempt:
                    raise
            except TransportError as exc:
                if attempt or isinstance(exc, TLSFailure):
                    raise
            else:
                media = response.headers.get("Content-Type", "").lower().replace(" ", "")
                if response.status != 200 or media not in ("application/json", "application/json;charset=utf-8"):
                    raise InvalidResponse
                try:
                    response.data.decode("utf-8")
                except UnicodeDecodeError:
                    raise InvalidResponse from None
                if not response.data:
                    raise InvalidResponse
                return response
        raise TransportError

    def products(self) -> ProductsApi:
        host = PIM_HOSTS.get(self.region)
        if not host:
            raise Rejected("No verified PIM host for this cluster")
        client = _ProductClient(Configuration(host=host))
        client.rest_client.pool_manager = self
        return ProductsApi(client)


class _ProductClient(ApiClient):
    # The generated decoder accepts null list entries and treats empty objects as empty pages.
    def deserialize(self, response_text: str, response_type: str,
                    content_type: str | None) -> list[ProductsProductResponse]:
        if response_type != "List[ProductsProductResponse]":
            raise InvalidResponse
        try:
            data = json.loads(response_text, parse_float=Decimal)
            return TypeAdapter(list[ProductsProductResponse]).validate_python(data, strict=True)
        except (ValueError, TypeError):
            raise InvalidResponse("Invalid product page") from None
