Erply InventoryAPI Python library
=================================

Please note this is API is currently work in progress and might change in future.

Build Status
============
.. image:: https://travis-ci.org/plaes/python-erply-api.svg?branch=master
    :target: https://travis-ci.org/plaes/python-erply-api

Installation
============

From a checkout with Python 3.13 or newer, run ``python -m pip install .``.

For development with uv, run::

    uv sync --locked
    uv run python -m unittest discover
    uv build

Usage
=====
.. code:: python

    from erply_api import Erply, ErplyAuth

    ERPLY_CUSTOMER_CODE = "eng"
    ERPLY_USERNAME = "demo"
    ERPLY_PASSWORD = "demouser"

    auth = ErplyAuth(ERPLY_CUSTOMER_CODE, ERPLY_USERNAME, ERPLY_PASSWORD)
    erply = Erply(auth)
    response = erply.getProducts()
    print (response.total)
    # Iterate over automatically paginated results
    for page in response:
        for product in page:
            print (product)

Swagger branch checks
=====================

Run ``make test``, ``make typecheck`` and ``make check-wheel`` for offline
checks. See `the pilot guide <pilot/README.md>`_ for regeneration.
The installed ``erply_client.Session`` provides a generated ``products()``
client for the EU10 read pilot. Use one session per account and worker.
The Django applications still use the legacy module.

Sandbox preflight
-----------------

``make test-sandbox`` is a live, opt-in Linux command. Export the four
variables listed in ``tests/sandbox.env.example`` from a private environment.
Use a numeric sandbox account code. Set the region to the cluster label
from the back-office URL, as described in
`Erply's sandbox guide <https://wiki.erply.com/article/504-sandbox-accounts>`_
(t10, t2 or p2-sb). Do not store credentials in the checkout.

The command locks runs for the local user, authenticates at the account's
HTTPS API and requires the returned login URL to match the cluster and
account exactly. It checks for nonempty warehouse, VAT, customer group,
address type, product group and currency results. It stops with a nonzero
exit even after successful reads until the account-specific PIM endpoint,
fixture IDs and domain workflows are verified. No writes or payments are
enabled. Cleanup and ownership checks currently use synthetic tests only.
