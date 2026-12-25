"""Pydantic v2 request and response schemas for PantryBridge API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RoleType = Literal["restaurant", "supplier", "admin"]
RegisterRoleType = Literal["restaurant", "supplier"]
VerificationStatus = Literal["pending", "verified", "suspended"]
OrderStatus = Literal["pending", "confirmed", "preparing", "shipped", "delivered", "cancelled"]
ParFrequency = Literal["daily", "twice_weekly", "weekly", "biweekly", "monthly", "custom"]


# --- Auth ---
class RegisterRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: RegisterRoleType
    business_name: str = Field(min_length=2, max_length=160)
    cuisine_type: str = Field(default="Contemporary", max_length=80)
    specialty: str = Field(default="Specialty Wholesale", max_length=120)
    phone: str = Field(default="", max_length=40)
    address_line: str = Field(default="", max_length=200)
    city: str = Field(default="San Francisco", min_length=2, max_length=80)
    state: str = Field(default="CA", min_length=2, max_length=20)
    postal_code: str = Field(default="94107", min_length=3, max_length=20)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        lower = v.strip().lower()
        if "@" not in lower or "." not in lower.split("@")[-1]:
            raise ValueError("Please provide a valid email address.")
        return lower


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


# --- Catalog & Price Tiers ---
class PriceTierInput(BaseModel):
    min_qty: int = Field(ge=2, le=100000)
    unit_price_cents: int = Field(gt=0, le=100_000_000)


class ProductCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category_id: int = Field(gt=0)
    sku: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    unit: str = Field(min_length=1, max_length=40)
    pack_size: str = Field(default="", max_length=60)
    base_price_cents: int = Field(gt=0, le=100_000_000)
    tax_rate_bps: int = Field(default=825, ge=0, le=3000)
    moq: int = Field(default=1, ge=1, le=10000)
    stock_qty: int = Field(default=0, ge=0, le=1_000_000)
    lead_time_days: int = Field(default=1, ge=0, le=30)
    origin_region: str = Field(default="", max_length=120)
    tags: list[str] = Field(default_factory=list, max_length=12)
    is_organic: bool = False
    is_local: bool = False
    is_active: bool = True
    image_url: str = Field(default="", max_length=500)
    price_tiers: list[PriceTierInput] = Field(default_factory=list, max_length=10)


class ProductUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category_id: int | None = Field(default=None, gt=0)
    sku: str | None = Field(default=None, min_length=2, max_length=48)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    unit: str | None = Field(default=None, min_length=1, max_length=40)
    pack_size: str | None = Field(default=None, max_length=60)
    base_price_cents: int | None = Field(default=None, gt=0, le=100_000_000)
    tax_rate_bps: int | None = Field(default=None, ge=0, le=3000)
    moq: int | None = Field(default=None, ge=1, le=10000)
    stock_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    lead_time_days: int | None = Field(default=None, ge=0, le=30)
    origin_region: str | None = Field(default=None, max_length=120)
    tags: list[str] | None = Field(default=None, max_length=12)
    is_organic: bool | None = None
    is_local: bool | None = None
    is_active: bool | None = None
    image_url: str | None = Field(default=None, max_length=500)
    price_tiers: list[PriceTierInput] | None = Field(default=None, max_length=10)


# --- Supplier Profile ---
class SupplierProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    business_name: str | None = Field(default=None, min_length=2, max_length=160)
    tagline: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    specialty: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    address_line: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    state: str | None = Field(default=None, min_length=2, max_length=20)
    postal_code: str | None = Field(default=None, min_length=3, max_length=20)
    service_radius_miles: float | None = Field(default=None, ge=0, le=1000)
    base_lead_days: int | None = Field(default=None, ge=0, le=30)
    min_order_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    delivery_fee_cents: int | None = Field(default=None, ge=0, le=500_000)
    free_delivery_threshold_cents: int | None = Field(default=None, ge=0, le=100_000_000)


# --- Cart ---
class CartItemAddRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_id: int = Field(gt=0)
    qty: int = Field(ge=1, le=100000)
    note: str = Field(default="", max_length=500)


class CartItemUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    qty: int = Field(ge=0, le=100000)
    note: str | None = Field(default=None, max_length=500)


# --- Orders ---
class CheckoutRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    requested_delivery_date: str | None = Field(default=None, max_length=32)
    delivery_address: str = Field(default="", max_length=300)
    notes: str = Field(default="", max_length=1000)
    supplier_notes: dict[str, str] = Field(default_factory=dict)


class OrderStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: OrderStatus
    note: str = Field(default="", max_length=500)
    tracking_note: str = Field(default="", max_length=200)
    cancel_reason: str = Field(default="", max_length=500)


# --- RFQs ---
class RfqItemInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_name: str = Field(min_length=2, max_length=160)
    category_id: int | None = Field(default=None, gt=0)
    unit: str = Field(min_length=1, max_length=40)
    qty: int = Field(ge=1, le=100000)
    target_unit_price_cents: int | None = Field(default=None, gt=0, le=100_000_000)
    notes: str = Field(default="", max_length=500)


class RfqCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=2000)
    target_supplier_id: int | None = Field(default=None, gt=0)
    needed_by_date: str | None = Field(default=None, max_length=32)
    items: list[RfqItemInput] = Field(min_length=1, max_length=50)


class RfqQuoteItemInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rfq_item_id: int = Field(gt=0)
    product_id: int | None = Field(default=None, gt=0)
    unit_price_cents: int = Field(gt=0, le=100_000_000)
    qty: int | None = Field(default=None, ge=1, le=100000)
    notes: str = Field(default="", max_length=500)


class RfqQuoteCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    delivery_fee_cents: int = Field(default=0, ge=0, le=500_000)
    lead_time_days: int = Field(default=2, ge=0, le=60)
    valid_until: str | None = Field(default=None, max_length=32)
    message: str = Field(default="", max_length=1500)
    items: list[RfqQuoteItemInput] = Field(min_length=1, max_length=50)


# --- Par Lists ---
class ParListItemInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    product_id: int = Field(gt=0)
    par_qty: int = Field(ge=1, le=100000)
    on_hand_qty: int = Field(default=0, ge=0, le=100000)
    notes: str = Field(default="", max_length=300)


class ParListCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    frequency: ParFrequency = "weekly"
    items: list[ParListItemInput] = Field(default_factory=list, max_length=100)


class ParListUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    frequency: ParFrequency | None = None
    items: list[ParListItemInput] | None = Field(default=None, max_length=100)


class ParListLoadRequest(BaseModel):
    on_hand_overrides: dict[str, int] = Field(default_factory=dict)


# --- Messages ---
class ThreadCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    subject: str = Field(min_length=2, max_length=160)
    supplier_id: int | None = Field(default=None, gt=0)
    restaurant_id: int | None = Field(default=None, gt=0)
    order_id: int | None = Field(default=None, gt=0)
    rfq_id: int | None = Field(default=None, gt=0)
    body: str = Field(min_length=1, max_length=3000)


class MessageCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    body: str = Field(min_length=1, max_length=3000)


# --- Reviews ---
class ReviewCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rating: int = Field(ge=1, le=5)
    quality_rating: int | None = Field(default=None, ge=1, le=5)
    delivery_rating: int | None = Field(default=None, ge=1, le=5)
    value_rating: int | None = Field(default=None, ge=1, le=5)
    comment: str = Field(default="", max_length=2000)


class ReviewReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reply: str = Field(min_length=2, max_length=1500)


# --- Admin ---
class VerificationUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    verification_status: VerificationStatus


class ReviewModerationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    is_hidden: bool
    moderation_note: str = Field(default="", max_length=500)
