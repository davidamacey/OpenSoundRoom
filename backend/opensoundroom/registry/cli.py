"""`scripts/download-models.sh`: the Models page's steps in a terminal, through the same API.

download-models.sh                 the models and their state
download-models.sh --accept ID     show the licence, accept it and download
download-models.sh ID              download a model whose licence was accepted before
"""

from __future__ import annotations

import argparse
import sys
from typing import Any, Protocol

import httpx

from ..settings import Settings

API = "http://127.0.0.1:8000"
TIMEOUT_S = 30.0


class Refused(Exception):
    """The API said no, with its sentence."""


class Answer(Protocol):
    @property
    def is_error(self) -> bool: ...
    @property
    def status_code(self) -> int: ...
    def json(self) -> Any: ...


class Client(Protocol):
    """The two calls made here: httpx's client has them, and so has the tests' client."""

    def get(self, url: str, /) -> Answer: ...
    def post(self, url: str, /, *, json: Any = None) -> Answer: ...


def _body(answer: Answer) -> Any:
    if answer.is_error:
        try:
            message = answer.json()["message"]
        except (ValueError, KeyError, TypeError):
            message = f"HTTP {answer.status_code}"
        raise Refused(message)
    return answer.json()


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")


def run(client: Client, argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="download-models.sh", description="Get the models.")
    parser.add_argument("model", nargs="?", help="a model's id")
    parser.add_argument("--accept", metavar="ID", help="accept its licence, then download")
    args = parser.parse_args(argv)
    try:
        if args.accept:
            path = f"/api/models/{args.accept}/licence"
            licence = _body(client.get(path))
            _say(licence["text"])
            _body(client.post(path, json={"text_sha256": licence["text_sha256"]}))
            _say(f"Accepted the licence of {args.accept}: {licence['licence']['id']}")
        if wanted := args.accept or args.model:
            _body(client.post(f"/api/models/{wanted}/download"))
            _say(f"Download of {wanted} queued. Run this again without a name to see it.")
            return 0
        listed = _body(client.get("/api/models"))
        for model in listed["models"]:
            download = model["download"]
            state = "installed" if model["installed"] else "not downloaded"
            if not model["installed"] and download:
                state = f"{download['state']} {download['bytes_done'] / model['bytes']:.0%}"
            _say(f"{model['id']}  {model['licence']['id']}  {model['bytes'] / 1e9:.1f} GB  {state}")
    except (Refused, httpx.HTTPError) as error:
        sys.stderr.write(f"download-models: {str(error) or type(error).__name__}\n")
        return 1
    return 0


def main() -> int:
    token = Settings().api_token
    if token is None:
        sys.stderr.write("download-models: no access token: run setup-opensoundroom.sh\n")
        return 1
    headers = {"Authorization": f"Bearer {token.get_secret_value()}"}
    with httpx.Client(base_url=API, headers=headers, timeout=TIMEOUT_S) as client:
        return run(client, sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
