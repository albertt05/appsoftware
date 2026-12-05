"""Composition root shared by the CLI and HTTP presentation layers."""
from pathlib import Path

from ..infrastructure.events import InProcessEventBus
from ..infrastructure.payments import PaymentGatewayFactory
from ..infrastructure.sqlite_repository import SqliteOrderRepository, SqliteProductCatalog, open_database
from .use_cases import PlaceOrder, UpdateOrderStatus


class OrderFlowService:
    def __init__(self, project_root: Path):
        self.connection = open_database(project_root)
        self.products = SqliteProductCatalog(self.connection)
        self.orders = SqliteOrderRepository(self.connection)
        self.events = InProcessEventBus()
        self.place_order = PlaceOrder(self.products, self.orders, PaymentGatewayFactory.create("card"), self.events)
        self.update_order = UpdateOrderStatus(self.orders, self.events)

    def close(self) -> None:
        self.connection.close()
