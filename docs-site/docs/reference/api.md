---
sidebar_position: 2
---

# API reference

This page is generated from `contracts/openapi.json` by `scripts/docs_reference.py`. Do not edit it.

Every route of the API, version 0.1.0. The wire format is in
`contracts/openapi.json`. The browser only talks to the web server, which passes calls
on. Every route but `/health` and `/ready` needs the access token: see the
[security page](../architecture/security.md).

| Method | Path | What it does | Query parameters |
| --- | --- | --- | --- |
| GET | `/api/drafts` | The drafts that wait for a yes, newest first. | `cursor` (optional), `limit` (optional) |
| GET | `/api/jobs` | The history, newest first, with what was asked. | `cursor` (optional), `limit` (optional), `operation` (optional), `status` (optional) |
| GET | `/api/jobs/{job_id}` | One job of the history, for a link to it. | none |
| DELETE | `/api/jobs/{job_id}` | Remove an ended job, its prompt and its files. | none |
| GET | `/api/models` | Every model with its licence, limits and download. | none |
| POST | `/api/models/{model_id}/download` | Download a model; 409 `licence_not_accepted` until its licence is accepted. | none |
| POST | `/api/models/{model_id}/download/cancel` | Stop a download. The next one goes on from there. | none |
| GET | `/api/models/{model_id}/licence` | The licence text to read before accepting it. | none |
| POST | `/api/models/{model_id}/licence` | Accept the text with this hash; 409 `licence_changed` when it is no longer the text. | none |
| GET | `/api/session` | Whether a passphrase is set, and whether this session is one of it. | none |
| POST | `/api/session` | A session for the right passphrase. `client` is the visitor's address, for the limits. | none |
| DELETE | `/api/session` | Sign out. | none |
| GET | `/api/settings` | The settings. A library key is only ever said to be set or not. | none |
| PATCH | `/api/settings` | Change the fields that are sent. | none |
| GET | `/api/storage` | The space the files use. | none |
| GET | `/health` | The process is up. | none |
| GET | `/ready` | 503 until the database, Redis and the folder of the outputs answer. | none |
| POST | `/v1/drafts` | Prepare a job for a person to approve. Nothing is queued. | none |
| GET | `/v1/drafts/{draft_id}` | A draft as it is now, with its job once it is approved. | none |
| PATCH | `/v1/drafts/{draft_id}` | Replace the options; 409 `draft_changed` when `version` is no longer the draft's. | none |
| DELETE | `/v1/drafts/{draft_id}` | Discard an unapproved draft. | none |
| POST | `/v1/drafts/{draft_id}/approve` | Queue the job, once. Only the app's own page can: the access token alone is 403 `page_only`. | none |
| POST | `/v1/jobs` | Queue a job. The same `Idempotency-Key` with the same body answers the same job, with another body 409. A full queue is 429 with `Retry-After`. | none |
| GET | `/v1/jobs/{job_id}` | A job as it is now. | none |
| POST | `/v1/jobs/{job_id}/cancel` | End a job. A queued one ends at once, a running one is `cancelling` until its process has ended; an ended job stays as it is. | none |
| GET | `/v1/library/search` | Search one library. The words are sent to that service. | `q`, `kind` (optional), `source` (optional), `cursor` (optional), `limit` (optional) |
| GET | `/v1/operations` | What a job can do: the parameters, the models with their limits, and why one is off. | none |
| GET | `/v1/outputs/{output_id}` | A finished file, whole or in part. | none |
| GET | `/v1/status` | The state, licence and limits of every model, for a gateway. | none |
