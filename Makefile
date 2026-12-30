.PHONY: update-specs generate check-generated check-wheel

update-specs:
	uv run --locked --no-sync python pilot/update_specs.py

generate check-generated:
	MODE=$@ sh pilot/run.sh

check-wheel:
	sh pilot/check_wheel.sh

.PHONY: test-sandbox typecheck test
test-sandbox:
	uv run --locked python -m tests.sandbox

typecheck:
	uv run --locked --group typing mypy erply_client tests/sandbox.py pilot/select_product.py pilot/update_specs.py pilot/test_contract.py

test:
	uv run --locked python -m unittest discover
