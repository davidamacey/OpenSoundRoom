"""A stand-in for `engines/moss_runner.py`: the same lines on stdin and stdout, no model.

    python tests/fakes/fake_moss_runner.py --model DIR [--mode MODE]

Modes, for the ways a child process goes wrong:

* ``ok``       every job gives a tone of the asked length
* ``loud``     the tone peaks above full scale
* ``short``    the file is half as long as asked
* ``fail``     every job answers that it failed
* ``hang``     a job never ends
* ``crash``    the process ends in the middle of the first job
* ``unready``  it never says that it is ready

`--request-log FILE` appends each job as one line; `--grandchild FILE` starts a process of its own
and writes its pid there; `--ignore-term` ignores SIGTERM.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Literal, get_args

from tone import write_float_tone, write_tone

Mode = Literal["ok", "loud", "short", "fail", "hang", "crash", "unready"]
CRASH_CODE = 70


def say(**event: Any) -> None:
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--mode", choices=get_args(Mode), default="ok")
    parser.add_argument("--request-log", type=Path)
    parser.add_argument("--grandchild", type=Path)
    parser.add_argument("--ignore-term", action="store_true")
    args = parser.parse_args()
    if args.ignore_term:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if args.grandchild is not None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        args.grandchild.write_text(str(child.pid), encoding="utf-8")
    if args.mode == "unready":
        time.sleep(600)
    say(event="ready")
    for line in sys.stdin:
        job = json.loads(line)
        if args.request_log is not None:
            with args.request_log.open("a", encoding="utf-8") as log:
                log.write(json.dumps({**job, "gpu": os.environ.get("CUDA_VISIBLE_DEVICES")}) + "\n")
        say(event="progress", id=job["id"], fraction=0.5)
        if args.mode == "crash":
            os._exit(CRASH_CODE)
        if args.mode == "hang":
            time.sleep(600)
        if args.mode == "fail":
            say(event="failed", id=job["id"], error="ValueError")
            continue
        path = Path(job["path"])
        seconds = job["seconds"] * (0.5 if args.mode == "short" else 1)
        if args.mode == "loud":
            write_float_tone(path, seconds, 1.6)
        else:
            write_tone(path, seconds)
        say(event="done", id=job["id"])


if __name__ == "__main__":
    main()
