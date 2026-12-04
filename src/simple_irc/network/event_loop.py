"""The network thread. One asyncio event loop, on one background thread, looks
after every server's connection, so the window never waits for the network.

Code in the window hands work to it with submit (for a coroutine) or call (for
a plain function). Everything a connection does with its socket happens on
this thread, so the connection needs no locks."""

from __future__ import annotations

import asyncio
import concurrent.futures
import threading
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class NetworkThread:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def loop(self) -> asyncio.AbstractEventLoop:
        """The event loop, started the first time it is needed."""
        with self._lock:
            if self._loop is None:
                ready = threading.Event()
                loop = asyncio.new_event_loop()

                def run() -> None:
                    asyncio.set_event_loop(loop)
                    loop.call_soon(ready.set)
                    loop.run_forever()

                self._thread = threading.Thread(target=run, name="simple-irc network", daemon=True)
                self._thread.start()
                ready.wait()
                self._loop = loop
            return self._loop

    def in_loop(self) -> bool:
        """True when called from the network thread itself."""
        return self._thread is not None and threading.current_thread() is self._thread

    def submit(self, coro: Coroutine[Any, Any, T]) -> concurrent.futures.Future[T]:
        """Run a coroutine on the network thread. Safe to call from any thread."""
        return asyncio.run_coroutine_threadsafe(coro, self.loop())

    def call(self, function: Callable[..., object], *args: object) -> None:
        """Run a plain function on the network thread, soon. Calls run in the
        order they were made. Safe to call from any thread."""
        self.loop().call_soon_threadsafe(function, *args)


network = NetworkThread()
