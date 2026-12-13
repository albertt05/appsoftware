from __future__ import annotations

from ..contexts.catalog.models import Product
from ..contexts.ordering.models import Order, OrderItem, OrderStatus, OrderStatusChanged
from ..domain.ports import EventPublisher, OrderRepository, PaymentGateway, ProductCatalog


class PlaceOrder:
    def __init__(self, products: ProductCatalog, orders: OrderRepository, gateway: PaymentGateway, events: EventPublisher):
        self.products = products
        self.orders = orders
        self.gateway = gateway
        self.events = events

    def execute(self, customer_id: str, requested_lines: list[tuple[int, int]], gateway: PaymentGateway | None = None) -> Order:
        items = self._build_items(self._normalize_lines(requested_lines))
        order = Order.create(customer_id, items)
        order.order_number = self.orders.next_order_number()
        selected_gateway = gateway or self.gateway
        event = order.record_payment(selected_gateway.authorize(order.id, order.total))
        self.orders.save_with_inventory(order, reserve_inventory=(order.status is OrderStatus.CONFIRMED))
        self.events.publish(event)
        return order

    @staticmethod
    def _normalize_lines(requested_lines: list[tuple[int, int]]) -> dict[int, int]:
        quantities: dict[int, int] = {}
        for product_id, quantity in requested_lines:
            if quantity <= 0:
                raise ValueError(f"Quantity for product {product_id} must be greater than zero.")
            quantities[product_id] = quantities.get(product_id, 0) + quantity
        return quantities

    def _build_items(self, quantities: dict[int, int]) -> list[OrderItem]:
        items: list[OrderItem] = []
        for product_id, quantity in quantities.items():
            product: Product | None = self.products.get(product_id)
            if product is None:
                raise ValueError(f"Product {product_id} does not exist.")
            if product.available_quantity < quantity:
                raise ValueError(f"Only {product.available_quantity} unit(s) of {product.name} are available.")
            items.append(OrderItem(product.id, product.name, quantity, product.unit_price))
        return items


class UpdateOrderStatus:
    def __init__(self, orders: OrderRepository, events: EventPublisher):
        self.orders = orders
        self.events = events

    def execute(self, order_id: str, new_status: OrderStatus) -> Order:
        order = self.orders.get(order_id)
        if order is None:
            raise ValueError(f"Order {order_id} was not found.")
        event: OrderStatusChanged = order.transition_to(new_status)
        self.orders.update_status(order)
        self.events.publish(event)
        return order
