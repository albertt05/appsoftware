from __future__ import annotations

import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from ..contexts.catalog.models import Product
from ..contexts.ordering.models import Order, OrderItem, OrderStatus
from ..domain.value_objects import Money


class SqliteProductCatalog:
    """Catalog context repository. Price is current catalog value, distinct from order snapshots."""
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, unit_price TEXT NOT NULL,
                stock INTEGER NOT NULL CHECK (stock >= 0)
            )
        """)
        self.connection.commit()
        self._seed_products()

    def _seed_products(self) -> None:
        count = self.connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            self.connection.executemany(
                "INSERT INTO products(id, name, unit_price, stock) VALUES (?, ?, ?, ?)",
                [(1, "Canvas Backpack", "39.90", 12), (2, "Insulated Bottle", "18.50", 20), (3, "Desk Lamp", "27.00", 8)],
            )
            self.connection.commit()

    def get(self, product_id: int) -> Product | None:
        row = self.connection.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return self._product(row) if row else None

    def list_all(self) -> list[Product]:
        return [self._product(row) for row in self.connection.execute("SELECT * FROM products ORDER BY id")]

    @staticmethod
    def _product(row: sqlite3.Row) -> Product:
        return Product(row["id"], row["name"], Money(Decimal(row["unit_price"])), row["stock"])


class SqliteOrderRepository:
    """Ordering context repository. Order items keep an immutable price/name snapshot."""
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, status TEXT NOT NULL,
                total TEXT NOT NULL, created_at TEXT NOT NULL, payment_reference TEXT NOT NULL,
                order_number TEXT
            );
            CREATE TABLE IF NOT EXISTS order_items (
                order_id TEXT NOT NULL REFERENCES orders(id), product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
                unit_price TEXT NOT NULL
            );
        """)
        order_columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(orders)")}
        if "order_number" not in order_columns:
            self.connection.execute("ALTER TABLE orders ADD COLUMN order_number TEXT")
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS order_number_sequence (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                next_value INTEGER NOT NULL CHECK (next_value > 0)
            )
        """)
        self._migrate_order_numbers()
        self.connection.commit()

    def _migrate_order_numbers(self) -> None:
        """Backfill readable numbers for existing UUID-only orders and preserve the sequence."""
        rows = self.connection.execute(
            "SELECT id, order_number FROM orders ORDER BY created_at, id"
        ).fetchall()
        highest = 0
        for row in rows:
            value = row["order_number"]
            if value and value.startswith("ORD-") and value[4:].isdigit():
                highest = max(highest, int(value[4:]))
        for row in rows:
            if not row["order_number"]:
                highest += 1
                self.connection.execute(
                    "UPDATE orders SET order_number = ? WHERE id = ?",
                    (self._format_order_number(highest), row["id"]),
                )
        self.connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_orders_order_number ON orders(order_number)"
        )
        self.connection.execute(
            "INSERT OR IGNORE INTO order_number_sequence(singleton, next_value) VALUES (1, 1)"
        )
        sequence = self.connection.execute(
            "SELECT next_value FROM order_number_sequence WHERE singleton = 1"
        ).fetchone()["next_value"]
        if sequence <= highest:
            self.connection.execute(
                "UPDATE order_number_sequence SET next_value = ? WHERE singleton = 1",
                (highest + 1,),
            )

    @staticmethod
    def _format_order_number(value: int) -> str:
        return f"ORD-{value:06d}"

    def next_order_number(self) -> str:
        """Allocate a unique, sequential display number in a short SQLite transaction."""
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            row = self.connection.execute(
                "SELECT next_value FROM order_number_sequence WHERE singleton = 1"
            ).fetchone()
            value = row["next_value"]
            self.connection.execute(
                "UPDATE order_number_sequence SET next_value = ? WHERE singleton = 1",
                (value + 1,),
            )
            self.connection.commit()
            return self._format_order_number(value)
        except Exception:
            self.connection.rollback()
            raise

    def save_with_inventory(self, order: Order, reserve_inventory: bool) -> None:
        """Coordinate order + stock writes in one local ACID transaction."""
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            if reserve_inventory:
                for item in order.items:
                    result = self.connection.execute(
                        "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                        (item.quantity, item.product_id, item.quantity),
                    )
                    if result.rowcount != 1:
                        raise ValueError(f"Stock changed while placing the order for {item.product_name}; please retry.")
            self.connection.execute(
                "INSERT INTO orders(id, customer_id, status, total, created_at, payment_reference, order_number) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (order.id, order.customer_id, order.status.value, str(order.total.amount), order.created_at.isoformat(), order.payment_reference, order.order_number),
            )
            self.connection.executemany(
                "INSERT INTO order_items(order_id, product_id, product_name, quantity, unit_price) VALUES (?, ?, ?, ?, ?)",
                [(order.id, item.product_id, item.product_name, item.quantity, str(item.unit_price.amount)) for item in order.items],
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def get(self, order_id: str) -> Order | None:
        row = self.connection.execute(
            "SELECT * FROM orders WHERE id = ? OR order_number = ?", (order_id, order_id)
        ).fetchone()
        return self._order_from_row(row) if row else None

    def list_all(self) -> list[Order]:
        rows = self.connection.execute("SELECT * FROM orders ORDER BY created_at DESC").fetchall()
        return [self._order_from_row(row) for row in rows]

    def update_status(self, order: Order) -> None:
        result = self.connection.execute("UPDATE orders SET status = ? WHERE id = ?", (order.status.value, order.id))
        if result.rowcount != 1:
            raise ValueError(f"Order {order.id} was not found.")
        self.connection.commit()

    def _order_from_row(self, row: sqlite3.Row) -> Order:
        items = [OrderItem(item["product_id"], item["product_name"], item["quantity"], Money(Decimal(item["unit_price"])))
                 for item in self.connection.execute("SELECT * FROM order_items WHERE order_id = ?", (row["id"],))]
        return Order(row["id"], row["customer_id"], items, OrderStatus(row["status"]),
                     datetime.fromisoformat(row["created_at"]), row["payment_reference"], row["order_number"])


def open_database(project_root: Path) -> sqlite3.Connection:
    data_path = project_root / "data" / "orderflow.db"
    data_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(data_path, check_same_thread=False)
