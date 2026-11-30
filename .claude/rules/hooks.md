---
paths:
  - ".claude/hooks/**"
  - ".claude/settings.json"
---

# Hooks: what guards a session, and what does not

**Why it exists:** a hook that reads as broader than it is gets trusted past its reach; these guard tool calls, not every way a file can change.
**Retire when:** the guard moves into a permission rule that parses shell commands too, so no write path is outside it.

- `.claude/hooks/` guards **tool-level edits** only: Edit, Write, MultiEdit, NotebookEdit. PreToolUse blocks private-data writes and destructive git in Bash; PostToolUse checks the touched file.
- Stop runs the suites that cover the diff (`stop.py`) and keeps the turn open on a red one. It fails open when the harness itself cannot run, and lets go on the second pass (`stop_hook_active`).
- A write made through a shell command (`cat > file`, `echo >>`, `sed -i`, `rm`) is not parsed. `.githooks/pre-commit` and the CI privacy test (`tools/career-cli/test_privacy.py`) cover those.
- Each hook is proven in both directions, blocked and allowed, in `tools/harness/test_hooks.py` and `tools/harness/test_stop_hook.py`.
