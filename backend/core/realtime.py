"""
Real-Time WebSocket Room Hub & Loyalty Tier Helper (Equivalent to ASP.NET SignalR Hub).
Broadcasts live seat holds, bookings, upgrades, resales, and dynamic price updates per event room.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from fastapi import WebSocket


class EventHub:
    def __init__(self) -> None:
        self.rooms: dict[int, set[WebSocket]] = {}
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    async def connect(self, event_id: int, ws: WebSocket) -> None:
        self.loop = asyncio.get_running_loop()
        await ws.accept()
        self.rooms.setdefault(event_id, set()).add(ws)

    def disconnect(self, event_id: int, ws: WebSocket) -> None:
        if event_id in self.rooms:
            self.rooms[event_id].discard(ws)

    async def _broadcast_async(self, event_id: int, payload: dict[str, Any]) -> None:
        conns = list(self.rooms.get(event_id, set()))
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(event_id, ws)

    def broadcast(self, event_id: int, payload: dict[str, Any]) -> None:
        if self.loop and not self.loop.is_closed() and self.rooms.get(event_id):
            try:
                asyncio.run_coroutine_threadsafe(self._broadcast_async(event_id, payload), self.loop)
            except Exception:
                pass


event_hub = EventHub()


def compute_loyalty_tier(points: int) -> dict[str, Any]:
    if points >= 1500:
        return {"tier": "GOLD", "discount_pct": 5, "next_tier": None, "points_to_next": 0}
    if points >= 500:
        return {"tier": "SILVER", "discount_pct": 3, "next_tier": "GOLD", "points_to_next": 1500 - points}
    return {"tier": "BRONZE", "discount_pct": 0, "next_tier": "SILVER", "points_to_next": 500 - points}
