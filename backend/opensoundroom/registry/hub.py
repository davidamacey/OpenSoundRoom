"""The child process of a download: `huggingface_hub.snapshot_download` at a pinned commit.

    python -m opensoundroom.registry.hub REPO REVISION DIRECTORY FILE...

The token is read by the library from `HF_TOKEN`. Retries, resuming and timeouts are the
library's (https://huggingface.co/docs/huggingface_hub/v2.8.0/en/guides/download).
"""

from __future__ import annotations

import sys

from huggingface_hub import snapshot_download


def main(argv: list[str]) -> None:
    repo, revision, directory, *files = argv
    snapshot_download(repo_id=repo, revision=revision, local_dir=directory, allow_patterns=files)


if __name__ == "__main__":
    main(sys.argv[1:])
