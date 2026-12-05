# OrderFlow

OrderFlow is a small online shop order manager built for the Software Design and Architecture course. Sprint B adds explicit Catalog and Ordering contexts, a JSON HTTP API, payment resilience demonstrations, architecture decision records, a C4 diagram, a quality evaluation, and tests.

## Requirements

- Python 3.11 or newer
- Radon is optional and only used for complexity measurement

## Run the CLI

```powershell
python main.py
```

The local demo database is stored in `data/orderflow.db`. Demo payment methods are `card`, `wallet`, `decline`, and `flaky`; the last simulates one temporary provider failure and then recovers. No card details are requested or stored.

## Run the JSON API

```powershell
python api_main.py
```

The API listens on `http://127.0.0.1:8000`.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/v1/products
$body = @{ customer_id = "student-1"; items = @(@{ product_id = 1; quantity = 2 }); payment_method = "flaky" } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/orders -ContentType "application/json" -Body $body
Invoke-RestMethod http://127.0.0.1:8000/v1/orders
```

Order status can be advanced using `PATCH /v1/orders/{id}` with JSON such as `{"status":"PROCESSING"}`. The API intentionally uses the Python standard library and binds to localhost for a classroom demonstration.

## Tests and quality measurement

Run tests from PowerShell:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

Measure complexity (install the optional tool with `python -m pip install "radon>=6,<7"`):

```powershell
python -m radon cc src/orderflow/application/use_cases.py -s
```

The Sprint B report records `PlaceOrder.execute` moving from B (6) to A (2) after extracting line normalization and item construction. See `docs/quality-evaluation.md` for the scenario and measurement details.

## Architecture and report

- `docs/context-map.md`: Catalog and Ordering bounded contexts
- `docs/adr/`: architecture decisions and trade-offs
- `reports/README.md`: Sprint B report template with all questions answered
- `reports/figures/orderflow-c4.mmd`: C4 context/container diagram source

This is a modular monolith. The synchronous payment boundary uses a finite HTTP timeout, transient-only retries with exponential backoff, an idempotency key, and a circuit breaker. Confirmed order persistence and stock reservation share one SQLite transaction.
