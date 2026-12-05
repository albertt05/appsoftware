"""Compatibility exports. New code should import from its bounded context."""
from ..contexts.catalog.models import Product
from ..contexts.ordering.models import (
    Order, OrderItem, OrderStatus, OrderStatusChanged, PaymentAuthorization,
)

__all__ = ["Product", "Order", "OrderItem", "OrderStatus", "OrderStatusChanged", "PaymentAuthorization"]
