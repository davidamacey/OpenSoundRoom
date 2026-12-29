---
sidebar_position: 3
---

# The contract

The Pydantic models in `backend/opensoundroom/schemas/` and the routes make `contracts/openapi.json`; the
page's types and the [API reference](../reference/api.md) are made from that file. Hooks fail when one of
them is behind.

```bash
PYTHONPATH=backend .venv/bin/python -m opensoundroom.export_openapi
(cd frontend && npm run types)
.venv/bin/python scripts/docs_reference.py
```

Other programs build on this contract, so it changes only on purpose: the models, the file, the types,
the fake API and these pages in one commit.
