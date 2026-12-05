# Sprint B Final Project Report — OrderFlow

> Replace the clearly marked student/team fields before submission. Keep all questions and headings in this report. The report and code should be committed to the course repository's `main` branch by the deadline.

## 1. Group members

**Group:** [ADD GROUP NUMBER/NAME]  
**Members and student IDs:** [ADD EACH MEMBER AND ID]

## 2. Third-party frameworks

The runtime uses Python 3.11+ standard-library modules only, including `sqlite3`, `http.server`, `urllib`, `json`, and `unittest`. Radon 6 is an optional development dependency used to measure cyclomatic complexity; it is not required to run the application. No web framework or payment SDK is used.

## 3. Package structure (100–200 words)

The `orderflow` package is divided into Presentation, Application, Domain, Infrastructure, and bounded-context packages. Presentation contains the interactive CLI and a standard-library JSON HTTP API. Both call the same application use cases through a composition root. Application contains `PlaceOrder` and `UpdateOrderStatus`, which orchestrate the domain and depend on protocols rather than concrete database or payment implementations. The Catalog context owns `Product`; the Ordering context owns the `Order` aggregate, item snapshots, lifecycle status, and payment authorization value. Domain ports describe catalog, order repository, event publishing, and payment gateway contracts. Infrastructure implements those contracts with SQLite, an in-process event bus, and payment adapters. `Money` is an immutable shared value object. This arrangement keeps UI, business decisions, and technical details separately replaceable while remaining one easy-to-run deployment.

## 4. SOLID practice before and after (150–300 words)

The application keeps the Single Responsibility Principle by separating input handling, use-case orchestration, domain invariants, database persistence, and provider adaptation. `PlaceOrder` coordinates the workflow; `Order` owns legal state transitions; `SqliteOrderRepository` owns persistence and inventory transaction behavior; `ProviderPaymentAdapter` translates provider responses. The Dependency Inversion Principle appears in the protocols in `domain/ports.py`: application use cases receive `ProductCatalog`, `OrderRepository`, `PaymentGateway`, and `EventPublisher` abstractions. The CLI and HTTP API depend on use cases instead of embedding business rules. The Open/Closed Principle is supported by adding a new payment adapter behind `PaymentGateway` without changing the order aggregate. The Interface Segregation Principle is reflected in the small focused protocols. Liskov substitution is demonstrated by the local mock and HTTP payment adapters returning the same authorization contract. In Sprint A the placement flow and UI were more tightly coupled and had more branching in one method. Sprint B moved line normalization and item construction into helpers and exposed composition through a shared service. Radon measured `PlaceOrder.execute` at B (6) before and A (2) after. Tests exercise use-case behavior independently from the HTTP presentation.

## 5. Creational/structural patterns (150–300 words)

The project uses a Factory in `PaymentGatewayFactory` to select a payment adapter from configuration and consistently wrap it in a resilience policy. `Order.create` is a named factory method that protects order construction rules: a customer and at least one item are required, and all line prices must use one currency. The Adapter pattern appears in `ProviderPaymentAdapter`, which converts a provider-shaped response into `PaymentAuthorization`. `HttpPaymentGateway` is another adapter at the external boundary, while the local mock has the same contract for safe classroom runs. Dependency injection through constructors is the primary composition mechanism: repositories, events, and gateways are passed into use cases. The Facade idea is used in `OrderFlowService`, which creates and exposes the components needed by either presentation adapter. These choices keep object creation and external formats out of domain code. No framework container is needed for this small application, so the patterns remain visible rather than hidden behind configuration.

## 6. Behavioral patterns (150–300 words)

The Strategy pattern is represented by interchangeable `PaymentGateway` implementations: the deterministic provider mock and HTTP adapter can be selected without changing `PlaceOrder`. The State pattern is represented by `OrderStatus` and the aggregate's explicit transition rules; invalid transitions raise a domain error. An Observer-style event flow is represented by `InProcessEventBus` and subscribers that receive `OrderStatusChanged` after a successful persistence operation. The application publishes the event only after writing the order, so observers are not told about an order that failed to save. `ResilientPaymentGateway` composes retry behavior around a gateway, and `CircuitBreaker` tracks CLOSED, OPEN, and HALF_OPEN states. Retries occur only for transient failures and are bounded. The HTTP adapter has a finite timeout and passes the stable order ID as an idempotency key. These patterns make behavior explicit and allow deterministic tests without contacting a real payment service.

## 7. Architectural style and quality attributes/trade-offs (200–300 words)

OrderFlow is a layered modular monolith. Presentation adapters (CLI and HTTP) call application use cases; use cases coordinate domain objects through ports; Infrastructure implements persistence, event, and provider boundaries. The Catalog and Ordering packages form separate bounded contexts while sharing a deployment and local SQLite database. This suits a small student project because it is simple to start, debug, and evaluate. Modularity supports changeability: a new presentation or payment adapter can be added without placing technical details in the aggregate. The SQLite transaction supports consistency: successful order persistence and stock decrement commit together, preventing overselling under the database's write lock. Payment authorization is synchronous, which allows the result to determine whether inventory is reserved, but it makes order creation sensitive to provider latency and availability. A two-second HTTP timeout, three-attempt transient retry with exponential backoff, and circuit breaker bound failure impact. API calls are local and serial in this classroom implementation; it is not designed for high concurrent throughput. Splitting into microservices would add network failure modes, distributed consistency, deployment, and monitoring work without a scale or ownership need. The architecture leaves ports and context boundaries in place if future requirements justify independent deployment. The key trade-off is immediate consistency and clarity over independent scaling and availability during payment outages.

