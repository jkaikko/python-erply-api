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
