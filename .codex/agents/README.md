# Codex custom agents

These project-scoped TOML files are native Codex custom-agent definitions. They select a
model/reasoning profile and load the matching canonical role from
[`agents/`](../../agents/README.md).

Do not duplicate role procedures here. Edit `agents/<role>.md`, run `make agents`, and commit
the shared role plus any regenerated Claude adapter. `make agents-check` validates both tool
adapters.
