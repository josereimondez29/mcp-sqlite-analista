PY := .venv/bin/python
export PYTHONPATH := src

.PHONY: install test demo datos limpio

install:
	python3 -m venv .venv
	.venv/bin/pip install --quiet --upgrade pip
	.venv/bin/pip install --quiet pytest

test:
	$(PY) -m pytest -q

datos:
	$(PY) scripts/generar_demo.py

demo: datos
	$(PY) scripts/demo.py

limpio:
	rm -f datos/demo.db
	rm -rf .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
