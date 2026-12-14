"""Global kill switch: a file flag or SIGUSR1 closes every camera connection within 2 s.

    touch data/raw/edge_telemetry/KILL            # or: python -m corridor_edge fleet-kill
    kill -USR1 <pid of the fleet run>

The switch trips the ServerGate (reason `kill_switch`), which ends every connection task, and
stays tripped: like any other stop, only a person restarts the run. A KILL file that already
exists when a run starts refuses the start, so remove it on purpose (`fleet-kill --clear`).
"""

from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger("corridor_edge.fleet")


class KillSwitch:
    def __init__(self, path: Path, poll_s: float = 0.5) -> None:
        self.path, self.poll_s = path, poll_s
        self.pulled = asyncio.Event()
        self.reason: str | None = None

    def check_clear(self) -> None:
        """Raises RuntimeError when the flag is already set: never start into a kill."""
        if self.path.exists():
            raise RuntimeError(
                f"kill switch is set ({self.path}); remove it on purpose with "
                "`python -m corridor_edge fleet-kill --clear` before a new run"
            )

    def pull(self, reason: str) -> None:
        if not self.pulled.is_set():
            self.reason = reason
            log.error("kill switch: %s, closing every connection", reason)
            self.pulled.set()

    def install_signal(self) -> Callable[[], None]:
        """SIGUSR1 pulls the switch. Returns a function that removes the handler."""
        loop = asyncio.get_running_loop()
        try:
            loop.add_signal_handler(signal.SIGUSR1, self.pull, "SIGUSR1")
        except (NotImplementedError, AttributeError, RuntimeError):  # Windows
            return lambda: None
        return lambda: loop.remove_signal_handler(signal.SIGUSR1)

    async def watch(self) -> None:
        """Poll the flag file until it appears (or the switch is pulled otherwise)."""
        while not self.pulled.is_set():
            if self.path.exists():
                self.pull(f"flag file {self.path.name}")
                return
            try:
                await asyncio.wait_for(self.pulled.wait(), self.poll_s)
            except asyncio.TimeoutError:
                pass


def set_flag(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("kill\n", encoding="utf-8")


def clear_flag(path: Path) -> bool:
    if path.exists():
        path.unlink()
        return True
    return False
