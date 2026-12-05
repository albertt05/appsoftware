"""Catalog bounded-context model."""
from dataclasses import dataclass
from ...domain.value_objects import Money


@dataclass(frozen=True, slots=True)
class Product:
    id: int
    name: str
    unit_price: Money
    available_quantity: int
