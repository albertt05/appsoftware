from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

from ..contexts.ordering.models import OrderStatusChanged
from ..domain.ports import EventPublisher


class InProcessEventBus(EventPublisher):
    """Observer pattern: handlers subscribe to committed order status events."""
    def __init__(self) -> None:
        self._handlers: list[Callable[[OrderStatusChanged], None]] = []

    def subscribe(self, handler: Callable[[OrderStatusChanged], None]) -> None:
        self._handlers.append(handler)

    def publish(self, event: OrderStatusChanged) -> None:
        for handler in tuple(self._handlers):
            handler(event)


class AuditLogObserver:
    def __call__(self, event: OrderStatusChanged) -> None:
        identifier = event.order_number or event.order_id
        print(f"[event] Order {identifier}: {event.old_status.value} -> {event.new_status.value}")

