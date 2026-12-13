# Project report: Software Design and Architecture

This report preserves the course questions and headings and provides an answer for each one. The Sprint B instructions require the code and report to be committed to `main` by the deadline.

For the architecture diagram, see the linked image under `reports/figures/`.

## Overall project checklist

- [x] Repository scaffolded, SOLID refactor documented, patterns applied (M1-M4, Sprint A)
- [x] Architectural style chosen and justified (M5)
- [x] Domain model and service decomposition documented (M6, M7)
- [x] Resilience patterns applied to at least one call (M8)
- [x] Architecture Decision Records written (M9)
- [x] Quality attribute evaluated and a refactor made in response (M10)
- [x] Report completed for Sprint B

## Group information

### Question 1: Group members

This is an individual project submission; group number: N/A. The student/member is Alberto Pérez Castiñeira, student ID E260000004.

### Question 2: Third-party frameworks

> Did you use any open-source frameworks or libraries not covered in the course? Which ones, and how did they help?
>
> Recommended length: 0-200 words.

The runtime uses Python 3.11+ standard-library modules only, including `sqlite3`, `http.server`, `urllib`, `json`, and `unittest`. Radon 6 is an optional development dependency used to measure cyclomatic complexity; it is not required to run the application. No web framework or payment SDK is used.

## Structure and design principles (Modules 1-2)

### Question 3: Package structure

> How is your codebase organized into packages/modules? What was the reasoning behind that structure?
>
> Recommended length: 100-200 words.

The `orderflow` package is divided into Presentation, Application, Domain, Infrastructure, and bounded-context packages. Presentation contains the interactive CLI and a standard-library JSON HTTP API. Both call the same application use cases through a composition root. Application contains `PlaceOrder` and `UpdateOrderStatus`, which orchestrate the domain and depend on protocols rather than concrete database or payment implementations. The Catalog context owns `Product`; the Ordering context owns the `Order` aggregate, item snapshots, lifecycle status, and payment authorization value. Domain ports describe catalog, order repository, event publishing, and payment gateway contracts. Infrastructure implements those contracts with SQLite, an in-process event bus, and payment adapters. `Money` is an immutable shared value object. This arrangement keeps UI, business decisions, and technical details separately replaceable while remaining one easy-to-run deployment.

### Question 4: SOLID in practice

> Describe one place where you deliberately applied a SOLID principle (or refactored toward one). Include a short before/after comparison.
>
> Recommended length: 150-300 words.

The application keeps the Single Responsibility Principle by separating input handling, use-case orchestration, domain invariants, database persistence, and provider adaptation. `PlaceOrder` coordinates the workflow; `Order` owns legal state transitions; `SqliteOrderRepository` owns persistence and inventory transaction behavior; `ProviderPaymentAdapter` translates provider responses. The Dependency Inversion Principle appears in the protocols in `domain/ports.py`: application use cases receive `ProductCatalog`, `OrderRepository`, `PaymentGateway`, and `EventPublisher` abstractions. The CLI and HTTP API depend on use cases instead of embedding business rules. The Open/Closed Principle is supported by adding a new payment adapter behind `PaymentGateway` without changing the order aggregate. The Interface Segregation Principle is reflected in the small focused protocols. Liskov substitution is demonstrated by the local mock and HTTP payment adapters returning the same authorization contract. In Sprint A the placement flow and UI were more tightly coupled and had more branching in one method. Sprint B moved line normalization and item construction into helpers and exposed composition through a shared service. Radon measured `PlaceOrder.execute` at B (6) before and A (2) after. Tests exercise use-case behavior independently from the HTTP presentation.

## Design patterns (Modules 3-4)

### Question 5: Creational or structural patterns

> Which creational or structural patterns did you use, and what problem did each one solve in your system? If you considered one and decided against it, say why.
>
> Recommended length: 150-300 words.

The project uses a Factory in `PaymentGatewayFactory` to select a payment adapter from configuration and consistently wrap it in a resilience policy. `Order.create` is a named factory method that protects order construction rules: a customer and at least one item are required, and all line prices must use one currency. The Adapter pattern appears in `ProviderPaymentAdapter`, which converts a provider-shaped response into `PaymentAuthorization`. `HttpPaymentGateway` is another adapter at the external boundary, while the local mock has the same contract for safe classroom runs. Dependency injection through constructors is the primary composition mechanism: repositories, events, and gateways are passed into use cases. The Facade idea is used in `OrderFlowService`, which creates and exposes the components needed by either presentation adapter. These choices keep object creation and external formats out of domain code. No framework container is needed for this small application, so the patterns remain visible rather than hidden behind configuration.

