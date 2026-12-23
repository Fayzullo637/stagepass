"""Event catalog, seat hold, waitlist, review, and studio management DTOs."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class SeatHoldRequest(BaseModel):
    seat_ids: list[int] = Field(..., min_length=0, max_length=8)


class WaitlistJoinRequest(BaseModel):
    tier_code: str = Field(default="ANY")


class ReviewCreateRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=4, max_length=400)


class EventCreateRequest(BaseModel):
    title: str = Field(..., min_length=4, max_length=180)
    artist: str = Field(..., min_length=2, max_length=140)
    description: str = Field(..., min_length=10, max_length=600)
    venue_id: int
    category_id: int
    event_date: str
    doors_open: str = "18:30"
    base_price: int = Field(..., ge=25000, le=10000000)
    service_fee: int = Field(default=15000, ge=0, le=500000)
    poster_url: str = "/posters/poster_symphony.jpg"
    is_featured: int = Field(default=0, ge=0, le=1)


class EventUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=4, max_length=180)
    artist: Optional[str] = Field(default=None, min_length=2, max_length=140)
    description: Optional[str] = None
    event_date: Optional[str] = None
    base_price: Optional[int] = Field(default=None, ge=25000, le=10000000)
    status: Optional[str] = None
    is_featured: Optional[int] = None


class CancelEventRequest(BaseModel):
    simulate_failure: bool = False


class DynamicPricingRequest(BaseModel):
    pct_change: Optional[int] = Field(default=None, ge=-50, le=100)
    new_base_price: Optional[int] = Field(default=None, ge=30000, le=5000000)
    flash_promo_code: Optional[str] = None
    flash_discount_pct: int = Field(default=20, ge=5, le=60)
    flash_max_uses: int = Field(default=25, ge=1, le=500)
