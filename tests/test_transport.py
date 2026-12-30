import json
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs

from urllib3 import HTTPResponse, PoolManager
from urllib3.exceptions import ReadTimeoutError, SSLError

from erply_client import (
    AmbiguousWrite, AuthenticationError, InvalidResponse, PermissionDenied,
    RateLimited, Rejected, Session, TLSFailure, TransportError,
)


def reply(data, status=200, **headers):
    return HTTPResponse(status=status, headers={"Content-Type": "application/json", **headers},
                        body=data if isinstance(data, bytes) else json.dumps(data).encode())


def login(region="eu10", code="123", key="synthetic"):
    return reply({"status": {"responseStatus": "ok", "errorCode": 0},
                  "records": [{"loginUrl": f"https://{region}.erply.com/{code}/",
                               "sessionKey": key, "sessionLength": 60}]})


class TransportTests(TestCase):
    def setUp(self):
        self.send = self.enterContext(patch.object(PoolManager, "urlopen", autospec=True))
        self.session = Session("123", "user", "private", "eu10")
        self.get = self.session.products().get_v1_product

    def test_wire_and_reuse(self):
        self.send.side_effect = [login(), reply(b'[{"id":7,"price_with_tax":1.234567890123456789}]'), reply([])]
        self.assertEqual(self.get(take=1)[0].price_with_tax, Decimal("1.234567890123456789"))
        self.assertEqual(self.get(skip=1), [])
        auth, first, second = self.send.call_args_list
        self.assertEqual(auth.args[1:3], ("POST", "https://123.erply.com/api/"))
        self.assertEqual(parse_qs(auth.kwargs["body"])["request"], ["verifyUser"])
        self.assertEqual(first.args[2], "https://api-pim-eu10.erply.com/v1/product?take=1")
        self.assertEqual(second.kwargs["headers"]["sessionKey"], "synthetic")
        self.assertEqual(second.kwargs["headers"]["clientCode"], "123")
        self.assertEqual(self.session.connection_pool_kw["cert_reqs"], "CERT_REQUIRED")
        for sent in self.send.call_args_list:
            self.assertFalse(sent.kwargs["redirect"])
            self.assertFalse(sent.kwargs["retries"])
            self.assertEqual(sent.kwargs["timeout"].connect_timeout, 3)
            self.assertEqual(sent.kwargs["timeout"].read_timeout, 15)

    def test_expiry(self):
        self.send.side_effect = [login(), reply([]), login(key="renewed"), reply([])]
        with patch("erply_client.monotonic", side_effect=[10, 70, 70]):
            self.get()
            self.get()
        self.assertEqual(self.send.call_args.kwargs["headers"]["sessionKey"], "renewed")

    def test_one_refresh(self):
        self.send.side_effect = [login(), reply({}, 401), login(), reply({}, 401)]
        with self.assertRaises(AuthenticationError):
            self.get()
        self.assertEqual(self.send.call_count, 4)

    def test_bounded_read_retry(self):
        self.send.side_effect = [login(), ReadTimeoutError(None, "/", "private"), reply({}, 503)]
        with self.assertRaises(TransportError):
            self.get()
        self.assertEqual(self.send.call_count, 3)

    def test_errors_are_sanitized(self):
        for result, error in [(reply({}, 403), PermissionDenied), (reply({}, 302, Location="https://invalid"), Rejected),
                              (reply({}, 400), Rejected), (SSLError("private"), TLSFailure),
                              (reply({}), InvalidResponse), (reply([None]), InvalidResponse),
                              (reply(b"\xff"), InvalidResponse), (reply([], **{"Content-Type": "text/html"}), InvalidResponse),
                              (reply([{"id": "private"}]), InvalidResponse), (reply(b"private"), InvalidResponse)]:
            with self.subTest(error=error):
                self.send.reset_mock()
                self.send.side_effect = [result]
                self.session._key = "valid"
                self.session._expires = float("inf")
                with self.assertRaises(error) as caught:
                    self.get()
                self.assertNotIn("private", str(caught.exception))
                self.assertEqual(self.send.call_count, 1)

    def test_quota(self):
        self.send.side_effect = [login(), reply({}, 429, **{"Retry-After": "17"})]
        with self.assertRaises(RateLimited) as caught:
            self.get()
        self.assertEqual(caught.exception.retry_after, 17)

    def test_no_write_replay(self):
        for failure in (ReadTimeoutError(None, "/", "private"), reply({}, 503), reply({}, 307)):
            self.send.reset_mock()
            self.send.side_effect = [failure]
            with self.assertRaises(AmbiguousWrite):
                self.session._send("POST", "https://example.invalid/", headers={}, write=True)
            self.send.assert_called_once()

    def test_account_and_destination(self):
        with self.assertRaises(AuthenticationError):
            Session("123@other", "u", "p", "eu10")
        with self.assertRaises(Rejected):
            self.session.request("GET", "https://api-pim-eu10.erply.com.evil.invalid/v1/product")
        self.send.assert_not_called()
        for result in (login(code="124"), login(region="t10")):
            self.send.side_effect = [result]
            with self.assertRaises(AuthenticationError):
                self.get()

    def test_invalid_authentication(self):
        for result, error in [
            (reply({"status": {"errorCode": 1054}}), AuthenticationError),
            (reply({"status": {"errorCode": 1060}}), PermissionDenied),
            (reply({"status": {"errorCode": 0, "responseStatus": "ok"}, "records": [{}]}), InvalidResponse),
            (reply(b"private"), InvalidResponse),
        ]:
            with self.subTest(error=error):
                self.send.side_effect = [result]
                with self.assertRaises(error):
                    self.get()

    def test_legacy_quota_preserves_countdown(self):
        self.send.side_effect = [reply({"status": {"errorCode": 1002, "requestUnixTime": 59 * 60}})]
        with self.assertRaises(RateLimited) as caught:
            self.get()
        self.assertEqual(caught.exception.retry_after, 61)

    def test_successful_refresh(self):
        self.send.side_effect = [login(), reply({}, 401), login(key="fresh"), reply([])]
        self.assertEqual(self.get(), [])
        self.assertEqual(self.send.call_args.kwargs["headers"]["sessionKey"], "fresh")

    def test_no_legacy_write_or_payment(self):
        for operation in ("saveSalesDocument", "savePayment"):
            with self.assertRaises(Rejected):
                self.session._legacy_read(operation)
        self.send.assert_not_called()
