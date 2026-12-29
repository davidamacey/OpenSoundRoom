"""Print the argon2 hash of the passphrase on standard input: python -m opensoundroom.passphrase.

scripts/set_passphrase.sh runs this in the API image and keeps the hash.

Provenance: OpenUpscale's backend/app/passphrase.py.
"""

from __future__ import annotations

import sys

from argon2 import PasswordHasher

from .schemas.session import MAX_PASSPHRASE_CHARS

MIN_CHARS = 10


def main() -> int:
    passphrase = sys.stdin.readline().rstrip("\n")
    if not MIN_CHARS <= len(passphrase) <= MAX_PASSPHRASE_CHARS:
        sys.stderr.write(f"use {MIN_CHARS} to {MAX_PASSPHRASE_CHARS} characters\n")
        return 1
    sys.stdout.write(PasswordHasher().hash(passphrase) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
