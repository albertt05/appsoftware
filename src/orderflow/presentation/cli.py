from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from orderflow.application.use_cases import PlaceOrder, UpdateOrderStatus
from orderflow.domain.models import OrderStatus
from orderflow.infrastructure.events import AuditLogObserver, InProcessEventBus
from orderflow.infrastructure.payments import PaymentGatewayFactory
from orderflow.infrastructure.sqlite_repository import SqliteOrderRepository, SqliteProductCatalog, open_database


def money(value) -> str:
    return f"{value.currency} {value.amount:.2f}"


def show_products(catalog: SqliteProductCatalog) -> None:
    print("\nPRODUCT CATALOG")
    for product in catalog.list_all():
        print(f"{product.id}. {product.name} | {money(product.unit_price)} | stock: {product.available_quantity}")


def show_orders(repository: SqliteOrderRepository) -> None:
    orders = repository.list_all()
    if not orders:
        print("\nNo orders have been placed yet.")
        return
    print("\nORDERS")
    for order in orders:
        print(f"{order.order_number} | customer: {order.customer_id} | {order.status.value} | {money(order.total)}")
        for item in order.items:
            print(f"  - {item.quantity} x {item.product_name} @ {money(item.unit_price)}")


def read_order_lines(raw: str) -> list[tuple[int, int]]:
    lines = []
    for part in raw.split(","):
        product_id, quantity = part.strip().split(":", maxsplit=1)
        lines.append((int(product_id), int(quantity)))
    return lines


def main() -> None:
    connection = open_database(PROJECT_ROOT)
    catalog = SqliteProductCatalog(connection)
    orders = SqliteOrderRepository(connection)
    bus = InProcessEventBus()
    bus.subscribe(AuditLogObserver())
    placer = PlaceOrder(catalog, orders, PaymentGatewayFactory.create("card"), bus)
    updater = UpdateOrderStatus(orders, bus)

    print("OrderFlow - Online Shop Order Manager")
    while True:
        print("\n1. List products\n2. Place an order\n3. List orders\n4. Update order status\n0. Exit")
        choice = input("Select an option: ").strip()
        try:
            if choice == "1":
                show_products(catalog)
            elif choice == "2":
                show_products(catalog)
                customer = input("Customer ID (demo name is fine): ").strip()
                lines = read_order_lines(input("Items as product_id:quantity (example 1:2,2:1): "))
                method = input("Payment method [card/wallet/decline/flaky demo]: ").strip().lower()
                order = placer.execute(customer, lines, gateway=PaymentGatewayFactory.create(method))
                print(f"Order {order.order_number} is {order.status.value}. Total: {money(order.total)}")
                print("Payment is simulated. No card details were requested or stored.")
                if method == "flaky":
                    print("The simulated provider failed once; the retry policy recovered.")
            elif choice == "3":
                show_orders(orders)
            elif choice == "4":
                order_id = input("Order number (example ORD-000001): ").strip().upper()
                print("Allowed targets: PROCESSING, SHIPPED, CANCELLED")
                target = OrderStatus(input("New status: ").strip().upper())
                order = updater.execute(order_id, target)
                print(f"Order {order.order_number} is now {order.status.value}.")
            elif choice == "0":
                break
            else:
                print("Choose one of the listed options.")
        except ValueError as error:
            print(f"Could not complete that action: {error}")
    connection.close()
    print("Goodbye.")

