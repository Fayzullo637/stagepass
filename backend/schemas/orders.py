"""Checkout, ticket operations, resale marketplace, split-bill, and promo validation DTOs."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class PromoValidateRequest(BaseModel):
    code: str


class CheckoutRequest(BaseModel):
    event_id: int
    seat_ids: list[int] = Field(..., min_length=1, max_length=8)
    addon_ids: list[int] = Field(default_factory=list)
    promo_code: Optional[str] = None
    holder_name: Optional[str] = None
    redeem_points: bool = False
    simulate_failure: Optional[str] = None  # None | 'payment_error' | 'insufficient_funds'


class RefundRequest(BaseModel):
    simulate_failure: bool = False


class TicketTransferRequest(BaseModel):
    recipient: str = Field(..., min_length=2, max_length=120)


class ResaleListRequest(BaseModel):
    asking_price: int = Field(..., ge=10000, le=50000000)


class SeatUpgradeRequest(BaseModel):
    new_seat_id: int


class SplitShareInput(BaseModel):
    seat_id: int
    recipient: str  # 'SELF' or username/email


class SplitCreateRequest(BaseModel):
    event_id: int
    shares: list[SplitShareInput] = Field(..., min_length=2, max_length=6)
