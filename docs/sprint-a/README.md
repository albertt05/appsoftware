# Sprint A — Design Brief and Checklist

## Group information

- **Group number/name:** Individual submission; no group number
- **Student:** Alberto Pérez Castiñeira — E260000004
- **Project repository:** OrderFlow — online shop order manager

This is an individual submission; no group members are being claimed.

## Short design brief

OrderFlow is a small order-management application for an online shop. A shopper or shop operator can browse a seeded product catalog, create an order, view past orders, and advance an order through fulfillment states. The system validates product availability, calculates an exact monetary total, simulates payment authorization, and records the order and inventory changes in SQLite. The payment integration is a local demonstration and does not process real payments or store card details.

The first delivery targets a single student team and a local demonstration environment. It provides a command-line interface and separates presentation, application use cases, domain rules, and infrastructure. The design favors clarity, testability, and a simple local setup over independent scaling. The codebase uses Python 3.11 or newer and SQLite, with no required runtime dependencies.

## Package structure (M1)

The repository uses a `src` layout and separates technical layers from domain contexts:

- `src/orderflow/presentation/` contains CLI and HTTP interfaces.
- `src/orderflow/application/` contains use-case orchestration and the composition root.
- `src/orderflow/domain/` contains shared value objects, contracts, and compatibility exports.
- `src/orderflow/contexts/catalog/` owns product and current-stock concepts.
- `src/orderflow/contexts/ordering/` owns order lifecycle concepts and the order aggregate.
- `src/orderflow/infrastructure/` contains SQLite, payment adapters, and event delivery.
- `tests/` contains automated checks; `docs/` contains design and architecture records.

This structure keeps business rules independent from the terminal, HTTP server, and database implementation. Presentation code calls application use cases; infrastructure implements the contracts the application needs.

## Deliberate SOLID refactor (M2)

### Before

The earlier `PlaceOrder.execute` flow combined input-line processing, product lookup and stock validation, item construction, payment authorization, persistence, and event publication. That gave one method several reasons to change and made the core workflow harder to read and test in focused pieces.

### After

`PlaceOrder.execute` now coordinates a short sequence of actions. `_normalize_lines` combines repeated product lines and rejects invalid quantities. `_build_items` looks up products, validates available stock, and creates order-item snapshots. The use case depends on the `ProductCatalog`, `OrderRepository`, `PaymentGateway`, and `EventPublisher` contracts rather than concrete SQLite or presentation classes. This applies Single Responsibility and Dependency Inversion: each operation has one focused purpose, and dependencies can be substituted in tests or by another adapter.

### Evidence

Radon measured the original `PlaceOrder.execute` at cyclomatic complexity 6 (grade B) and the refactored method at 2 (grade A). The measured method and extraction are in `src/orderflow/application/use_cases.py`; Sprint B's evaluation is recorded in `docs/quality-evaluation.md` and `reports/README.md`.

## Patterns applied (M3–M4)

### Creational and structural patterns

1. **Factory — `PaymentGatewayFactory`:** selects a configured payment implementation and wraps it with the resilience policy. Callers request a payment method without constructing provider details.
2. **Adapter — `ProviderPaymentAdapter` and `HttpPaymentGateway`:** translate provider-specific or HTTP response formats into the application's `PaymentGateway` contract and `PaymentAuthorization` value.

### Behavioral pattern

**Observer — `InProcessEventBus` and subscribers:** use cases publish `OrderStatusChanged` after persistence succeeds. Subscribers can react without putting audit or notification behavior inside the order aggregate. Delivery is in-process and not durable.

These patterns fit existing change boundaries: payment providers may vary, while order behavior and callers should remain stable; event subscribers may be added without changing the order lifecycle code.

## Architectural style and justification (M5)

OrderFlow uses a **layered modular monolith**. The presentation layer accepts user/API input, the application layer coordinates use cases, the domain layer enforces order rules, and the infrastructure layer provides SQLite, payment, and event implementations. Catalog and Ordering have separate package boundaries, but share one deployment and local database.

This style fits the project's small scope and single-team ownership. It keeps the system straightforward to run and debug while allowing the CLI or persistence adapter to change without moving business rules. The local transaction that stores a confirmed order and reserves inventory is also easy to keep consistent in one database. The trade-off is that layers and contexts cannot scale or fail independently. Microservices would add network and distributed-transaction complexity without a current need for separate deployment or scaling.

## Sprint A checklist

- [x] Repository scaffolded with a clear package structure (M1)
- [x] Deliberate SOLID refactor documented with before/after (M2)
- [x] Two creational/structural patterns applied: Factory and Adapter (M3)
- [x] Behavioral pattern applied: Observer (M4)
- [x] Architectural style chosen and justified (M5)
- [x] Individual submission and student ID recorded above
