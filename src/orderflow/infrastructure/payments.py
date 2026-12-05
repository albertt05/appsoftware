from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from decimal import Decimal
from enum import Enum
from threading import Lock
from uuid import uuid4

from ..contexts.ordering.models import PaymentAuthorization
from ..domain.ports import PaymentGateway
from ..domain.value_objects import Money


class TransientPaymentError(Exception):
    """A provider failure that may succeed if retried with the same idempotency key."""


class CircuitBreakerOpen(Exception):
    """The payment dependency is temporarily failing and calls are being rejected fast."""


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitBreaker:
    """Small, single-process circuit breaker for the payment-provider boundary."""
    def __init__(self, failure_threshold: int = 3, reset_seconds: float = 5.0, clock=time.monotonic):
        self.failure_threshold = failure_threshold
        self.reset_seconds = reset_seconds
        self.clock = clock
        self.state = CircuitState.CLOSED
        self.failures = 0
        self.opened_at = 0.0
        self._half_open_probe = False
        self._lock = Lock()

    def call(self, operation):
        with self._lock:
            if self.state is CircuitState.OPEN:
                if self.clock() - self.opened_at < self.reset_seconds:
                    raise CircuitBreakerOpen("Payment service circuit is open; retry later.")
                self.state = CircuitState.HALF_OPEN
            if self.state is CircuitState.HALF_OPEN:
                if self._half_open_probe:
                    raise CircuitBreakerOpen("Payment service recovery probe is already running.")
                self._half_open_probe = True

        try:
            result = operation()
        except Exception:
            with self._lock:
                self.failures += 1
                self._half_open_probe = False
                if self.state is CircuitState.HALF_OPEN or self.failures >= self.failure_threshold:
                    self.state = CircuitState.OPEN
                    self.opened_at = self.clock()
            raise
        else:
            with self._lock:
                self.failures = 0
                self.state = CircuitState.CLOSED
                self._half_open_probe = False
            return result


class ResilientPaymentGateway(PaymentGateway):
    """Retries only transient errors, then protects the provider with a circuit breaker."""
    def __init__(self, gateway: PaymentGateway, max_attempts: int = 3, base_delay: float = 0.05, sleep=time.sleep,
                 breaker: CircuitBreaker | None = None):
        self.gateway = gateway
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.sleep = sleep
        self.breaker = breaker or CircuitBreaker()

    def authorize(self, order_id: str, amount: Money) -> PaymentAuthorization:
        for attempt in range(self.max_attempts):
            try:
                return self.breaker.call(lambda: self.gateway.authorize(order_id, amount))
            except CircuitBreakerOpen:
                raise
            except TransientPaymentError:
                if attempt + 1 == self.max_attempts:
                    raise
                self.sleep(self.base_delay * (2 ** attempt))
        raise TransientPaymentError("Payment authorization attempts were exhausted.")


class MockProviderClient:
    """Local provider-shaped client. It never sends requests or handles card data."""
    def __init__(self, approved: bool = True, transient_failures: int = 0):
        self.approved = approved
        self.transient_failures = transient_failures

    def authorize_payment(self, order_reference: str, amount: Money, method: str) -> dict[str, str | bool]:
        if self.transient_failures:
            self.transient_failures -= 1
            raise TransientPaymentError("Simulated temporary payment-provider timeout.")
        approved = self.approved and amount.amount > Decimal("0")
        return {
            "success": approved,
            "transaction_code": f"SIM-{uuid4().hex[:10].upper()}",
            "detail": f"Simulated {method} authorization approved" if approved else f"Simulated {method} payment declined",
        }


class ProviderPaymentAdapter(PaymentGateway):
    """Adapter from the provider response shape to OrderFlow's payment contract."""
    def __init__(self, client: MockProviderClient, method: str):
        self.client = client
        self.method = method

    def authorize(self, order_id: str, amount: Money) -> PaymentAuthorization:
        response = self.client.authorize_payment(order_id, amount, self.method)
        return PaymentAuthorization(bool(response["success"]), str(response["transaction_code"]), str(response["detail"]))


class HttpPaymentGateway(PaymentGateway):
    """Example provider adapter with a finite timeout and an idempotency key."""
    def __init__(self, base_url: str, method: str, timeout_seconds: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.method = method
        self.timeout_seconds = timeout_seconds

    def authorize(self, order_id: str, amount: Money) -> PaymentAuthorization:
        body = json.dumps({"order_id": order_id, "amount": str(amount.amount), "currency": amount.currency,
                           "method": self.method}).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/v1/authorizations", data=body, method="POST",
            headers={"Content-Type": "application/json", "Idempotency-Key": order_id},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if error.code >= 500 or error.code == 429:
                raise TransientPaymentError(f"Payment provider returned HTTP {error.code}.") from error
            raise ValueError(f"Payment provider rejected the request (HTTP {error.code}).") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise TransientPaymentError("Payment provider could not be reached before timeout.") from error
        return PaymentAuthorization(bool(payload["approved"]), str(payload["reference"]), str(payload.get("message", "")))


class PaymentGatewayFactory:
    """Factory selects a provider adapter and always applies resilience policies."""
    METHODS = {"card", "wallet", "decline", "flaky"}

    @classmethod
    def create(cls, method: str) -> PaymentGateway:
        normalized = method.strip().lower()
        if normalized not in cls.METHODS:
            raise ValueError("Unsupported payment method. Choose card, wallet, decline, or flaky.")
        provider_url = os.getenv("ORDERFLOW_PAYMENT_URL")
        if provider_url:
            gateway: PaymentGateway = HttpPaymentGateway(provider_url, "card" if normalized in {"decline", "flaky"} else normalized)
        else:
            gateway = ProviderPaymentAdapter(
                MockProviderClient(approved=normalized != "decline", transient_failures=1 if normalized == "flaky" else 0),
                "card" if normalized in {"decline", "flaky"} else normalized,
            )
        return ResilientPaymentGateway(gateway)
