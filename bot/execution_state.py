from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum


class TradeState(str, Enum):
    IDLE = "idle"
    SIGNAL = "signal"
    PENDING = "pending"
    FILLED = "filled"
    MANAGING = "managing"
    FLAT = "flat"


@dataclass
class SymbolLifecycle:
    """Per-symbol execution lifecycle (idle → signal → pending → filled → managing → flat)."""

    symbol: str
    state: TradeState = TradeState.IDLE
    pending_order_ticket: int | None = None
    position_ticket: int | None = None
    last_intent_id: str | None = None
    updated_at: float = field(default_factory=time.time)

    def mark_signal(self, intent_id: str) -> None:
        self.state = TradeState.SIGNAL
        self.last_intent_id = intent_id
        self.updated_at = time.time()

    def mark_pending(self, ticket: int) -> None:
        self.state = TradeState.PENDING
        self.pending_order_ticket = int(ticket)
        self.updated_at = time.time()

    def mark_filled(self, pos_ticket: int) -> None:
        self.state = TradeState.FILLED
        self.position_ticket = int(pos_ticket)
        self.pending_order_ticket = None
        self.updated_at = time.time()

    def mark_managing(self) -> None:
        self.state = TradeState.MANAGING
        self.updated_at = time.time()

    def mark_flat(self) -> None:
        self.state = TradeState.IDLE
        self.position_ticket = None
        self.pending_order_ticket = None
        self.updated_at = time.time()


def make_intent_id(symbol: str, direction: str, entry_tf: str, bar_time) -> str:
    """Idempotent trade intent: broker symbol + side + timeframe + decision bar timestamp."""
    if hasattr(bar_time, "isoformat"):
        ts = bar_time.isoformat()
    elif hasattr(bar_time, "value"):
        ts = str(bar_time.value)
    else:
        ts = str(bar_time)
    return f"{symbol}|{str(direction).lower()}|{entry_tf}|{ts}"


class IntentDedupStore:
    """Ring of recently executed intent ids to prevent duplicate sends."""

    def __init__(self, max_items: int = 800, ttl_secs: float = 86400 * 7) -> None:
        self.max_items = max_items
        self.ttl_secs = ttl_secs
        self._seen: dict[str, float] = {}

    def _prune(self) -> None:
        now = time.time()
        cutoff = now - self.ttl_secs
        stale = [k for k, t in self._seen.items() if t < cutoff]
        for k in stale:
            del self._seen[k]
        if len(self._seen) > self.max_items:
            for k, _ in sorted(self._seen.items(), key=lambda x: x[1])[: len(self._seen) - self.max_items // 2]:
                del self._seen[k]

    def already_executed(self, intent_id: str) -> bool:
        self._prune()
        return intent_id in self._seen

    def record_executed(self, intent_id: str) -> None:
        self._seen[intent_id] = time.time()
        self._prune()
