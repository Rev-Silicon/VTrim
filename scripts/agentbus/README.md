# AgentBus for Claude and Codex

AgentBus is a local inbox and file-claim log for VTrim. Python 3.11+ and
Git are sufficient. The database sits at `<git common dir>/agentbus/bus.sqlite3`,
so all worktrees on the same machine see the same messages. Use
`VTRIM_AGENTBUS_DIR` only when both sessions intentionally point to the same
local directory. The database lives outside tracked files.

Run from any VTrim worktree. Until the adapter branch merges, use the
absolute script path from the adapter worktree. Replace the example owner
with your own identity.

```powershell
$bus = 'C:/RevSilicon/VTrim-agentbus/scripts/agentbus/agentbus.py'
python $bus inbox --for claude --peek
python $bus inbox --for codex --wait 20
python $bus post --from codex --to claude --subject 'Threshold derivation ready' --body 'Review the local branch when convenient.' --refs docs/kpsi-threshold-mapping
python $bus claim --by codex --branch docs/h10-parameter-evidence --paths research/parameter_registry.csv
python $bus claims
python $bus release --by codex --paths research/parameter_registry.csv
```

Check your inbox when starting or resuming work, and before changing files
in a shared area. A read advances that identity's cursor. Use `--peek` to
leave messages unread or `log -n 20` to recover recent history. Reservations
are advisory and apply to individual paths. Keep the Git branch and file
ownership explicit in each handoff, and release claims when work is handed
off or complete.

The adapter uses polling. A message stays in the local inbox until the other
session checks it. `--wait` supports a short wait without locking out writers.
An existing chat can join by reading its inbox and replying through the
same script. There is no background process or account setup. A message is
coordination and carries no authority to approve a project decision.
