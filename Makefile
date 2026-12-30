.PHONY: update-specs generate check-generated check-wheel

update-specs:
	uv run --locked --no-sync python pilot/update_specs.py

generate check-generated:
	MODE=$@ sh pilot/run.sh

check-wheel:
	sh pilot/check_wheel.sh
