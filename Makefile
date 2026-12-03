.PHONY: sync doctor lint type test smoke figures check clean agents agents-check

agents:  ## sync Claude role adapters; Codex adapters load agents/*.md directly
	mkdir -p .claude/agents
	for f in agents/*.md; do [ "$$(basename $$f)" = README.md ] || cp "$$f" .claude/agents/; done
	uv run python scripts/check_agents.py

agents-check:  ## verify shared, Claude and Codex role definitions stay aligned
	uv run python scripts/check_agents.py

sync:
	uv sync --locked

doctor:
	uv run vtrim doctor

lint:
	uv run --locked ruff check src tests apps scripts
	uv run --locked ruff format --check src tests apps scripts

type:
	uv run mypy

test:
	uv run pytest -q -m "not slow"

check:
	uv run --locked python scripts/check.py

smoke:
	uv run pytest -q -m "physics or integration" --maxfail=1

figures:
	@echo "figures: not implemented yet (will render from results/*/manifest.json)"

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist
