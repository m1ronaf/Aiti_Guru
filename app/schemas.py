from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PaymentType(str, Enum):
    CASH = "CASH"
    ACQUIRING = "ACQUIRING"


class PaymentStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class OrderStatus(str, Enum):
    UNPAID = "UNPAID"
    PARTIAL = "PARTIAL"
    PAID = "PAID"


class CreatePaymentRequest(BaseModel):
    order_id: int
    amount: Decimal = Field(..., gt=0)
    type: PaymentType


class RefundPaymentRequest(BaseModel):
    payment_id: int


class PaymentResponse(BaseModel):
    id: int
    order_id: int
    amount: Decimal
    type: str
    status: str
    external_transaction_id: Optional[str] = None

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: int
    total_amount: Decimal
    paid_amount: Decimal
    status: str
