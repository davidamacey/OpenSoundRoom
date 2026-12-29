"""Runs in the model's own Python (not ours): loads MOSS-SoundEffect v2.0's official pipeline and
makes one sound for each JSON line on stdin. Answers are JSON lines on stdout; anything the
libraries print goes to stderr. No message holds a prompt.

    python -P moss_runner.py --model DIR
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from collections.abc import Iterator, Sequence
from typing import Any, TextIO

import soundfile
import torch
from moss_soundeffect_v2 import MossSoundEffectPipeline

# The publisher's own values (their README and demo).
STEPS = 100
CFG_SCALE = 4.0
# The pipeline compiles itself on its first call; this short one does it before a job waits.
WARM_UP = {"prompt": "quiet room tone", "seconds": 1, "num_inference_steps": 4, "seed": 0}


def _protocol() -> TextIO:
    """The real stdout for our answers; what the libraries print goes to stderr."""
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    return answers


class Answers:
    def __init__(self, out: TextIO) -> None:
        self.out = out

    def say(self, **event: Any) -> None:
        self.out.write(json.dumps(event) + "\n")
        self.out.flush()


# What a failed sound raises (torch's out-of-memory error is a RuntimeError). Anything else ends
# this process, and the worker sees it.
SOUND_FAILURES = (ArithmeticError, LookupError, OSError, RuntimeError, TypeError, ValueError)


def _report_failure(error: Exception) -> None:
    """The type and the place, never the message: it may quote the prompt."""
    place = traceback.extract_tb(error.__traceback__)[-1]
    print(f"{type(error).__name__} at {place.filename}:{place.lineno}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    answers = Answers(_protocol())
    # A start that fails ends this process; its traceback holds no prompt.
    pipe = MossSoundEffectPipeline.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, device="cuda"
    )
    pipe(progress_bar_cmd=lambda steps: steps, **WARM_UP)
    answers.say(event="ready")
    for line in sys.stdin:
        job = json.loads(line)

        def shown(steps: Sequence[Any], number: int = job["id"]) -> Iterator[Any]:
            for done, step in enumerate(steps):
                answers.say(event="progress", id=number, fraction=done / len(steps))
                yield step

        try:
            audio = pipe(
                prompt=job["prompt"],
                seconds=job["seconds"],
                seed=job["seed"],
                num_inference_steps=STEPS,
                cfg_scale=CFG_SCALE,
                progress_bar_cmd=shown,
            )
            # 32 bit float: a loud sound is turned down later, not clipped here.
            samples = audio[0].float().cpu().numpy().T
            soundfile.write(job["path"], samples, pipe.sample_rate, subtype="FLOAT")
            answers.say(event="done", id=job["id"])
        except SOUND_FAILURES as error:
            _report_failure(error)
            answers.say(event="failed", id=job["id"], error=type(error).__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
