---
sidebar_position: 1
---

# Contributing

You need Python 3.12, Node 24 or newer, and on your `PATH`
[hadolint](https://github.com/hadolint/hadolint/releases/tag/v2.17.0) 2.17.0.

```bash
python3.12 -m venv .venv
.venv/bin/pip install --require-hashes -r backend/requirements/dev.lock
(cd frontend && npm ci)
(cd docs-site && npm ci)
.venv/bin/pre-commit install
```

- Commits follow [Conventional Commits](https://www.conventionalcommits.org/); hooks are never skipped.
- No LAN addresses, host names, e-mail addresses, personal names or credentials in anything you commit.
- To change a Python package, edit `backend/requirements/*.in` and run `scripts/lock-requirements.sh`.
- SQL lives in `repositories/`, every query has an index and a plan test, and lists are paged by cursor.
- A change to a route, a setting or a command updates its page here in the same commit.
