---
sidebar_position: 2
---

# Security

OpenSoundRoom has no accounts, only one optional household passphrase for the page. It is meant for a home network; do not expose it to the internet.

## The access token

Every API route but `/health` and `/ready` needs `Authorization: Bearer <token>`. The token is the file
`secrets/api_token`, made by the setup, and the API does not start without it. Give it only to programs
that should make sounds. To replace it, delete the file, run `./setup-opensoundroom.sh` and restart.

## Approving a draft

A [draft](../using/jobs.md#drafts-prepare-now-approve-on-the-page) is made into a job only by a person
on the page. The access token is not enough: the API also asks for the page key, the file
`secrets/page_token`, which only the API and the page's server are given. The page's server adds it to
an approval that the page itself sends (the request's `Origin` is the page) and to nothing else. A
program that has only the token can prepare, change, read and discard drafts, but not approve them. It
can still queue a job directly with `POST /v1/jobs`, so give a chat tool only drafts if a person
should decide.

This holds against a program that has the token, not against one that can reach the page: without a
passphrase, anything that can open the page can do what a person there can, approving included, by
sending what a browser would send. Where programs you do not trust share the network with the page, keep
it on `127.0.0.1` or set a passphrase.

## The page

- It listens on `127.0.0.1` unless `OPENSOUNDROOM_BIND` says otherwise
  (`./setup-opensoundroom.sh --bind ADDRESS`).
- It has **no sign-in** until a passphrase is set: whoever can open it can make and delete sounds, accept
  licences, start downloads and change settings.
- `scripts/set_passphrase.sh` turns sign-in on. Only the argon2 hash is kept, in
  `secrets/page_passphrase_argon2`. A session is a random token in a cookie that scripts cannot read;
  it lasts 30 days, and a new passphrase ends every session. One address has five tries a minute and ten
  failures an hour, everybody together thirty. Behind a proxy everybody has the proxy's address, so they
  share one count, unless the web service's `ADDRESS_HEADER` names the header with the client's. While the check cannot be made, nobody is let in.
- Sign-in is for the page. A program with the access token needs no passphrase.
- Over plain HTTP the passphrase and the cookie can be read on the network: on a network you do not
  trust, use the [sign-in gate](../operations/suite.md#the-sign-in-gate) with TLS.
- The browser never gets the token: the page's server adds it, and passes on only the routes the page
  needs.
- A request is refused when its `Host` is not the one in `ORIGIN`, and a change is refused when it comes
  from another site. So another website open in your browser cannot use the page.

## The containers

They run as your user, never root (PostgreSQL starts as root to own its folder, then drops to its own
user), with a read-only file system, no capabilities (PostgreSQL keeps the five that this start needs) and
limits on memory, CPU and processes. Secrets are files, never variables in a compose
file. Only the page's port can be opened beyond the server; the API is on loopback.

## What is logged

Never a prompt, lyrics, search words or the token. A refusal names the field, not its value.
