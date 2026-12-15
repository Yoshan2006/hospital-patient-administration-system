import json
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class MockPSPStore:
    def __init__(self):
        # Keyed by idempotency_key to prevent duplicate charges on retry
        self.transactions_by_key = {}

    def initiate_payment(self, payload: dict) -> tuple[int, dict]:
        required = ["paymentId", "patientRef", "amount", "currency", "channel", "idempotencyKey"]
        missing = [k for k in required if not payload.get(k)]
        if missing:
            return 400, {"error": f"Missing required fields: {', '.join(missing)}"}

        # Never accept or store raw card PAN or CVV
        for forbidden in ["cardNumber", "pan", "cvv", "cvc", "expiry"]:
            if forbidden in payload:
                return 400, {"error": f"Forbidden sensitive field '{forbidden}' rejected by data minimisation rule"}

        idem_key = payload["idempotencyKey"]
        if idem_key in self.transactions_by_key:
            existing = self.transactions_by_key[idem_key]
            return 200, {
                "pspReference": existing["pspReference"],
                "status": existing["status"],
                "timestamp": existing["timestamp"],
                "idempotentReplay": True,
            }

        amount = payload["amount"]
        if not isinstance(amount, (int, float)) or amount <= 0:
            return 400, {"error": "Amount must be a positive number"}

        psp_ref = f"PSP-{uuid.uuid4().hex[:10].upper()}"
        ts = datetime.now(timezone.utc).isoformat()
        record = {
            "pspReference": psp_ref,
            "paymentId": payload["paymentId"],
            "patientRef": payload["patientRef"],
            "amount": amount,
            "currency": payload["currency"],
            "channel": payload["channel"],
            "idempotencyKey": idem_key,
            "status": "PAID",
            "timestamp": ts,
        }
        self.transactions_by_key[idem_key] = record
        return 201, {
            "pspReference": psp_ref,
            "verifiedStatus": "PAID",
            "status": "PAID",
            "timestamp": ts,
            "idempotentReplay": False,
        }

    def get_status(self, idem_key: str | None, psp_ref: str | None) -> tuple[int, dict]:
        if idem_key and idem_key in self.transactions_by_key:
            rec = self.transactions_by_key[idem_key]
            return 200, {
                "pspReference": rec["pspReference"],
                "verifiedStatus": rec["status"],
                "amount": rec["amount"],
                "timestamp": rec["timestamp"],
            }
        if psp_ref:
            for rec in self.transactions_by_key.values():
                if rec["pspReference"] == psp_ref:
                    return 200, {
                        "pspReference": rec["pspReference"],
                        "verifiedStatus": rec["status"],
                        "amount": rec["amount"],
                        "timestamp": rec["timestamp"],
                    }
        return 404, {"error": "Transaction not found", "verifiedStatus": "NOT_FOUND"}


def make_handler(store: MockPSPStore):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, data: dict):
            body = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path != "/psp/payments":
                self._send_json(404, {"error": "Not found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON"})
                return
            code, resp = store.initiate_payment(payload)
            self._send_json(code, resp)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path != "/psp/payments/status":
                self._send_json(404, {"error": "Not found"})
                return
            qs = parse_qs(parsed.query)
            idem_key = qs.get("idempotencyKey", [None])[0]
            psp_ref = qs.get("pspReference", [None])[0]
            code, resp = store.get_status(idem_key, psp_ref)
            self._send_json(code, resp)

        def log_message(self, format, *args):
            return  # Keep terminal output clean

    return Handler


def start_server(host: str = "127.0.0.1", port: int = 8089) -> tuple[ThreadingHTTPServer, MockPSPStore]:
    store = MockPSPStore()
    server = ThreadingHTTPServer((host, port), make_handler(store))
    return server, store


if __name__ == "__main__":
    srv, _ = start_server("127.0.0.1", 8089)
    print("Mock PSP server listening on http://127.0.0.1:8089")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()
