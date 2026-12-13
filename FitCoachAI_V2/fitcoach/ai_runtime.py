"""Bounded, per-user AI execution for the single-worker Telegram deployment.

The gate keeps Telegram handlers responsive while limiting provider concurrency.
It is intentionally process-local: run one bot worker per deployment unless this
is replaced with a distributed queue/lock (for example Redis).
"""
import asyncio
from functools import partial


class AIRequestBusy(RuntimeError):
    """The same Telegram user already has an AI request in progress."""


class AIQueueFull(RuntimeError):
    """The bounded in-process AI queue has reached its capacity."""


class AIRequestGate:
    def __init__(self, max_concurrency=2, max_pending=10):
        if max_concurrency < 1 or max_pending < max_concurrency:
            raise ValueError("invalid AI gate capacity")
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._workout_semaphore = asyncio.Semaphore(1)
        self._state_lock = asyncio.Lock()
        self._users_in_progress = set()
        self._pending = 0
        self._max_pending = max_pending

    async def run(self, user_id, func, *args, serialize=False, **kwargs):
        user_id = int(user_id)
        async with self._state_lock:
            if user_id in self._users_in_progress:
                raise AIRequestBusy("این حساب یک درخواست هوش مصنوعی در حال پردازش دارد.")
            if self._pending >= self._max_pending:
                raise AIQueueFull("صف درخواست‌های هوش مصنوعی موقتاً پر است.")
            self._users_in_progress.add(user_id)
            self._pending += 1

        try:
            if serialize:
                # A workout waiting for the workout slot must not occupy a general
                # provider slot and block unrelated chat/nutrition requests.
                async with self._workout_semaphore:
                    async with self._semaphore:
                        return await asyncio.to_thread(partial(func, *args, **kwargs))
            async with self._semaphore:
                return await asyncio.to_thread(partial(func, *args, **kwargs))
        finally:
            async with self._state_lock:
                self._users_in_progress.discard(user_id)
                self._pending = max(0, self._pending - 1)


# Two provider calls may run at once; up to eight additional users can wait.
# This is a conservative starting point, not a claim of unlimited throughput.
ai_request_gate = AIRequestGate(max_concurrency=2, max_pending=10)


async def run_ai_for_user(user_id, func, *args, serialize=False, **kwargs):
    return await ai_request_gate.run(
        user_id, func, *args, serialize=serialize, **kwargs
    )
