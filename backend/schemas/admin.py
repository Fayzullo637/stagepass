"""Admin user/promo management and Database Inspector Lab DTOs."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class AdminUserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=120)
    phone: str = Field(default="+998 90 000 00 00", max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    role: str = Field(default="ORGANIZER")  # 'ADMIN' | 'ORGANIZER' | 'CUSTOMER'
    wallet_balance: int = Field(default=0, ge=0, le=100000000)


class AdminUserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, min_length=5, max_length=30)
    role: Optional[str] = None
    is_active: Optional[int] = Field(default=None, ge=0, le=1)
    new_password: Optional[str] = Field(default=None, min_length=6, max_length=64)


class AdminWalletAdjustRequest(BaseModel):
    delta_uzs: int = Field(..., ge=-50000000, le=50000000)
    reason: str = Field(default="Admin manual wallet adjustment", min_length=3, max_length=200)


class PromoCreateRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=24)
    discount_pct: int = Field(..., ge=1, le=80)
    max_uses: int = Field(..., ge=1, le=5000)
    expires_at: str = "2027-06-30"


class PromoUpdateRequest(BaseModel):
    discount_pct: Optional[int] = Field(default=None, ge=1, le=80)
    max_uses: Optional[int] = Field(default=None, ge=1, le=5000)
    expires_at: Optional[str] = None
    is_active: Optional[int] = Field(default=None, ge=0, le=1)


class TriggerTestRequest(BaseModel):
    scenario: str  # 'double_booking' | 'promo_overuse' | 'cancelled_event' | 'refund_sync' | 'resale_anti_scalper'


class AcidSimRequest(BaseModel):
    scenario: str  # 'tx1_checkout_rollback' | 'tx2_refund_rollback' | 'tx3_cancel_rollback'


class CustomSqlRequest(BaseModel):
    sql: str = Field(..., min_length=6, max_length=2500)
