"""A model server or runner as a child process, in a process group of its own, so that ending it
ends everything it started. Its output is kept in memory: the server logs prompts, so it is only
ever shown for a start that failed, before the first job was sent."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import signal
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO, Any

TAIL_LINES = 40
LINE_CHARS = 500


class ChildProcess:
    """``lines``: stdin and stdout carry one JSON object a line, and stderr is the log. Else stdout
    is part of the log."""

    def __init__(
        self,
        argv: Sequence[str],
        *,
        env: Mapping[str, str],
        cwd: Path | None = None,
        lines: bool = False,
    ) -> None:
        self._process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=dict(env),
            stdin=subprocess.PIPE if lines else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE if lines else subprocess.STDOUT,
            start_new_session=True,
            text=True,
            errors="replace",
        )
        self._tail: deque[str] = deque(maxlen=TAIL_LINES)
        self._answers: queue.Queue[str] = queue.Queue()
        self._ended = False
        self._read(
            self._process.stderr if lines else self._process.stdout, self._tail.append, LINE_CHARS
        )
        if lines:
            self._read(self._process.stdout, self._answers.put, None)

    def _read(self, stream: IO[str] | None, keep: Callable[[str], None], limit: int | None) -> None:
        """Drain a pipe for as long as it is open, so the child never waits for a reader."""

        def drain() -> None:
            with contextlib.suppress(OSError, ValueError):
                for line in stream or ():
                    keep(line.rstrip("\n")[:limit])

        threading.Thread(target=drain, daemon=True, name="child-output").start()

    @property
    def pid(self) -> int:
        return self._process.pid

    @property
    def exit_code(self) -> int | None:
        return self._process.poll()

    def alive(self) -> bool:
        return self._process.poll() is None

    def tail(self) -> str:
        return "\n".join(self._tail)

    def send(self, message: Mapping[str, Any]) -> None:
        """One request. A child that is gone shows in :meth:`alive`."""
        stdin = self._process.stdin
        if stdin is None:
            raise RuntimeError("this child was started without a request channel")
        with contextlib.suppress(OSError, ValueError):
            stdin.write(json.dumps(message) + "\n")
            stdin.flush()

    def read(self, timeout: float) -> dict[str, Any] | None:
        """The next answer, or nothing when none came in time. A line that is no JSON object is
        skipped."""
        try:
            line = self._answers.get(timeout=timeout)
        except queue.Empty:
            return None
        try:
            found = json.loads(line)
        except ValueError:
            return None
        return found if isinstance(found, dict) else None

    def kill(self, grace_s: float) -> None:
        """SIGTERM, a short grace, then SIGKILL to the whole group: the model servers ignore
        SIGTERM in mid-run, and only the end of the process gives the card's memory back."""
        if self._ended:
            return
        self._ended = True
        self._signal(signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            self._process.wait(grace_s)
        self._signal(signal.SIGKILL)
        self._process.wait()
        if self._process.stdin is not None:
            with contextlib.suppress(OSError):
                self._process.stdin.close()

    def _signal(self, number: signal.Signals) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self._process.pid, number)