## 8. Domain model, bounded contexts (150–300 words)

The Catalog context owns the current product entity, identified by product ID, plus its current price and available quantity. `Money` is a value object: equality is based on amount and currency and it cannot be mutated after construction. The Ordering context owns `Order`, the aggregate root that controls its items, total, payment reference, and status transitions. `OrderItem` is a value-like immutable snapshot with product ID, product name, quantity, and unit price captured at placement time. That snapshot means later catalog changes do not rewrite order history. `PaymentAuthorization` and `OrderStatusChanged` are immutable values crossing application boundaries. The application reads products from Catalog and translates them to item snapshots for Ordering. The repository coordinates order persistence and stock reservation in one local database transaction. This is a deliberate coupling at the persistence boundary; the business language and models remain separated into two contexts. The context map is in `docs/context-map.md`, and the C4 view is included in Question 14.

## 9. Service decomposition and if a monolith why no split (150–300 words)

The code is decomposed into Catalog and Ordering bounded contexts, shared application use cases, and independent presentation and infrastructure adapters. These are modules, not separately deployed services. The project does not split them into microservices because one small team and one local SQLite database do not require independent scaling, ownership, or deployment. More importantly, placing an order must coordinate stock reservation and order persistence atomically. Extracting Catalog or Ordering would turn that local transaction into a distributed consistency problem. Payment is already modeled as an external service boundary behind `PaymentGateway`; this allows the dependency to be mocked or replaced. The HTTP API provides a stable JSON contract to a client while the CLI remains useful for demonstrations. Synchronous calls are appropriate for the current low-volume flow because a shopper gets an immediate confirmed or declined result. An asynchronous event-driven workflow could improve availability and decouple provider latency later, but would require pending states, durable messages, reconciliation, and eventual consistency. The current decomposition provides internal modularity without paying that complexity cost prematurely.

## 10. API contract endpoint (100–200 words)

`POST /v1/orders` accepts JSON with `customer_id`, `items` (an array of `product_id` and positive `quantity`), and an optional `payment_method` (`card`, `wallet`, `decline`, or `flaky`). It returns HTTP 201 and a JSON order containing ID, customer, status, total with currency, payment reference, creation time, and item snapshots. Invalid input or unavailable stock returns HTTP 400 with an `error` message. Other endpoints are `GET /health`, `GET /v1/products`, `GET /v1/orders`, `GET /v1/orders/{id}`, and `PATCH /v1/orders/{id}` with `{"status":"PROCESSING"}` to perform a legal lifecycle transition. Unknown routes and orders return 404. Run with `python api_main.py` and use the examples in the root README.

## 11. Resilience where retry/timeout/circuit breaker applies (100–200 words)

Resilience applies only at the payment provider boundary. `HttpPaymentGateway` uses a two-second timeout and sends the order ID as an idempotency key. `ResilientPaymentGateway` retries transient network errors and provider HTTP 429/5xx responses up to three attempts, using exponential backoff; it does not retry permanent client rejections. `CircuitBreaker` opens after repeated failures, rejects calls during its cooldown, and allows a half-open recovery probe afterward. The local `flaky` payment mode simulates one transient failure and then succeeds, demonstrating retry without a live provider. Bulkheads are not implemented as separate pools because the local server is serial and the app has one external dependency; isolating more resources would not provide meaningful protection in this scope.

## 12. Consistency/availability trade-off (0–200 words)

For order creation, OrderFlow favors consistency. Payment is authorized synchronously, then the successful order and stock decrement are committed together in a local SQLite transaction. If payment is declined, stock is not reserved. If payment is unavailable after bounded retries, order creation fails instead of accepting an unpaid order. This reduces availability during a provider outage but avoids telling the shopper that an order is confirmed without a successful authorization. The HTTP timeout and circuit breaker limit waiting and repeated calls. A production design would need durable idempotency and reconciliation for the case where a provider approves but local persistence subsequently fails.

## 13. ADR

Two accepted ADRs record real decisions and their consequences: [ADR-001: Keep OrderFlow as a Modular Monolith](../docs/adr/ADR-001-modular-monolith.md) documents the deployment boundary trade-off; [ADR-002: Reserve Stock Atomically and Authorize Payment Synchronously](../docs/adr/ADR-002-order-consistency-and-payment.md) documents the consistency versus availability decision.

## 14. C4 diagram and explain (200–400 words)

