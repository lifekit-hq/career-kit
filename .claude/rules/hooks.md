# Hooks

`.claude/hooks/` guards **tool-level edits** only: Edit, Write, MultiEdit, NotebookEdit
(PreToolUse blocks private-data writes; PostToolUse checks the touched file), plus
destructive git in Bash.

Known limitation: a write made through a shell command (`cat > file`, `echo >>`,
`sed -i`, `rm`) is not parsed. Those are covered by the `.githooks` pre-commit and the
CI privacy test (`tools/career-cli/test_privacy.py`).
