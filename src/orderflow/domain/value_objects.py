"""Domain value objects shared by OrderFlow bounded contexts."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str = "USD"

    def __post_init__(self) -> None:
        normalized = self.amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if normalized < 0:
            raise ValueError("Money amount cannot be negative.")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError("Currency must be a three-letter code.")
        object.__setattr__(self, "amount", normalized)
        object.__setattr__(self, "currency", self.currency.upper())

    @classmethod
    def zero(cls, currency: str = "USD") -> "Money":
        return cls(Decimal("0.00"), currency)

    def multiply(self, quantity: int) -> "Money":
        if quantity < 0:
            raise ValueError("Quantity cannot be negative.")
        return Money(self.amount * quantity, self.currency)

    def __add__(self, other: object) -> "Money":
        if not isinstance(other, Money):
            return NotImplemented
        if self.currency != other.currency:
            raise ValueError("Cannot add amounts with different currencies.")
        return Money(self.amount + other.amount, self.currency)

    def __radd__(self, other: object) -> "Money":
        if other == 0:
            return self
        return self.__add__(other)

    def __str__(self) -> str:
        return f"{self.amount:.2f} {self.currency}"