### Question 6: Behavioral patterns

> Which behavioral patterns did you use, and what problem did each one solve?
>
> Recommended length: 150-300 words.

The Strategy pattern is represented by interchangeable `PaymentGateway` implementations: the deterministic provider mock and HTTP adapter can be selected without changing `PlaceOrder`. The State pattern is represented by `OrderStatus` and the aggregate's explicit transition rules; invalid transitions raise a domain error. An Observer-style event flow is represented by `InProcessEventBus` and subscribers that receive `OrderStatusChanged` after a successful persistence operation. The application publishes the event only after writing the order, so observers are not told about an order that failed to save. `ResilientPaymentGateway` composes retry behavior around a gateway, and `CircuitBreaker` tracks CLOSED, OPEN, and HALF_OPEN states. Retries occur only for transient failures and are bounded. The HTTP adapter has a finite timeout and passes the stable order ID as an idempotency key. These patterns make behavior explicit and allow deterministic tests without contacting a real payment service.

The retry wrapper and breaker are composed around a selected strategy, so these policies do not need to be duplicated in the order use case.

## Architectural style (Module 5)

### Question 7: Architectural style

> Which architectural style did you choose (layered, event-driven, microservices, or another)? What quality attributes drove that choice, and what did you give up to get them?
>
> Recommended length: 200-300 words.

OrderFlow is a layered modular monolith. Presentation adapters (CLI and HTTP) call application use cases; use cases coordinate domain objects through ports; Infrastructure implements persistence, event, and provider boundaries. The Catalog and Ordering packages form separate bounded contexts while sharing a deployment and local SQLite database. This suits a small student project because it is simple to start, debug, and evaluate. Modularity supports changeability: a new presentation or payment adapter can be added without placing technical details in the aggregate. The SQLite transaction supports consistency: successful order persistence and stock decrement commit together, preventing overselling under the database's write lock. Payment authorization is synchronous, which allows the result to determine whether inventory is reserved, but it makes order creation sensitive to provider latency and availability. A two-second HTTP timeout, three-attempt transient retry with exponential backoff, and circuit breaker bound failure impact. API calls are local and serial in this classroom implementation; it is not designed for high concurrent throughput. Splitting into microservices would add network failure modes, distributed consistency, deployment, and monitoring work without a scale or ownership need. The architecture leaves ports and context boundaries in place if future requirements justify independent deployment. The key trade-off is immediate consistency and clarity over independent scaling and availability during payment outages.

## Domain-driven design (Module 6)

### Question 8: Domain model

> Describe your domain model. Did you identify more than one bounded context? If yes, what is the boundary between them?
>
> Recommended length: 150-300 words.

The Catalog context owns the current product entity, identified by product ID, plus its current price and available quantity. `Money` is a value object: equality is based on amount and currency and it cannot be mutated after construction. The Ordering context owns `Order`, the aggregate root that controls its items, total, payment reference, and status transitions. `OrderItem` is a value-like immutable snapshot with product ID, product name, quantity, and unit price captured at placement time. That snapshot means later catalog changes do not rewrite order history. `PaymentAuthorization` and `OrderStatusChanged` are immutable values crossing application boundaries. The application reads products from Catalog and translates them to item snapshots for Ordering. The repository coordinates order persistence and stock reservation in one local database transaction. This is a deliberate coupling at the persistence boundary; the business language and models remain separated into two contexts. The context map is in `docs/context-map.md`, and the C4 view is included in Question 14.

## Microservices (Module 7)

### Question 9: Service decomposition

> Is your system one service or several? If several, how did you decide the boundaries? If one, explain why splitting it further would not have helped.
>
> Recommended length: 150-300 words.

The code is decomposed into Catalog and Ordering bounded contexts, shared application use cases, and independent presentation and infrastructure adapters. These are modules, not separately deployed services. The project does not split them into microservices because one small team and one local SQLite database do not require independent scaling, ownership, or deployment. More importantly, placing an order must coordinate stock reservation and order persistence atomically. Extracting Catalog or Ordering would turn that local transaction into a distributed consistency problem. Payment is already modeled as an external service boundary behind `PaymentGateway`; this allows the dependency to be mocked or replaced. The HTTP API provides a stable JSON contract to a client while the CLI remains useful for demonstrations. Synchronous calls are appropriate for the current low-volume flow because a shopper gets an immediate confirmed or declined result. An asynchronous event-driven workflow could improve availability and decouple provider latency later, but would require pending states, durable messages, reconciliation, and eventual consistency. The current decomposition provides internal modularity without paying that complexity cost prematurely.

