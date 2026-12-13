# OrderFlow

OrderFlow is a small online shop order manager built as a layered modular monolith for the Software Design and Architecture course. It demonstrates SOLID boundaries, Factory and Adapter creational/structural patterns, the Observer behavioral pattern, payment resilience, and an HTTP API. Runtime dependencies use the Python standard library; Radon is optional for complexity measurement.

## Requirements

- Python 3.11 or newer
- Optional: `python -m pip install "radon>=6,<7"` to reproduce the complexity measurement

## Run the CLI

From the project root:

```powershell
python main.py
```

The program creates `data/orderflow.db` on first run and seeds a sample catalog. List products, place an order, review orders, or update fulfillment status from the menu. For an approved payment choose `card` or `wallet`; choose `decline` to demonstrate a declined payment or `flaky` to demonstrate a temporary failure followed by a retry. Payment is simulated locally; no card details are requested or stored.

## Run the JSON API

In another terminal:

```powershell
python api_main.py
```

The API listens at `http://127.0.0.1:8000`. It provides `GET /health`, `GET /v1/products`, `GET /v1/orders`, `GET /v1/orders/{order_number}`, `POST /v1/orders`, and `PATCH /v1/orders/{order_number}`. Order responses use readable references such as `ORD-000001` for `id` and `order_number`; the database keeps its UUID as an internal identifier. You can use the readable number to retrieve or update an order. For example, create an order from PowerShell:

```powershell
$body = @{ customer_id = "student-1"; items = @(@{ product_id = 1; quantity = 2 }); payment_method = "flaky" } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/orders -ContentType "application/json" -Body $body
```

## Architecture

- `src/orderflow/presentation/`: CLI and HTTP API.
- `src/orderflow/application/`: use-case orchestration and composition root.
- `src/orderflow/domain/`: shared value objects and contracts.
- `src/orderflow/contexts/catalog/`: products and current stock.
- `src/orderflow/contexts/ordering/`: order aggregate, item snapshots, and lifecycle.
- `src/orderflow/infrastructure/`: SQLite, payment adapters, and in-process events.

The project is a layered modular monolith. Presentation calls application use cases; domain rules are kept independent of SQLite and UI details; infrastructure implements the application contracts. Catalog and Ordering have distinct package boundaries but share one deployment and database. Confirmed order persistence and inventory reservation use one SQLite transaction. The synchronous payment boundary has a finite timeout, transient-only retries with exponential backoff, an idempotency key, and a circuit breaker. The payment integration is a demonstration only and must not be used for real transactions.

## Tests and quality measurement

```powershell
python -m unittest discover -s tests -v
python -m radon cc src/orderflow/application/use_cases.py -s
```

The tests use Python's `unittest`. The measured `PlaceOrder.execute` complexity moved from B (6) before refactoring to A (2) after extracting line normalization and item construction.

## Course deliverables

- [Sprint A brief and checklist](docs/sprint-a/README.md)
- [Sprint B report](reports/README.md)
- [C4 diagram image](reports/figures/orderflow-c4.png) and [editable Graphviz source](reports/figures/orderflow-c4.dot)
- [Domain context map](docs/context-map.md)
- [Architecture Decision Records](docs/adr/)
- [Quality evaluation](docs/quality-evaluation.md)

The individual submission details are recorded in the Sprint A brief and Sprint B report. Review the report's AI-use disclosure and ensure it matches the course policy.
