# Quality Attribute Evaluation

## Scenario: Keep order-placement logic easy to change

- **Stimulus:** A developer adds duplicate-line normalization and payment selection to order placement.
- **Environment:** Local development; the existing `PlaceOrder` use case and automated tests are available.
- **Response:** Validate and normalize input, build snapshot items, authorize payment, save the order, then publish its event. Extract focused helpers so the orchestration method stays readable.
- **Response measure:** Radon cyclomatic complexity for `PlaceOrder.execute` decreases from 6 (grade B) before refactoring to 2 (grade A) after refactoring; automated tests confirm duplicate-line handling, rejection of invalid stock, declined payments, and status transitions.

## Evaluation and trade-off

The measured sensitivity point was the conditional and iteration logic in the original placement flow. `_normalize_lines` and `_build_items` now isolate those decisions, leaving `execute` as short orchestration. Helper methods add a small amount of indirection, but make each policy easier to test and modify. The order still calls payment synchronously: this favors immediate payment/stock consistency, while provider latency reduces availability. The retry cap and circuit breaker limit the duration and repeated load of failures.

## Reproduction

From the project root, run `python -m radon cc src/orderflow/application/use_cases.py -s`. Run tests with `python -m unittest discover -s tests -v` after setting `PYTHONPATH=src` in a shell where the package is not installed.
