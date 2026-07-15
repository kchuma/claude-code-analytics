# Claude Code Usage Analytics — common commands.
.PHONY: help generate-data up up-live down logs test

help:
	@echo "make generate-data   # write the full reference dataset to data/output/"
	@echo "make up              # build + run backend + frontend (batch mode)"
	@echo "make up-live         # + Redpanda + replayer (live streaming demo)"
	@echo "make down            # stop everything and remove volumes"
	@echo "make test            # backend (pytest) + frontend (vitest)"

# Full 100-engineer / 60-day dataset. Without this, the stack uses a bundled sample.
generate-data:
	python3 data/generate_fake_data.py --num-users 100 --num-sessions 5000 --days 60 --output-dir data/output

# Batch mode: dashboards on http://localhost:5173 , API on http://localhost:8000/docs
up:
	docker compose up --build

# Live mode: adds Redpanda + the replayer; the API consumes the stream in-process.
up-live:
	STREAM_ENABLED=1 docker compose --profile live up --build

down:
	docker compose --profile live down -v

logs:
	docker compose logs -f backend

test:
	cd backend && uv run pytest -q
	cd frontend && npm run test
