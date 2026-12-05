# ADR-002: Reserve Stock Atomically and Authorize Payment Synchronously

- Status: Accepted
- Date: 2026-12-05

## Context

Creating an order must not oversell stock, and a declined payment must not reserve inventory. A real payment provider can time out or return transient errors.

## Decision

Authorize payment synchronously through a `PaymentGateway` port before persisting the order. Persist a successful order and its inventory decrement in one SQLite `BEGIN IMMEDIATE` transaction. Declined orders are recorded without a stock decrement. Provider calls have a two-second HTTP timeout, an order-ID idempotency key, up to three retries for transient errors with exponential backoff, and a circuit breaker that rejects calls while the provider is failing.

## Consequences

Successful orders cannot be committed without reserving their stock, and retries reuse the order ID for idempotency. A slow/unavailable provider delays or prevents order completion, favoring consistency over availability. The classroom mock demonstrates retry behavior; a production payment integration would also need durable idempotency, reconciliation, and careful handling of a provider approval followed by a database failure.
