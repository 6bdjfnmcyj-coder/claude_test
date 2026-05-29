# Makefile
# ========
# Short, memorable commands so you don't have to remember long ones.
# Run `make help` to see them. (Make is preinstalled on Mac/Linux; on Windows
# use Git Bash/WSL, or just copy the commands shown under each target.)

.PHONY: help install up down logs ps bucket ingest test trino-cli clean

help:               ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install:            ## Create the venv and install deps with uv
	uv sync

up:                 ## Start the local lake (MinIO + catalog + Trino)
	docker compose up -d
	@echo "MinIO console: http://localhost:9001  (admin/password)"
	@echo "Trino UI:      http://localhost:8080"

down:               ## Stop the stack (keeps data)
	docker compose down

logs:               ## Tail logs from all services
	docker compose logs -f

ps:                 ## Show running services
	docker compose ps

ingest:             ## Run one ingestion pass (fetch + load into Iceberg)
	uv run python -m ingest.main

test:               ## Run the offline unit tests
	uv run pytest tests/ -q

trino-cli:          ## Open an interactive Trino SQL shell
	docker exec -it weather-trino trino

clean:              ## Stop the stack AND delete all stored data (destructive!)
	docker compose down -v
