# =============================================================================
# Telemetrix — Makefile
# Requires: Docker Desktop (with Compose v2), pytest, ruff, mypy
# On Windows: run targets via `make` (Git Bash / WSL) or pwsh equivalents.
# =============================================================================

COMPOSE        := docker compose
COMPOSE_FILE   := docker-compose.yml
PROJECT        := telemetrix

# Default shell for this Makefile
SHELL          := /bin/sh

.DEFAULT_GOAL  := help

# ---------------------------------------------------------------------------
# help — Print available targets
# ---------------------------------------------------------------------------
.PHONY: help
help:
	@echo ""
	@echo "  Telemetrix — Available Make Targets"
	@echo "  ====================================="
	@echo "  up                  Start all services in detached mode"
	@echo "  down                Stop and remove containers (keep volumes)"
	@echo "  clean               Stop containers AND remove all volumes"
	@echo "  ps                  Show running container status"
	@echo "  logs                Stream logs for all services"
	@echo ""
	@echo "  redpanda-topics     List Redpanda topics via rpk"
	@echo "  clickhouse-shell    Open an interactive ClickHouse client"
	@echo ""
	@echo "  producer-logs       Tail producer service logs"
	@echo "  processor-logs      Tail processor service logs"
	@echo "  gateway-logs        Tail gateway service logs"
	@echo ""
	@echo "  test                Run processor unit tests with pytest"
	@echo "  lint                Run ruff + mypy across processor & gateway"
	@echo ""

# ---------------------------------------------------------------------------
# Core lifecycle targets
# ---------------------------------------------------------------------------

## Start all services (detached)
.PHONY: up
up:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) up -d --build
	@echo ""
	@echo "  Services starting. Run 'make ps' to check health status."
	@echo "  Dashboard:          http://localhost:80"
	@echo "  API:                http://localhost:8000"
	@echo "  Redpanda Console:   http://localhost:8080"
	@echo "  ClickHouse HTTP:    http://localhost:8123"
	@echo ""

## Stop all containers (preserve volumes)
.PHONY: down
down:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) down

## Stop all containers AND remove named volumes (destructive!)
.PHONY: clean
clean:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) down -v --remove-orphans
	@echo "All containers and volumes removed."

## Show container status
.PHONY: ps
ps:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) ps

## Stream aggregated logs (Ctrl-C to stop)
.PHONY: logs
logs:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) logs -f --tail=100

# ---------------------------------------------------------------------------
# Infrastructure inspection
# ---------------------------------------------------------------------------

## List all Redpanda topics with partition info
.PHONY: redpanda-topics
redpanda-topics:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) exec redpanda \
		rpk topic list --brokers=localhost:9092

## Open an interactive ClickHouse SQL shell
.PHONY: clickhouse-shell
clickhouse-shell:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) exec clickhouse \
		clickhouse-client \
			--host=localhost \
			--port=9000 \
			--user=telemetrix_user \
			--password=telemetrix_pass \
			--database=telemetrix \
			--multiline

# ---------------------------------------------------------------------------
# Service-specific log tailing
# ---------------------------------------------------------------------------

## Tail producer logs
.PHONY: producer-logs
producer-logs:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) logs -f --tail=200 producer

## Tail processor logs
.PHONY: processor-logs
processor-logs:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) logs -f --tail=200 processor

## Tail gateway logs
.PHONY: gateway-logs
gateway-logs:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) logs -f --tail=200 gateway

# ---------------------------------------------------------------------------
# Development quality targets
# ---------------------------------------------------------------------------

## Run processor unit + integration tests with pytest
.PHONY: test
test:
	@echo "Running processor tests..."
	cd processor && python -m pytest tests/ -v --tb=short --color=yes

## Lint processor and gateway with ruff + mypy
.PHONY: lint
lint:
	@echo "Running ruff linter..."
	ruff check processor/ gateway/
	@echo "Running mypy type checker..."
	mypy processor/ gateway/ --ignore-missing-imports --strict
	@echo "Lint complete."

# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

## Restart a specific service: make restart SVC=processor
.PHONY: restart
restart:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) restart $(SVC)

## Pull latest images without rebuilding local services
.PHONY: pull
pull:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) pull redpanda redpanda-console clickhouse

## Follow all anomaly events from the Redpanda topic
.PHONY: watch-anomalies
watch-anomalies:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) exec redpanda \
		rpk topic consume telemetry.anomalies \
			--brokers=localhost:9092 \
			--format=json \
			--print-offset

## Show ClickHouse table sizes and row counts
.PHONY: clickhouse-stats
clickhouse-stats:
	$(COMPOSE) -f $(COMPOSE_FILE) -p $(PROJECT) exec clickhouse \
		clickhouse-client \
			--host=localhost \
			--port=9000 \
			--user=telemetrix_user \
			--password=telemetrix_pass \
			--database=telemetrix \
			--query="SELECT \
				table, \
				formatReadableSize(sum(bytes_on_disk)) AS size_on_disk, \
				formatReadableQuantity(sum(rows)) AS total_rows \
			FROM system.parts \
			WHERE active AND database = 'telemetrix' \
			GROUP BY table \
			ORDER BY sum(bytes_on_disk) DESC"