The diagram shows the shopper/operator using either the CLI or JSON HTTP API. Both are presentation containers that call the same application layer. Application code coordinates the Catalog and Ordering contexts and invokes the payment port. Catalog and Ordering persist through SQLite; order and inventory writes use one local transaction. The payment provider is external and isolated behind an adapter that applies timeout, retry, and circuit-breaker behavior. The C4 source is also available in `figures/orderflow-c4.mmd`.

```mermaid
C4Context
    title OrderFlow - System Context
    Person(customer, "Shopper / Operator", "Places and tracks demo orders")
    System(orderflow, "OrderFlow", "Online shop order management")
    System_Ext(payment, "Payment Provider", "Authorizes a payment")
    Rel(customer, orderflow, "Uses CLI or JSON API")
    Rel(orderflow, payment, "Authorizes payment; timeout, retry, circuit breaker")

C4Container
    title OrderFlow - Container View
    Person(client, "Client", "CLI user or HTTP client")
    Container(cli, "CLI", "Python", "Interactive demo")
    Container(api, "HTTP API", "Python stdlib HTTPServer", "JSON endpoints")
    Container(app, "Application", "Python", "Use cases and ports")
    Container(catalog, "Catalog Context", "Python", "Products and stock")
    Container(ordering, "Ordering Context", "Python", "Order aggregate and lifecycle")
    ContainerDb(db, "OrderFlow Database", "SQLite", "Products, orders, order items")
    System_Ext(provider, "Payment Provider", "HTTP adapter or deterministic local mock")
    Rel(client, cli, "Runs")
    Rel(client, api, "HTTP/JSON")
    Rel(cli, app, "Calls use cases")
    Rel(api, app, "Calls use cases")
    Rel(app, catalog, "Reads product and stock")
    Rel(app, ordering, "Creates and transitions orders")
    Rel(catalog, db, "Reads products")
    Rel(ordering, db, "Atomically saves order and decrements stock")
    Rel(app, provider, "PaymentGateway port")
```

## 15. Quality attribute scenario evaluated (150–300 words)

The evaluated attribute is changeability. **Stimulus:** a developer adds duplicate-line normalization and payment selection to placement. **Environment:** local development with existing code and automated tests. **Response:** the use case validates and normalizes lines, constructs item snapshots, calls payment, saves the order, and publishes its event; input and item-building decisions are extracted into focused helpers. **Response measure:** Radon cyclomatic complexity of `PlaceOrder.execute` moved from B (6) to A (2), and tests cover duplicate lines, invalid quantity/stock, declined authorization, and legal status transitions. The sensitivity point was branching and iteration inside the orchestration method; separating those concerns reduced its measured complexity. The trade-off is one extra layer of helper calls, which is small compared with easier independent testing and modification. Synchronous payment remains a latency sensitivity point: bounded retries and a circuit breaker improve failure behavior, but do not make order creation available when payment remains down. Reproduce the measurement and tests with commands in `docs/quality-evaluation.md`.

## 16. Direct refactor result (100–200 words)

The measured evaluation led directly to refactoring `PlaceOrder.execute`. It previously mixed normalization, product lookup, validation, item construction, payment authorization, persistence, and event publication. The code now delegates quantity merging to `_normalize_lines` and product checks/item snapshot creation to `_build_items`. The orchestration method reads as a short sequence of steps. Radon changed from B (6) before to A (2) after for `execute`. The test suite checks that the extracted behavior remains intact, including exact totals and inventory reservation behavior. The database operation remains encapsulated in the repository because that is the consistency boundary rather than branching in the use case.

## 17. Struggles (200–400 words)

The main design challenge was deciding how to keep order creation and inventory consistent without overengineering a small course project. A microservice split would make Catalog and Ordering look independently scalable, but would remove the simple local transaction and require distributed coordination. We kept separate bounded-context packages while documenting the shared database boundary. Another challenge was payment failure behavior. Retrying every failure could repeat permanent declines or create duplicate charges, so retries are limited to transient errors and use the same order ID as an idempotency key. The circuit breaker also needs a recovery path, which is represented by a half-open probe. A local deterministic provider allows the failure path to be demonstrated without real credentials or payment details. A third challenge was preserving the report's measurable quality claim. We recorded a Radon baseline and refactored the exact method that was measured, then added tests for its surrounding behavior. During local setup, the editable package-install command hit a Windows setuptools/temp-path issue, so the tests can also run from the source tree by setting `PYTHONPATH=src`. Student team members should replace this paragraph with their own specific implementation and collaboration experiences before submission; do not claim work that was not performed by the group.

## 18. Contributions + AI usage (50–300 words)

**Student contributions:** [LIST EACH MEMBER, STUDENT ID, AND ACTUAL CODE/DOCUMENTATION/REVIEW CONTRIBUTIONS. Do not leave this placeholder in the submitted report.]  
**AI usage:** An AI coding assistant helped draft and implement portions of the Sprint B code, tests, architecture records, and report text. The student team must inspect the changes, run the project, verify the claims, and revise this disclosure to match course policy and the actual work they submit.

## 19. Extras (0–200 words)

The project includes a command-line interface, a local JSON API, deterministic `flaky` and `decline` payment demonstration modes, a context map, two ADRs, a C4 diagram source, and executable unit tests. No real card details are collected or stored.
