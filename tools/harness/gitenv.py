"""The environment a harness test hands to git, or to a hook that runs git (#94).

Under `git commit`, .githooks/pre-commit inherits GIT_DIR and GIT_INDEX_FILE (a
linked worktree exports both). A test that passes them on to its throwaway repo
points that repo's `git init`, `commit` and `worktree add` at the real one.
"""
import os


def git_free_env(**extra):
    """os.environ without any GIT_* variable, plus the given overrides."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(extra)
    return env
