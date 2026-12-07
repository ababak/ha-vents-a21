# Development tasks. Needs uv (https://docs.astral.sh/uv/); it fetches
# Python 3.14 itself if the system has none.

UV      ?= uv
RUN     := $(UV) run
UNIT    ?= 1
PORT    ?= 502
FIXTURE ?= tests/probe_$(shell date +%Y_%m_%d).json

.DEFAULT_GOAL := help
.PHONY: help install lock test lint format check brand card probe fixture command-check clean require-host

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'
	@echo "  Unit access: make probe HOST=192.0.2.10 [PORT=502] [UNIT=1]"

install: ## Create .venv with all dev dependencies (uv sync)
	$(UV) sync

lock: ## Update uv.lock to the newest allowed versions
	$(UV) lock --upgrade

test: ## Run the tests: Python, then the dashboard card (needs Node)
	$(RUN) pytest
	node --test tests/card.test.mjs

lint: ## Check style and formatting with ruff
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## Fix what ruff can fix and reformat
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

check: lint test ## lint + test

brand: ## Render brand/*.png from assets/brand/mark.svg
	$(RUN) python scripts/build_brand.py

card: ## Build the README's assets/card*.svg from the dashboard card (needs Node)
	node scripts/build_card.mjs

probe: require-host ## Print what the unit reports (read-only)
	$(RUN) python scripts/vents_probe.py $(HOST) --port $(PORT) --unit $(UNIT)

fixture: require-host ## Save a register dump for the tests (FIXTURE=path)
	$(RUN) python scripts/vents_probe.py $(HOST) --port $(PORT) --unit $(UNIT) --json $(FIXTURE)

command-check: require-host ## Show what a command check would change; WRITE=1 carries it out, STEPS=a,b picks
	$(RUN) python scripts/vents_command_check.py $(HOST) --port $(PORT) --unit $(UNIT) $(if $(WRITE),--write) $(if $(STEPS),--steps $(STEPS))

clean: ## Remove caches (keeps .venv)
	find . -path ./.venv -prune -o -name __pycache__ -type d -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache

require-host:
	@test -n "$(HOST)" || { echo "Set HOST, e.g. make $(MAKECMDGOALS) HOST=192.0.2.10"; exit 1; }
