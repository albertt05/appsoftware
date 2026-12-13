"""Small JSON API for a local classroom demonstration (stdlib only)."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

from ..application.composition import OrderFlowService
from ..contexts.ordering.models import Order, OrderStatus
from ..infrastructure.payments import PaymentGatewayFactory, TransientPaymentError, CircuitBreakerOpen

MAX_BODY_BYTES = 1_000_000


def order_json(order: Order) -> dict:
    return {
        "id": order.order_number,
        "order_number": order.order_number,
        "customer_id": order.customer_id,
        "status": order.status.value,
        "total": {"amount": str(order.total.amount), "currency": order.total.currency},
        "payment_reference": order.payment_reference,
        "created_at": order.created_at.isoformat(),
        "items": [{"product_id": item.product_id, "product_name": item.product_name,
                   "quantity": item.quantity, "unit_price": str(item.unit_price.amount),
                   "currency": item.unit_price.currency} for item in order.items],
    }


def create_handler(service: OrderFlowService):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: dict | list) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("Request body must be between 1 byte and 1 MB.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object.")
            return payload

        def do_GET(self):
            path = urlparse(self.path).path.rstrip("/") or "/"
            if path == "/health":
                return self._send(200, {"status": "ok"})
            if path == "/v1/products":
                return self._send(200, [{"id": p.id, "name": p.name, "price": str(p.unit_price.amount),
                                         "currency": p.unit_price.currency, "available_quantity": p.available_quantity}
                                        for p in service.products.list_all()])
            if path == "/v1/orders":
                return self._send(200, [order_json(o) for o in service.orders.list_all()])
            parts = path.split("/")
            if len(parts) == 4 and parts[:3] == ["", "v1", "orders"]:
                order = service.orders.get(parts[3])
                return self._send(200, order_json(order)) if order else self._send(404, {"error": "Order not found."})
            return self._send(404, {"error": "Route not found."})

        def do_POST(self):
            if urlparse(self.path).path != "/v1/orders":
                return self._send(404, {"error": "Route not found."})
            try:
                body = self._body()
                customer = body.get("customer_id", "")
                raw_items = body.get("items")
                if not isinstance(raw_items, list):
                    raise ValueError("items must be an array of {product_id, quantity} objects.")
                lines = [(int(line["product_id"]), int(line["quantity"])) for line in raw_items]
                method = str(body.get("payment_method", "card"))
                order = service.place_order.execute(customer, lines, gateway=PaymentGatewayFactory.create(method))
                return self._send(201, order_json(order))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
                return self._send(400, {"error": str(error)})
            except (TransientPaymentError, CircuitBreakerOpen) as error:
                return self._send(503, {"error": str(error)})

        def do_PATCH(self):
            parts = urlparse(self.path).path.rstrip("/").split("/")
            if len(parts) != 4 or parts[:3] != ["", "v1", "orders"]:
                return self._send(404, {"error": "Route not found."})
            try:
                body = self._body()
                order = service.update_order.execute(parts[3], OrderStatus(body["status"].upper()))
                return self._send(200, order_json(order))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
                return self._send(400, {"error": str(error)})

        def log_message(self, format, *args):
            print("[http] " + format % args)

    return Handler


def serve(project_root: Path, host: str = "127.0.0.1", port: int = 8000) -> None:
    service = OrderFlowService(project_root)
    server = HTTPServer((host, port), create_handler(service))
    print(f"OrderFlow API listening at http://{host}:{port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping OrderFlow API.")
    finally:
        server.server_close()
        service.close()


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    serve(root)


if __name__ == "__main__":
    main()
