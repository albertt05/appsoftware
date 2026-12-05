# Domain Context Map

OrderFlow is a small modular monolith with two bounded contexts:

## Catalog

The Catalog context owns the current product name, current price, and available stock. A `Product` is an entity identified by its integer ID. `Money` is an immutable value object containing a decimal amount and currency.

## Ordering

The Ordering context owns order lifecycle and order history. `Order` is the aggregate root; it controls payment recording and legal status transitions. `OrderItem` is an immutable line snapshot containing the product name and price at order time. The order does not depend on future Catalog price changes.

## Context relationship

The application layer reads a Catalog product to validate and construct item snapshots. The repository coordinates order persistence and stock reservation in one local SQLite transaction. This deliberate local transaction makes the order/stock invariant easy to explain and test. The payment provider is an external boundary represented by `PaymentGateway`; the adapter translates its response to Ordering's `PaymentAuthorization` value.
