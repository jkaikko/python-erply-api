# PIM product read pilot

On Linux with uv, run from the client checkout.

```sh
uv sync --locked --group generator --group typing
make update-specs
make generate
make check-generated
.venv/bin/python -m unittest discover -s pilot
.venv/bin/mypy --strict pilot/select_product.py pilot/update_specs.py pilot/test_contract.py
.venv/bin/python -m unittest discover
make check-wheel
```

Only update-specs retrieves the [EU10 Swagger contract](https://api-pim-eu10.erply.com/documentation/swagger/doc.json). Keep specs/pim.json out of Git pending redistribution review. A matching fetch also refreshes the tracked field inventory. A mismatch saves a separate candidate, reports changes and fails without replacing the input. Review the original and the diff before changing the version and digest in specs/manifest.toml. The weekly workflow reports changes once on the default branch. It cannot publish updates.

Generation and comparison run offline with the prepared environment and verified snapshot. The application wheel builds from committed sources without the generator or the snapshot. Its erply_pim import avoids the existing Django erply package in both applications. Treat erply/generated/erply_pim as disposable. Edit the selection and normalization steps and regenerate. The consumer check builds via sdist, installs locked dependencies outside the checkout and verifies imports, HTTP serialization and type errors. No live account calls are made.

OpenAPI Generator 7.14.0 remains provisional. The converter crashed on uint. The generated decoder rounded 1.234567890123456789 to 1.2345678901234567. CLI number mapping alone left float annotations intact, so the read pilot changes both the JSON decoder and generated response types. Verify outbound decimal encoding separately before writes. Product IDs are optional and the filter accepts a string without validating grammar. The alternative openapi-python-client 0.30.0 rejected Swagger 2. Live EAN and paging parity, expiry, retry and redirect behavior are still open.
