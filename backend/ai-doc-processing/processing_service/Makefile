.PHONY: run down status install sync

PORT := 8004

run:
	@echo "Starting Document Processing Service on port $(PORT)..."
	@../.venv/bin/uvicorn web_server:app --port $(PORT) --reload

down:
	@echo "Stopping Document Processing Service..."
	@lsof -ti:$(PORT) | xargs kill -9 2>/dev/null || echo "Port $(PORT) is already free"

status:
	@echo "Checking port $(PORT)..."
	@lsof -i:$(PORT) || echo "Port $(PORT) is free"

install:
	@echo "Installing dependencies with uv..."
	@cd .. && uv sync

sync:
	@cd .. && uv sync
