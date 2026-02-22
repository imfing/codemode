.DEFAULT_GOAL := help

UV_CACHE_DIR ?= .uv-cache
PY_SOURCES := src tests

.PHONY: .uv
.uv: ## Check that uv is installed
	@uv --version || echo 'Please install uv: https://docs.astral.sh/uv/getting-started/installation/'

.PHONY: install
install: .uv ## Install project and dev dependencies
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv sync

.PHONY: format
format: .uv ## Format Python code with ruff
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run ruff format $(PY_SOURCES)

.PHONY: format-check
format-check: .uv ## Check Python formatting with ruff
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run ruff format --check $(PY_SOURCES)

.PHONY: lint
lint: .uv ## Lint Python code with ruff
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run ruff check $(PY_SOURCES)

.PHONY: test
test: .uv ## Run tests
	UV_CACHE_DIR=$(UV_CACHE_DIR) uv run pytest -q

.PHONY: check
check: format-check lint test ## Run formatting check, lint, and tests

.PHONY: help
help: ## Show this help (usage: make help)
	@echo "Usage: make [recipe]"
	@echo "Recipes:"
	@awk '/^[a-zA-Z0-9_.-]+:.*?##/ { \
	    helpMessage = match($$0, /## (.*)/); \
	    if (helpMessage) { \
	        recipe = $$1; \
	        sub(/:/, "", recipe); \
	        printf "  \033[36mmake %-15s\033[0m %s\n", recipe, substr($$0, RSTART + 3, RLENGTH); \
	    } \
	}' $(MAKEFILE_LIST)
