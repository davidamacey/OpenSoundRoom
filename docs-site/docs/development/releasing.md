---
sidebar_position: 4
---

# Releasing

1. Set the version in `VERSION`, `backend/opensoundroom/__init__.py`, `pyproject.toml`,
   `compose/published.yaml` and both `package.json` files with their locks, make the
   [contract file](contract.md) again and write the changelog.
2. Run `scripts/wave.sh all` on that commit, then build and scan the images:

   ```bash
   scripts/release/build_push.sh --no-push
   ```

3. Install from those images beside nothing else and run `scripts/wave.sh gpu` on a card: one piece of
   music, one effect, one cancel, one idle unload, one refused card.
4. Push the images, then the annotated tag (`git tag -a`), then publish the GitHub release:

   ```bash
   scripts/release/build_push.sh --push-only
   ```

Six images are built, for amd64: `postgres`, `api`, `io`, `web`, `worker-music` and `worker-effects`. Each
names its commit, and `--push-only` refuses one that was built from another. None holds model weights.

The scan fails on HIGH and CRITICAL findings that have a published fix, and then nothing is pushed. An
accepted finding goes in `scripts/release/trivy-allowlist.txt` as `CVE-ID exp:YYYY-MM-DD # reason`, 90 days
at most; an expired line fails the scan until it is reviewed.
