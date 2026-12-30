import os
from contextlib import redirect_stderr
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

from urllib3 import PoolManager

from erply_client import SANDBOX_LOOKUPS, AuthenticationError, ErplyError, Rejected
from tests.sandbox import main, sandbox_run, sandbox_session
from tests.test_transport import login, reply


class SandboxTests(TestCase):
    def setUp(self):
        self.env = self.enterContext(patch.dict(os.environ, {
            "HOME": self.enterContext(TemporaryDirectory()),
            "ERPLY_SANDBOX_REGION": "t10", "ERPLY_SANDBOX_CLIENT_CODE": "123",
            "ERPLY_SANDBOX_USERNAME": "test", "ERPLY_SANDBOX_PASSWORD": "private",
        }, clear=True))
        self.send = self.enterContext(patch.object(PoolManager, "urlopen", autospec=True))

    def test_require_dedicated_credentials_and_cluster(self):
        self.env["ERPLY_SANDBOX_REGION"] = "eu10"
        with self.assertRaisesRegex(SystemExit, "Unapproved"):
            sandbox_session()
        del self.env["ERPLY_SANDBOX_USERNAME"]
        self.env["ERPLY_USERNAME"] = "production"
        with self.assertRaisesRegex(SystemExit, "ERPLY_SANDBOX_USERNAME"):
            sandbox_session()
        self.send.assert_not_called()

    def test_no_read_after_wrong_account(self):
        self.send.side_effect = [login("t10", "456")]
        with self.assertRaises(AuthenticationError):
            sandbox_session()
        self.send.assert_called_once()

    def test_no_fallback_to_eu10(self):
        self.send.side_effect = [login("t10"), reply({"status": {"errorCode": 0, "responseStatus": "ok"}, "records": []})]
        session = sandbox_session()
        with self.assertRaises(Rejected):
            session.products()
        with self.assertRaisesRegex(Rejected, "getWarehouses"):
            session.check_prerequisites()

    def test_read_only_preflight(self):
        self.send.side_effect = [login("t10")] + [
            reply({"status": {"errorCode": 0, "responseStatus": "ok"}, "records": [{"id": 1}]}) for _ in SANDBOX_LOOKUPS]
        with self.assertRaisesRegex(SystemExit, "Prerequisite reads only"):
            main()
        self.assertEqual([parse_qs(call.kwargs["body"])["request"][0]
                          for call in self.send.call_args_list], ["verifyUser", *SANDBOX_LOOKUPS])

    def test_cleanup_after_failure_and_lock(self):
        calls = []
        with self.assertRaisesRegex(RuntimeError, "test failure"):
            with sandbox_run() as run:
                with self.assertRaisesRegex(SystemExit, "already active"):
                    with sandbox_run():
                        self.fail()
                for kind in ("customer", "order"):
                    run.track(kind, 1, lambda: run.marker, lambda k=kind: calls.append(k))
                raise RuntimeError("test failure")
        self.assertEqual(calls, ["order", "customer"])

    def test_cleanup_preserves_foreign_records_and_redacts_errors(self):
        stderr = StringIO()
        foreign, owned = Mock(), Mock()
        with redirect_stderr(stderr), self.assertRaises(ErplyError):
            with sandbox_run() as run:
                run.track("brand", 1, lambda: run.marker, owned)
                run.track("category", 2, lambda: "someone-else", foreign)
                run.track("order", 3, lambda: run.marker, Mock(side_effect=RuntimeError("private")))
        foreign.assert_not_called()
        owned.assert_called_once()
        self.assertNotIn("private", stderr.getvalue())
        self.assertIn("('order', 3)", stderr.getvalue())
