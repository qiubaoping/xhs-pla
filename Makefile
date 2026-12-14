PY := python3

.PHONY: install dev backend test web seed build clean

install:
	$(PY) -m pip install -r backend/requirements.txt
	cd web && npm install

backend:
	cd backend && $(PY) -m uvicorn app.main:app --reload --port 8000

web:
	cd web && npm run dev

dev:
	@echo 'start backend: make backend ; start web: make web'

test:
	cd backend && $(PY) -m pytest tests -q

seed:
	cd backend && $(PY) scripts/seed_demo.py

build:
	cd web && npm run build

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -f backend/data/xhs_pla.db
