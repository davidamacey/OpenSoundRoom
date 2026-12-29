---
sidebar_position: 1
---

# Jobs

Everything slow is a job, in the suite's common shape. A job is stored in the database and waits for the
[worker of its model](../operations/models.md#the-model-workers). Without a running worker the job stays
`queued` with the summary "Waiting: its worker is not running"; while no card is free the summary says
so, and the job runs when one is. A job for a model that is not downloaded is refused with 503
`not_ready`. A cancel ends a running job within seconds.

```bash
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "Idempotency-Key: my-first-sound" \
  -d '{"operation": "sound_effect", "params": {"prompt": "rain on a tin roof", "seconds": 8}, "wait_s": 60}' \
  http://127.0.0.1:5774/v1/jobs
```

1. `GET /v1/operations` says what can be made now, with which models and inside which limits.
2. `POST /v1/jobs` answers 202 with the job's id and the path to poll, or 200 with the finished job when
   it ends within `wait_s` (120 seconds at most).
3. `GET /v1/jobs/{job_id}` has the state: `queued`, `running`, `cancelling`, `succeeded`, `failed` or
   `cancelled`. `POST /v1/jobs/{job_id}/cancel` ends it.
4. `GET /v1/outputs/{output_id}` is the file, whole or by `Range`.

## Libraries

`GET /v1/library/search?q=rain&kind=sound_effect&source=openverse` searches one library. The words are
sent to that service, and only then. Each item has its licence, its credit line and a preview address.
`next_cursor` gets the next page. On Openverse, a sound effect search looks through its Freesound
collection, and a music search through what it marks as music.

A `library_import` job (`params`: `source`, `item_id` and `kind` as searched) reads the item again,
checks its licence against today's settings, downloads it and stores it with its credit. The file keeps
its own loudness. From Freesound it is the high-quality MP3 preview, since the original needs a personal
sign-in; `origin.preview` says so.

- **Licences:** CC0, public domain and CC BY. NC and SA are listed only when switched on in Settings.
  ND is never offered, and neither is a CC BY item without a credit.
- **Keys:** Openverse works without one (10 searches a day); with a registered client, set its id and
  secret in Settings. Freesound needs your own key. A library that is switched off or lacks its key
  answers 409 `source_not_set_up` and is sent nothing.
- **Downloads:** https only, from the library's own file servers, never from a private address, at most
  200 MB. A library that asks to wait is given up to a minute; a longer wait ends the job.

The same `Idempotency-Key` with the same request gives the same job, so a repeated call after a lost
answer makes nothing twice.

## Drafts: prepare now, approve on the page

A program that must not spend your graphics card on its own, such as a chat tool, prepares a draft
instead of a job.

1. `POST /v1/drafts` with `operation` and `params` as for a job, checked the same way, and optionally
   `source: {"app": "hearth", "chat_id": "..."}`. Nothing is queued. The answer has `draft_id`,
   `version` and `links.ui` (`/drafts/<draft_id>`), the page to hand to the person.
2. On that page they see the options, change them and press **Generate**, or discard the draft. The
   same address then shows the job and, later, the player.
3. `GET /v1/drafts/{draft_id}` says what became of it: `state` is `draft`, `approved` or `discarded`,
   and `job` is filled once approved.

`PATCH /v1/drafts/{draft_id}` replaces the options. It names the `version` it is based on and is
refused with 409 `draft_changed` when the draft was changed meanwhile, so nobody overwrites an edit
they did not see. `DELETE` discards. A draft that is not approved is removed after 30 days, and at
most 200 wait at once.

**The token alone cannot approve.** `POST /v1/drafts/{draft_id}/approve` also needs the page key,
which only the app's own web page holds; without it the answer is 403 `page_only`. Approving twice
makes one job.

With `OPENSOUNDROOM_CHAT_URL` set, a draft that carries a `chat_id` links back to its chat.

## What an output says

- `origin`: the model, its revision, its licence as it was that day, the prompt and the seed; or for a
  library item the source, creator, licence and the credit line.
- `origin.asked`: the length and tempo that were asked for.
- `measured`: the length, loudness and peak read from the file. Trust these.
- `schema`, `kind` and `links`: the suite's description of a generated file
  (`opensuite.media-output/1`). `kind` is `music` or `sound_effect`; `links.ui` is the page that shows
  the job (`/history?job=<job id>`) and `links.content` the file, both below the app's own address.
  `origin.licence.home_use_only` travels with the file.

## Loudness

Every generated file is brought to the server's loudness (`OPENSOUNDROOM_LOUDNESS_LUFS`, -14 by
default). A job may ask for another with `params.loudness_lufs`, from -30 to -9 LUFS.

## Refusals

A refusal has a `code`, a `message` for a person and, for a bad value, the `field`. A value the chosen
model does not take is refused, never dropped: a tempo sent to an effects model is 422 with
`params.bpm`. A full queue is 429 with `Retry-After`.