### Question 10: API design

> How do your services (or your service and its clients) communicate? Describe the API contract for at least one endpoint.
>
> Recommended length: 100-200 words.

`POST /v1/orders` accepts JSON with `customer_id`, `items` (an array of `product_id` and positive `quantity`), and an optional `payment_method` (`card`, `wallet`, `decline`, or `flaky`). It returns HTTP 201 and a JSON order containing a readable `id` and `order_number` such as `ORD-000001`, customer, status, total with currency, payment reference, creation time, and item snapshots. The database retains a UUID as the internal primary key; clients can use the short order number in `GET /v1/orders/{order_number}` and `PATCH /v1/orders/{order_number}`. The other endpoints are `GET /health`, `GET /v1/products`, and `GET /v1/orders`. Invalid input or unavailable stock returns HTTP 400 with an `error` message; unknown routes and orders return 404. Run with `python api_main.py` and use the examples in the root README.

## Distributed systems and resilience (Module 8)

### Question 11: Resilience patterns

> Where did you apply a retry, timeout, or circuit breaker? What failure was it protecting against?
>
> Recommended length: 100-200 words.

Resilience applies only at the payment provider boundary. `HttpPaymentGateway` uses a two-second timeout and sends the order ID as an idempotency key. `ResilientPaymentGateway` retries transient network errors and provider HTTP 429/5xx responses up to three attempts, using exponential backoff; it does not retry permanent client rejections. `CircuitBreaker` opens after repeated failures, rejects calls during its cooldown, and allows a half-open recovery probe afterward. The local `flaky` payment mode simulates one transient failure and then succeeds, demonstrating retry without a live provider. Bulkheads are not implemented as separate pools because the local server is serial and the app has one external dependency; isolating more resources would not provide meaningful protection in this scope.

### Question 12: Consistency trade-offs

> Did any part of your system have to choose between consistency and availability? How did you resolve it?
>
> Recommended length: 0-200 words. Skip if not applicable.

For order creation, OrderFlow favors consistency. Payment is authorized synchronously, then the successful order and stock decrement are committed together in a local SQLite transaction. If payment is declined, stock is not reserved. If payment is unavailable after bounded retries, order creation fails instead of accepting an unpaid order. This reduces availability during a provider outage but avoids telling the shopper that an order is confirmed without a successful authorization. The HTTP timeout and circuit breaker limit waiting and repeated calls. A production design would need durable idempotency and reconciliation for the case where a provider approves but local persistence subsequently fails.

## Architecture documentation (Module 9)

### Question 13: Architecture Decision Records

> Include at least one Architecture Decision Record (context, decision, consequences) for a real trade-off your group made.

Two accepted ADRs record real decisions and their consequences: [ADR-001: Keep OrderFlow as a Modular Monolith](../docs/adr/ADR-001-modular-monolith.md) documents the deployment boundary trade-off; [ADR-002: Reserve Stock Atomically and Authorize Payment Synchronously](../docs/adr/ADR-002-order-consistency-and-payment.md) documents the consistency versus availability decision.

### Question 14: Architecture diagram

> Include a C4-style (or equivalent) diagram of your overall system architecture and explain the steps in it.
>
> Recommended length: 200-400 words + diagram.

![OrderFlow C4 context and container diagram](figures/orderflow-c4.png)

The diagram shows a shopper or operator using one of two interfaces: the interactive CLI or the JSON HTTP API. Both interfaces call the same application use cases, so order validation and lifecycle rules do not depend on which client is used. The application layer coordinates the Catalog and Ordering bounded contexts through their contracts. Catalog provides current product details and stock; Ordering creates the order aggregate and stores a price/name snapshot for each item. The database is one SQLite database shared by these modules. When a payment is approved, the order record and inventory decrement are written in one local transaction. A declined payment is recorded without reserving stock.

