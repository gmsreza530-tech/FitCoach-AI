"""Concurrency and per-user isolation tests for the AI request gate."""
import asyncio
import threading
import time
import unittest

from fitcoach.ai_runtime import AIQueueFull, AIRequestBusy, AIRequestGate


class AIRequestGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_limits_provider_concurrency_and_allows_multiple_users(self):
        gate = AIRequestGate(max_concurrency=2, max_pending=6)
        lock = threading.Lock()
        active = 0
        peak = 0

        def provider_call():
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.04)
            with lock:
                active -= 1
            return "ok"

        results = await asyncio.gather(
            *(gate.run(user_id, provider_call) for user_id in range(1, 6))
        )
        self.assertEqual(results, ["ok"] * 5)
        self.assertEqual(peak, 2)

    async def test_same_user_cannot_start_duplicate_ai_request(self):
        gate = AIRequestGate(max_concurrency=1, max_pending=3)
        started = asyncio.Event()
        release = asyncio.Event()

        def provider_call():
            started_loop = asyncio.run_coroutine_threadsafe(started.set(), loop)
            started_loop.result()
            release_loop = asyncio.run_coroutine_threadsafe(release.wait(), loop)
            release_loop.result()
            return "ok"

        loop = asyncio.get_running_loop()
        task = asyncio.create_task(gate.run(42, provider_call))
        await started.wait()
        with self.assertRaises(AIRequestBusy):
            await gate.run(42, lambda: "duplicate")
        release.set()
        self.assertEqual(await task, "ok")

    async def test_queue_capacity_is_bounded(self):
        gate = AIRequestGate(max_concurrency=1, max_pending=2)
        started = asyncio.Event()
        release = asyncio.Event()

        def provider_call():
            asyncio.run_coroutine_threadsafe(started.set(), loop).result()
            asyncio.run_coroutine_threadsafe(release.wait(), loop).result()
            return "ok"

        loop = asyncio.get_running_loop()
        first = asyncio.create_task(gate.run(1, provider_call))
        await started.wait()
        second = asyncio.create_task(gate.run(2, lambda: "queued"))
        for _ in range(20):
            if gate._pending == 2:
                break
            await asyncio.sleep(0.005)
        self.assertEqual(gate._pending, 2)
        with self.assertRaises(AIQueueFull):
            await gate.run(3, lambda: "rejected")
        release.set()
        self.assertEqual(await first, "ok")
        self.assertEqual(await second, "queued")


if __name__ == "__main__":
    unittest.main()
