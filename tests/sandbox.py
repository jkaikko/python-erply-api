"""Opt-in sandbox checks. Never use application settings or production credentials."""
import fcntl
import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from erply_client import SANDBOX_CLUSTERS, ErplyError, Rejected, Session


def sandbox_session() -> Session:
    names = ("CLIENT_CODE", "USERNAME", "PASSWORD", "REGION")
    values = [os.environ.get("ERPLY_SANDBOX_" + name, "") for name in names]
    missing = [name for name, value in zip(names, values) if not value.strip()]
    if missing:
        sys.exit("Missing " + ", ".join("ERPLY_SANDBOX_" + name for name in missing))
    code, username, password, region = values
    if region not in SANDBOX_CLUSTERS:
        sys.exit("Unapproved sandbox cluster")
    session = Session(code, username, password, region)
    session.authenticate()
    return session


class Fixtures:
    def __init__(self) -> None:
        self.marker = "erply-test-" + uuid4().hex
        self._owned: dict[tuple[str, int], tuple[Callable[[], str], Callable[[], None]]] = {}

    def track(self, kind: str, identifier: int, read_marker: Callable[[], str],
              cleanup: Callable[[], None]) -> None:
        if kind not in {"brand", "category", "product", "customer", "address", "order"}:
            raise ValueError("Unsupported fixture")
        if type(identifier) is not int or identifier <= 0 or (kind, identifier) in self._owned:
            raise ValueError("Invalid fixture ID")
        self._owned[kind, identifier] = read_marker, cleanup

    def cleanup(self) -> None:
        for record, (read_marker, cleanup) in reversed(list(self._owned.items())):
            try:
                if read_marker() == self.marker:
                    cleanup()
                    del self._owned[record]
            except Exception:
                # Report only the run marker and IDs, never provider exception bodies.
                continue
        if self._owned:
            print("Retained for reconciliation", self.marker, list(self._owned), file=sys.stderr)
            raise ErplyError("Incomplete cleanup")


@contextmanager
def sandbox_run() -> Iterator[Fixtures]:
    with (Path.home() / ".erply-sandbox.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("A sandbox run is already active")
        fixtures = Fixtures()
        try:
            yield fixtures
        finally:
            fixtures.cleanup()


def main() -> None:
    try:
        with sandbox_run():
            sandbox_session().check_prerequisites()
            sys.exit("Prerequisite reads only. Verified sandbox PIM host and domain fixtures still required.")
    except Rejected as error:
        sys.exit(str(error))
    except ErplyError as error:
        sys.exit("Sandbox stopped: " + type(error).__name__)


if __name__ == "__main__":
    main()