Payment is shown outside the application boundary because authorization is a provider responsibility. The `PaymentGateway` port separates this dependency from order logic. A local deterministic mock is used for classroom demonstrations; an HTTP adapter can call a configured provider endpoint. The payment wrapper sets a finite timeout, retries transient failures with an idempotency key, and uses a circuit breaker to reject requests temporarily when failures persist. These controls reduce the impact of a failing provider but do not make the system available when payment remains down. The diagram describes logical components in a single deployable modular monolith, not independently deployed microservices. The editable diagram source is in `reports/figures/orderflow-c4.dot`.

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

## Quality evaluation and refactoring (Module 10)

### Question 15: Quality attribute scenario

> State one quality attribute scenario you evaluated your design against (for example: "the system should handle a 10x traffic spike without manual intervention"). What did the evaluation find?
>
> Recommended length: 150-300 words.

The evaluated attribute is changeability. **Stimulus:** a developer adds duplicate-line normalization and payment selection to placement. **Environment:** local development with existing code and automated tests. **Response:** the use case validates and normalizes lines, constructs item snapshots, calls payment, saves the order, and publishes its event; input and item-building decisions are extracted into focused helpers. **Response measure:** Radon cyclomatic complexity of `PlaceOrder.execute` moved from B (6) to A (2), and tests cover duplicate lines, invalid quantity/stock, declined authorization, and legal status transitions. The sensitivity point was branching and iteration inside the orchestration method; separating those concerns reduced its measured complexity. The trade-off is one extra layer of helper calls, which is small compared with easier independent testing and modification. Synchronous payment remains a latency sensitivity point: bounded retries and a circuit breaker improve failure behavior, but do not make order creation available when payment remains down. Reproduce the measurement and tests with commands in `docs/quality-evaluation.md`.

### Question 16: Refactor driven by the evaluation

> Describe a refactor you made as a direct result of that evaluation.
>
> Recommended length: 100-200 words.

The measured evaluation led directly to refactoring `PlaceOrder.execute`. It previously mixed normalization, product lookup, validation, item construction, payment authorization, persistence, and event publication. The code now delegates quantity merging to `_normalize_lines` and product checks/item snapshot creation to `_build_items`. The orchestration method reads as a short sequence of steps. Radon changed from B (6) before to A (2) after for `execute`. The test suite checks that the extracted behavior remains intact, including exact totals and inventory reservation behavior. The database operation remains encapsulated in the repository because that is the consistency boundary rather than branching in the use case.

## Overall discussion

### Question 17: Struggles

> What were the biggest struggles in the project, and how did you address them?
>
> Recommended length: 200-400 words.

The main design challenge I addressed was keeping order creation and inventory consistent without overengineering a small course project. A microservice split could make Catalog and Ordering scale independently, but it would remove the simple local transaction and require distributed coordination. I kept separate bounded-context packages while documenting the shared database boundary. Another challenge was payment failure behavior. Retrying every failure could repeat permanent declines or create duplicate charges, so the implementation retries only transient errors and reuses the same order ID as an idempotency key. The circuit breaker also needs a recovery path, represented by a half-open probe. A local deterministic provider demonstrates failure handling without real credentials or payment details. I also needed measurable evidence for the quality claim: I recorded a Radon baseline, refactored the measured method, and added tests for its surrounding behavior. During setup, an editable package-install command hit a Windows setuptools/temp-path issue; the tests can also run from the source tree by setting `PYTHONPATH=src`. Documenting this boundary gave me a concrete way to explain the consistency and availability trade-off during final review. This is an individual submission developed with AI assistance, so I will review and explain the implementation and revise this account if any detail does not match my actual experience.

### Question 18: Contributions and AI tool usage

> State each team member's individual contributions. Additionally, state if/how you used generative AI tools (ChatGPT, Copilot, etc.) in the project.
>
> Recommended length: 50-300 words.

Alberto Pérez Castiñeira (E260000004) chose the online order manager project, directed the requested Sprint A/B scope, ran the local application, and reviewed the generated implementation and report. An AI coding assistant was used to draft and implement significant portions of the code, tests, architecture records, and report text. Alberto should review and be prepared to explain every submitted part and ensure this disclosure follows the instructor's AI-use policy.

### Question 19: Extras

> Did you implement anything not covered by the questions above? What, and why?
>
> Recommended length: 0-200 words.

The project includes a command-line interface, a local JSON API, deterministic `flaky` and `decline` payment demonstration modes, a context map, two ADRs, a C4 diagram source, and executable unit tests. No real card details are collected or stored.
