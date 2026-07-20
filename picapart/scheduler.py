from __future__ import annotations

import random
import time
from datetime import datetime, timedelta
from typing import Callable, Optional


class Scheduler:
    def __init__(self, interval_minutes: float = 60, jitter_minutes: float = 10):
        self.base_interval = interval_minutes
        self.jitter = jitter_minutes
        self._running = False
        self._callback: Optional[Callable[[], None]] = None

    def _next_interval(self) -> float:
        jitter_seconds = random.uniform(-self.jitter, self.jitter) * 60
        return max(1, self.base_interval * 60 + jitter_seconds)

    def run(self, callback: Callable[[], None]):
        self._callback = callback
        self._running = True
        while self._running:
            callback()
            delay = self._next_interval()
            self._sleep(delay)

    def _sleep(self, seconds: float):
        time.sleep(seconds)

    def stop(self):
        self._running = False


class CronScheduler:
    def __init__(self, cron_expression: str, jitter_minutes: float = 10):
        self.cron = cron_expression
        self.jitter = jitter_minutes
        self._running = False
        self._callback: Optional[Callable[[], None]] = None

    def run(self, callback: Callable[[], None]):
        self._callback = callback
        self._running = True
        while self._running:
            self._wait_for_next()
            if not self._running:
                break
            callback()

    def _wait_for_next(self):
        now = datetime.now()
        target = now.replace(minute=0, second=0, microsecond=0)
        parts = self.cron.split()
        if len(parts) >= 1 and parts[0] != "*":
            target = target.replace(hour=int(parts[0]))
        if len(parts) >= 2 and parts[1] != "*":
            target = target.replace(hour=int(parts[0]), minute=int(parts[1]))
        else:
            target = target.replace(hour=int(parts[0]))

        if target <= now:
            target += timedelta(days=1)

        jitter_seconds = random.uniform(-self.jitter, self.jitter) * 60
        target += timedelta(seconds=jitter_seconds)
        delay = (target - now).total_seconds()
        if delay > 0:
            self._sleep(delay)

    def _sleep(self, seconds: float):
        time.sleep(seconds)

    def stop(self):
        self._running = False
