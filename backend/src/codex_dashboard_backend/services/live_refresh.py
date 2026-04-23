from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class RefreshRunner(Protocol):
    def run_refresh(self) -> str:
        ...


@dataclass(slots=True)
class RefreshResult:
    run_id: str | None
    status: str


class RefreshEventBroadcaster:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, payload: dict) -> None:
        async with self._lock:
            sockets = list(self._connections)

        if not sockets:
            return

        stale: list[WebSocket] = []
        for socket in sockets:
            try:
                await asyncio.wait_for(socket.send_json(payload), timeout=1.0)
            except (TimeoutError, WebSocketDisconnect, RuntimeError):
                stale.append(socket)

        if stale:
            async with self._lock:
                for socket in stale:
                    self._connections.discard(socket)


class LiveRefreshCoordinator:
    def __init__(
        self,
        runner: RefreshRunner,
        broadcaster: RefreshEventBroadcaster,
        *,
        enabled: bool,
        interval_seconds: int,
        startup_delay_seconds: int = 0,
    ) -> None:
        self._runner = runner
        self.broadcaster = broadcaster
        self._enabled = enabled
        self._interval_seconds = max(1, int(interval_seconds))
        self._startup_delay_seconds = max(0, int(startup_delay_seconds))
        self._refresh_lock = asyncio.Lock()
        self._loop_task: asyncio.Task | None = None
        self._stopping = asyncio.Event()
        self.last_refresh_at: str | None = None

    async def start(self) -> None:
        if not self._enabled or self._loop_task is not None:
            return
        self._stopping.clear()
        self._loop_task = asyncio.create_task(self._run_loop(), name="live-refresh-loop")

    async def stop(self) -> None:
        self._stopping.set()
        if self._loop_task is None:
            return

        self._loop_task.cancel()
        try:
            await self._loop_task
        except asyncio.CancelledError:
            pass
        self._loop_task = None

    async def trigger_refresh(self, *, source: str = "manual", raise_errors: bool = True) -> RefreshResult:
        if self._refresh_lock.locked():
            return RefreshResult(run_id=None, status="skipped")

        async with self._refresh_lock:
            started_at = _utc_now_iso()
            await self.broadcaster.broadcast(
                {
                    "event_type": "refresh_started",
                    "timestamp": started_at,
                    "run_id": None,
                    "status": "running",
                    "source": source,
                    "changes": None,
                }
            )

            try:
                run_id = await asyncio.to_thread(self._runner.run_refresh)
            except Exception as exc:
                failed_at = _utc_now_iso()
                self.last_refresh_at = failed_at
                await self.broadcaster.broadcast(
                    {
                        "event_type": "refresh_failed",
                        "timestamp": failed_at,
                        "run_id": None,
                        "status": "failed",
                        "source": source,
                        "error": str(exc),
                        "changes": None,
                    }
                )
                if raise_errors:
                    raise
                return RefreshResult(run_id=None, status="failed")

            completed_at = _utc_now_iso()
            self.last_refresh_at = completed_at
            await self.broadcaster.broadcast(
                {
                    "event_type": "refresh_completed",
                    "timestamp": completed_at,
                    "run_id": run_id,
                    "status": "success",
                    "source": source,
                    "changes": None,
                }
            )
            return RefreshResult(run_id=run_id, status="success")

    async def _run_loop(self) -> None:
        if self._startup_delay_seconds > 0:
            await asyncio.sleep(self._startup_delay_seconds)

        while not self._stopping.is_set():
            await self.trigger_refresh(source="interval", raise_errors=False)
            await asyncio.sleep(self._interval_seconds)
