"""Single PostgreSQL LISTEN connection for all local clients. Only send invalidations over SSE."""

import asyncio
import logging
from threading import Event, Thread

import psycopg
from fastapi.responses import StreamingResponse

from .database import connect

logger = logging.getLogger(__name__)


class Changes:
    def __init__(self):
        self.stop = Event()
        self.clients = {}
        self.loop = asyncio.get_running_loop()
        self.thread = Thread(target=self.listen, name="desk-changes", daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=3)

    def listen(self):
        while not self.stop.is_set():
            try:
                with connect() as conn:
                    conn.autocommit = True
                    conn.execute("LISTEN desk_changes")
                    self.loop.call_soon_threadsafe(self.refresh)
                    while not self.stop.is_set():
                        for notification in conn.notifies(timeout=1):
                            self.loop.call_soon_threadsafe(self.refresh, notification.payload)
            except psycopg.Error as exc:
                logger.warning("change listener interrupted: %s", type(exc).__name__)
                self.stop.wait(2)

    def refresh(self, payload=None):
        for event, (space, ticket) in self.clients.items():
            if (
                not payload
                or (ticket is None and payload.startswith(space + ":"))
                or payload == f"{space}:ticket:{ticket}"
            ):
                event.set()

    def stream(self, space, ticket=None):
        async def produce():
            changed = asyncio.Event()
            self.clients[changed] = (space, ticket)
            try:
                yield "data: ready\n\n"
                while True:
                    try:
                        await asyncio.wait_for(changed.wait(), timeout=15)
                        changed.clear()
                        yield "data: changed\n\n"
                    except TimeoutError:
                        yield ": heartbeat\n\n"
            finally:
                self.clients.pop(changed, None)

        return StreamingResponse(
            produce(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
        )
