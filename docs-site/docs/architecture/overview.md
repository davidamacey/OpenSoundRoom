---
sidebar_position: 1
---

# Overview

```mermaid
flowchart LR
  browser --> web["web :5773"]
  web --> api["api :5774"]
  programs["Hearth, OpenCutRoom"] --> api
  api --> db[("PostgreSQL 18")]
  api --> redis[("Redis")]
  redis -.-> workers["downloader, worker-io, worker-music, worker-effects"]
```

- **web** draws the page. Its server holds the access token and passes on only the routes the page
  needs.
- **api** checks a request, stores the job and answers. It never runs a model.
- **worker-io** runs the jobs that need no card, the library imports, and, every 30 seconds,
  the sweep: it takes back the jobs of a worker that is gone and wakes the queues where a job waits and a worker runs.
- **worker-music** and **worker-effects**: one image per model family, since their Python pins conflict. A
  worker takes a lease on a card, starts the publisher's own model server or pipeline as a child process,
  keeps it warm, and ends it when it is idle, when the job is cancelled or when another app reserves the
  card. Ending the process is what gives all the memory back. They are on an internal network with the
  database and Redis only.
- **downloader** is the only service that writes the model folder.

The backend has four layers: `api/` (routes), `services/` (rules), `repositories/` (all SQL) and
`schemas/` (the wire).
