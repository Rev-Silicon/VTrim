.PHONY: sync doctor lint type test smoke figures check clean agents agents-check

agents:  ## sync Claude role adapters; Codex adapters load agents/*.md directly
	mkdir -p .claude/agents
	for f in agents/*.md; do [ "$$(basename $$f)" = README.md ] || cp "$$f" .claude/agents/; done
	uv run python scripts/check_agents.py

agents-check:  ## verify shared, Claude and Codex role definitions stay aligned
	uv run python scripts/check_agents.py

sync:
	uv sync --locked --all-extras

doctor:
	uv run vtrim doctor

lint:
	uv run ruff check .
	uv run ruff format --check .

type:
	uv run mypy

test:
	uv run pytest -q -m "not slow"

check: lint type test agents-check

smoke:
	uv run pytest -q -m "physics or integration" --maxfail=1

figures:
	@echo "figures: not implemented yet (will render from results/*/manifest.json)"

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist
