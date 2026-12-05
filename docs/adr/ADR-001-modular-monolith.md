# ADR-001: Keep OrderFlow as a Modular Monolith

- Status: Accepted
- Date: 2026-12-05

## Context

OrderFlow is a small classroom application operated by one student team and backed by one SQLite database. Catalog and Ordering have distinct responsibilities, but currently need one atomic local operation to reserve stock and persist an order.

## Decision

Keep one deployable process and enforce Catalog, Ordering, Application, Infrastructure, and Presentation boundaries through packages and ports. Expose a JSON API while retaining the CLI as another presentation adapter. Do not split the contexts into separately deployed services in this sprint.

## Consequences

The system is simple to run, debug, and test, and the order/stock transaction is local. Package boundaries allow later extraction if independent scaling or ownership becomes necessary. The contexts share a database/process and cannot scale or fail independently; the current single-process design is not intended for production traffic.
