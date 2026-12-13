import sqlite3
import json
import tempfile
import threading
import unittest
from decimal import Decimal
from http.server import HTTPServer
from urllib.request import Request, urlopen
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from orderflow.application.use_cases import PlaceOrder, UpdateOrderStatus
from orderflow.contexts.catalog.models import Product
from orderflow.contexts.ordering.models import OrderStatus, PaymentAuthorization
from orderflow.domain.value_objects import Money
from orderflow.infrastructure.events import InProcessEventBus
from orderflow.infrastructure.payments import (CircuitBreaker, CircuitBreakerOpen, ResilientPaymentGateway,
                                                TransientPaymentError, PaymentGatewayFactory)
from orderflow.infrastructure.sqlite_repository import SqliteOrderRepository, SqliteProductCatalog
from orderflow.application.composition import OrderFlowService
from orderflow.presentation.http_api import create_handler


class MemoryCatalog:
    def __init__(self):
        self.products = {1: Product(1, "Bag", Money(Decimal("10.00")), 5), 2: Product(2, "Mug", Money(Decimal("3.00")), 4)}

    def get(self, product_id):
        return self.products.get(product_id)

    def list_all(self):
        return list(self.products.values())


class MemoryOrders:
    def __init__(self):
        self.saved = []
        self.counter = 0

    def next_order_number(self):
        self.counter += 1
        return f"ORD-{self.counter:06d}"

    def save_with_inventory(self, order, reserve_inventory):
        self.saved.append((order, reserve_inventory))

    def get(self, order_id):
        return next((o for o, _ in self.saved if o.id == order_id), None)

    def list_all(self):
        return [o for o, _ in self.saved]

    def update_status(self, order):
        pass


class FakeGateway:
    def __init__(self, approved=True):
        self.approved = approved

    def authorize(self, order_id, amount):
        return PaymentAuthorization(self.approved, "TEST-1", "test")


class OrderFlowTests(unittest.TestCase):
    def setUp(self):
        self.catalog = MemoryCatalog()
        self.orders = MemoryOrders()
        self.events = InProcessEventBus()
        self.placer = PlaceOrder(self.catalog, self.orders, FakeGateway(), self.events)

    def test_duplicate_lines_are_combined_and_total_is_exact(self):
        order = self.placer.execute("student", [(1, 1), (1, 2), (2, 1)])
        self.assertEqual(order.total, Money(Decimal("33.00")))
        self.assertEqual(order.order_number, "ORD-000001")
        self.assertEqual(len(order.items), 2)
        self.assertEqual(order.items[0].quantity, 3)
        self.assertTrue(self.orders.saved[0][1])

    def test_rejects_invalid_quantity_and_insufficient_stock(self):
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            self.placer.execute("student", [(1, 0)])
        with self.assertRaisesRegex(ValueError, "available"):
            self.placer.execute("student", [(1, 6)])

    def test_declined_payment_does_not_reserve_inventory(self):
        order = PlaceOrder(self.catalog, self.orders, FakeGateway(False), self.events).execute("student", [(1, 1)])
        self.assertEqual(order.status, OrderStatus.PAYMENT_FAILED)
        self.assertFalse(self.orders.saved[-1][1])

    def test_status_transitions_enforce_domain_rules(self):
        order = self.placer.execute("student", [(1, 1)])
        UpdateOrderStatus(self.orders, self.events).execute(order.id, OrderStatus.PROCESSING)
        self.assertEqual(order.status, OrderStatus.PROCESSING)
        with self.assertRaisesRegex(ValueError, "Cannot change"):
            UpdateOrderStatus(self.orders, self.events).execute(order.id, OrderStatus.CONFIRMED)

    def test_flaky_demo_gateway_recovers_after_one_retry(self):
        order = self.placer.execute("student", [(1, 1)], gateway=PaymentGatewayFactory.create("flaky"))
        self.assertEqual(order.status, OrderStatus.CONFIRMED)


class ResilienceTests(unittest.TestCase):
    def test_circuit_breaker_opens_after_threshold(self):
        breaker = CircuitBreaker(failure_threshold=2)
        def fail():
            raise TransientPaymentError("down")
        for _ in range(2):
            with self.assertRaises(TransientPaymentError):
                breaker.call(fail)
        with self.assertRaises(CircuitBreakerOpen):
            breaker.call(fail)


class SqliteRepositoryTests(unittest.TestCase):
    def test_order_and_stock_are_written_to_shared_database(self):
        connection = sqlite3.connect(":memory:")
        catalog = SqliteProductCatalog(connection)
        repository = SqliteOrderRepository(connection)
        placer = PlaceOrder(catalog, repository, FakeGateway(), InProcessEventBus())
        before = catalog.get(1).available_quantity
        order = placer.execute("student", [(1, 2)])
        self.assertEqual(order.order_number, "ORD-000001")
        self.assertEqual(repository.get(order.id).status, OrderStatus.CONFIRMED)
        self.assertEqual(repository.get("ORD-000001").id, order.id)
        self.assertEqual(catalog.get(1).available_quantity, before - 2)
        connection.close()

    def test_existing_uuid_orders_receive_numbers_without_data_loss(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.executescript("""
            CREATE TABLE orders (
                id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, status TEXT NOT NULL,
                total TEXT NOT NULL, created_at TEXT NOT NULL, payment_reference TEXT NOT NULL
            );
            CREATE TABLE order_items (
                order_id TEXT NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price TEXT NOT NULL
            );
            INSERT INTO orders VALUES ('legacy-uuid', 'old-customer', 'CONFIRMED', '5.00',
                '2026-01-01T12:00:00+00:00', 'PAY-OLD');
            INSERT INTO order_items VALUES ('legacy-uuid', 1, 'Old product', 1, '5.00');
        """)
        repository = SqliteOrderRepository(connection)
        legacy_order = repository.get("ORD-000001")
        self.assertIsNotNone(legacy_order)
        self.assertEqual(legacy_order.id, "legacy-uuid")
        self.assertEqual(legacy_order.order_number, "ORD-000001")
        self.assertEqual(repository.next_order_number(), "ORD-000002")
        connection.close()


class HttpApiTests(unittest.TestCase):
    def test_health_products_and_create_order(self):
        with tempfile.TemporaryDirectory() as directory:
            service = OrderFlowService(Path(directory))
            server = HTTPServer(("127.0.0.1", 0), create_handler(service))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with urlopen(base + "/health") as response:
                    self.assertEqual(json.load(response)["status"], "ok")
                with urlopen(base + "/v1/products") as response:
                    self.assertGreaterEqual(len(json.load(response)), 1)
                request = Request(base + "/v1/orders", data=json.dumps({
                    "customer_id": "api-test", "items": [{"product_id": 1, "quantity": 1}],
                    "payment_method": "card",
                }).encode(), headers={"Content-Type": "application/json"}, method="POST")
                with urlopen(request) as response:
                    payload = json.load(response)
                    self.assertEqual(response.status, 201)
                    self.assertEqual(payload["status"], "CONFIRMED")
                    self.assertEqual(payload["id"], "ORD-000001")
                    self.assertEqual(payload["order_number"], "ORD-000001")
                with urlopen(base + "/v1/orders/ORD-000001") as response:
                    self.assertEqual(json.load(response)["id"], "ORD-000001")
                update = Request(base + "/v1/orders/ORD-000001", data=json.dumps(
                    {"status": "PROCESSING"}).encode(), headers={"Content-Type": "application/json"}, method="PATCH")
                with urlopen(update) as response:
                    self.assertEqual(json.load(response)["status"], "PROCESSING")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
                service.close()


if __name__ == "__main__":
    unittest.main()
