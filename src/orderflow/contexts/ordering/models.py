"""Ordering bounded-context aggregate and value objects."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4
from ...domain.value_objects import Money


class OrderStatus(str, Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    CONFIRMED = "CONFIRMED"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    PROCESSING = "PROCESSING"
    SHIPPED = "SHIPPED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True, slots=True)
class OrderItem:
    product_id: int
    product_name: str
    quantity: int
    unit_price: Money

    @property
    def line_total(self) -> Money:
        return self.unit_price.multiply(self.quantity)


@dataclass(frozen=True, slots=True)
class PaymentAuthorization:
    approved: bool
    reference: str
    message: str


@dataclass(frozen=True, slots=True)
class OrderStatusChanged:
    order_id: str
    old_status: OrderStatus
    new_status: OrderStatus
    order_number: str = ""
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class Order:
    id: str
    customer_id: str
    items: list[OrderItem]
    status: OrderStatus
    created_at: datetime
    payment_reference: str = ""
    order_number: str = ""

    @classmethod
    def create(cls, customer_id: str, items: list[OrderItem]) -> "Order":
        if not customer_id.strip():
            raise ValueError("Customer ID cannot be empty.")
        if not items:
            raise ValueError("An order must contain at least one item.")
        currencies = {item.unit_price.currency for item in items}
        if len(currencies) != 1:
            raise ValueError("All order items must use the same currency.")
        return cls(str(uuid4()), customer_id.strip(), items, OrderStatus.PENDING_PAYMENT, datetime.now(timezone.utc))

    @property
    def total(self) -> Money:
        total = Money.zero(self.items[0].unit_price.currency)
        for item in self.items:
            total += item.line_total
        return total

    def record_payment(self, authorization: PaymentAuthorization) -> OrderStatusChanged:
        old_status = self.status
        self.payment_reference = authorization.reference
        self.status = OrderStatus.CONFIRMED if authorization.approved else OrderStatus.PAYMENT_FAILED
        return OrderStatusChanged(self.id, old_status, self.status, self.order_number)

    def transition_to(self, new_status: OrderStatus) -> OrderStatusChanged:
        allowed = {
            OrderStatus.CONFIRMED: {OrderStatus.PROCESSING, OrderStatus.CANCELLED},
            OrderStatus.PROCESSING: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
        }
        if new_status not in allowed.get(self.status, set()):
            raise ValueError(f"Cannot change order status from {self.status.value} to {new_status.value}.")
        old_status = self.status
        self.status = new_status
        return OrderStatusChanged(self.id, old_status, new_status, self.order_number)
