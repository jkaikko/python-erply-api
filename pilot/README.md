# PIM product read pilot

On Linux with uv and Python 3, run from the client checkout.

```sh
curl -fsSL https://api-pim-eu10.erply.com/documentation/swagger/doc.json -o /tmp/erply-pim.json
sh pilot/run.sh /tmp/erply-pim.json
```

The input digest pins EU10 version 1.143.24. Keep the original file outside Git pending redistribution review. The script needs package access. It makes no Erply calls. It selects GET /v1/product and five referenced definitions, assigns the absent operation ID, generates synchronous Python twice, compares package sources, builds a wheel and tests an isolated consumer. The application environment stays unchanged.

OpenAPI Generator 7.14.0 is a candidate pending sandbox parity. The Swagger converter crashed on the unsigned total header. Mapping it to integer with minimum zero preserves its meaning. The generated packaging placeholder NoLicense failed setuptools validation. Removing it confers no redistribution rights. The generated runtime requires urllib3, python-dateutil, pydantic and typing-extensions. The two generations compare source files only. Tool and dependency locks belong in S4.

The stock decoder rounded 1.234567890123456789 to 1.2345678901234567. Mapping number to Decimal with the CLI left the float annotation intact. The pilot adjusts both JSON decoding and generated response annotations. Keep the strict integer alternative for JSON integers. Verify outbound decimal encoding separately before writes. The schema allows absent IDs, so consumers must check identity before matching. The generated filter accepts a string and cannot validate the filter grammar.

The alternative openapi-python-client 0.30.0 rejected this Swagger 2 input because it requires OpenAPI 3. No account host is inferred from EU10. Live EAN and paging parity, expiry, retry and redirect behavior are still open.
