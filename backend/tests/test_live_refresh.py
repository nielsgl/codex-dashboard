from __future__ import annotations

import asyncio

import pytest

from codex_dashboard_backend.services.live_refresh import LiveRefreshCoordinator, RefreshEventBroadcaster


class _Runner:
    def __init__(self, delay_seconds: float = 0.0, fail: bool = False):
        self.calls = 0
        self.delay_seconds = delay_seconds
        self.fail = fail

    def run_refresh(self) -> str:
        import time

        self.calls += 1
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        if self.fail:
            raise RuntimeError("boom")
        return f"run-{self.calls}"


class _Socket:
    def __init__(self, fail: bool = False):
        self.messages: list[dict] = []
        self.fail = fail

    async def accept(self) -> None:
        return None

    async def send_json(self, payload: dict) -> None:
        if self.fail:
            raise RuntimeError("send failed")
        self.messages.append(payload)


@pytest.mark.asyncio
async def test_live_refresh_single_flight_skips_overlapping_runs():
    runner = _Runner(delay_seconds=0.2)
    coordinator = LiveRefreshCoordinator(
        runner,
        RefreshEventBroadcaster(),
        enabled=False,
        interval_seconds=10,
    )

    first = asyncio.create_task(coordinator.trigger_refresh(source="manual"))
    await asyncio.sleep(0.05)
    second = await coordinator.trigger_refresh(source="manual")
    first_result = await first

    assert first_result.status == "success"
    assert second.status == "skipped"
    assert runner.calls == 1


@pytest.mark.asyncio
async def test_broadcaster_handles_failing_connections_without_blocking():
    broadcaster = RefreshEventBroadcaster()
    ok_socket = _Socket()
    bad_socket = _Socket(fail=True)

    await broadcaster.connect(ok_socket)  # type: ignore[arg-type]
    await broadcaster.connect(bad_socket)  # type: ignore[arg-type]
    await broadcaster.broadcast({"event_type": "refresh_completed"})

    assert ok_socket.messages
    await broadcaster.disconnect(ok_socket)  # type: ignore[arg-type]
    await broadcaster.disconnect(bad_socket)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_periodic_refresh_disabled_does_not_start_loop():
    runner = _Runner()
    coordinator = LiveRefreshCoordinator(
        runner,
        RefreshEventBroadcaster(),
        enabled=False,
        interval_seconds=1,
    )
    await coordinator.start()
    await asyncio.sleep(0.05)
    await coordinator.stop()
    assert runner.calls == 0


@pytest.mark.asyncio
async def test_refresh_failure_returns_failed_without_raising_when_requested():
    runner = _Runner(fail=True)
    coordinator = LiveRefreshCoordinator(
        runner,
        RefreshEventBroadcaster(),
        enabled=False,
        interval_seconds=10,
    )
    result = await coordinator.trigger_refresh(source="interval", raise_errors=False)
    assert result.status == "failed"
