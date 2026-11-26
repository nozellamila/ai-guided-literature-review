.PHONY: test lint fmt check skill

test:
	python -m pytest -q

lint:
	ruff check .
	ruff format --check .

fmt:
	ruff format .

check: lint test

skill:
	python tools/build_skill.py
