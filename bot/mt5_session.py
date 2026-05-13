from __future__ import annotations

import time
from dataclasses import dataclass

import MetaTrader5 as mt5


@dataclass
class MT5Session:
    """Reconnecting MT5 terminal session (account login)."""

    login: int
    password: str
    server: str
    path: str | None = None
    last_ok_at: float = 0.0
    fail_streak: int = 0

    def initialize(self) -> bool:
        kw: dict = {"login": int(self.login), "password": str(self.password), "server": str(self.server)}
        if self.path:
            kw["path"] = self.path
        ok = bool(mt5.initialize(**kw))
        if ok:
            self.last_ok_at = time.time()
            self.fail_streak = 0
        return ok

    def shutdown(self) -> None:
        try:
            mt5.shutdown()
        except Exception:
            pass

    def ping(self) -> bool:
        ai = mt5.account_info()
        return ai is not None

    def ensure(self, max_retries: int = 4, backoff_base: float = 1.8) -> bool:
        if self.ping():
            self.last_ok_at = time.time()
            return True
        for attempt in range(max_retries):
            self.shutdown()
            time.sleep(backoff_base**attempt)
            if self.initialize() and self.ping():
                self.last_ok_at = time.time()
                return True
            self.fail_streak += 1
        return False

    def touch_ok(self) -> None:
        self.last_ok_at = time.time()
