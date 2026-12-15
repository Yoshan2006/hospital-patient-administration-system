import json
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


ALLOWED_CHANNELS = {"ONLINE", "TELEPHONE", "OTHER_APPROVED"}
ALLOWED_FUNDING_SOURCES = {"HOSPITAL_FUNDED", "INSURER_FUNDED", "PATIENT_PAID"}


@dataclass
class AuditLogEntry:
    audit_id: str
    timestamp: str
    actor_id: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: str
    correlation_id: str
    details: dict = field(default_factory=dict)


class PrincipalFinanceWorkflow:
    def __init__(self, psp_base_url: str = "http://127.0.0.1:8089"):
        self.psp_base_url = psp_base_url.rstrip("/")
        self.audit_trail: list[AuditLogEntry] = []
        self.funding_records: dict[str, dict] = {}
        self.payment_transactions: dict[str, dict] = {}

    def _audit(
        self,
        actor_id: str,
        actor_role: str,
        action: str,
        entity_type: str,
        entity_id: str,
        correlation_id: str,
        details: dict | None = None,
    ):
        entry = AuditLogEntry(
            audit_id=f"AUD-{uuid.uuid4().hex[:10].upper()}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            correlation_id=correlation_id,
            details=details or {},
        )
        # Append-only: never overwrite or delete previous entries
        self.audit_trail.append(entry)

    def _call_psp_initiate_payment(self, payload: dict) -> dict:
        url = f"{self.psp_base_url}/psp/payments"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                return {"ok": True, "status_code": resp.status, "data": body}
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8") if e.fp else ""
            return {"ok": False, "status_code": e.code, "error": err_body or str(e)}
        except Exception as e:
            return {"ok": False, "status_code": None, "error": str(e)}

    def process_principal_clearance(self, request_data: dict) -> dict:
        """
        Sprint 03 Principal Pathway (FR 4.1 - FR 4.3):
        Funding check -> (if PATIENT_PAID) mock PSP payment -> financial clearance.
        """
        funding_id = request_data.get("funding_id") or f"FND-{uuid.uuid4().hex[:8].upper()}"
        patient_id = request_data["patient_id"]
        treatment_id = request_data.get("treatment_id")
        appointment_id = request_data.get("appointment_id")
        funding_source = request_data.get("funding_source")
        amount = float(request_data.get("amount", 0.0))
        currency = request_data.get("currency", "GBP")
        actor_id = request_data.get("actor_id", "FIN_OFFICER_01")
        actor_role = request_data.get("actor_role", "FINANCE_OFFICER")
        correlation_id = request_data.get("correlation_id") or f"CORR-{uuid.uuid4().hex[:10].upper()}"

        if funding_source not in ALLOWED_FUNDING_SOURCES:
            self._audit(
                actor_id,
                actor_role,
                "FUNDING_CHECK_REJECTED",
                "FundingRecord",
                funding_id,
                correlation_id,
                {"reason": f"Invalid funding_source: {funding_source}"},
            )
            return {
                "cleared": False,
                "funding_id": funding_id,
                "state": "PENDING_FINANCIAL_RESOLUTION",
                "reason": "Invalid or missing funding source",
            }

        self._audit(
            actor_id,
            actor_role,
            "FUNDING_CHECK_STARTED",
            "FundingRecord",
            funding_id,
            correlation_id,
            {"funding_source": funding_source, "amount": amount, "currency": currency},
        )

        # 1. Hospital-funded pathway (FR 4.1)
        if funding_source == "HOSPITAL_FUNDED":
            record = {
                "funding_id": funding_id,
                "patient_id": patient_id,
                "treatment_id": treatment_id,
                "appointment_id": appointment_id,
                "funding_source": "HOSPITAL_FUNDED",
                "state": "CLEARED_HOSPITAL",
                "cleared": True,
            }
            self.funding_records[funding_id] = record
            self._audit(
                actor_id,
                actor_role,
                "FINANCIAL_CLEARANCE_GRANTED",
                "FundingRecord",
                funding_id,
                correlation_id,
                {"clearance_type": "HOSPITAL_FUNDED", "psp_called": False},
            )
            return record

        # 2. Insurer-funded pathway (FR 4.1)
        if funding_source == "INSURER_FUNDED":
            insurer_name = request_data.get("insurer_name")
            auth_ref = request_data.get("authorisation_ref")
            approved_amount = request_data.get("approved_amount")

            if not insurer_name or not auth_ref or approved_amount is None or float(approved_amount) < amount:
                record = {
                    "funding_id": funding_id,
                    "patient_id": patient_id,
                    "funding_source": "INSURER_FUNDED",
                    "state": "PENDING_FINANCIAL_RESOLUTION",
                    "cleared": False,
                    "reason": "Missing insurer authorisation reference or insufficient approved amount",
                }
                self.funding_records[funding_id] = record
                self._audit(
                    actor_id,
                    actor_role,
                    "INSURER_CLEARANCE_HELD",
                    "FundingRecord",
                    funding_id,
                    correlation_id,
                    {"insurer_name": insurer_name, "authorisation_ref": auth_ref, "approved_amount": approved_amount},
                )
                return record

            record = {
                "funding_id": funding_id,
                "patient_id": patient_id,
                "treatment_id": treatment_id,
                "appointment_id": appointment_id,
                "funding_source": "INSURER_FUNDED",
                "insurer_name": insurer_name,
                "authorisation_ref": auth_ref,
                "approved_amount": float(approved_amount),
                "state": "CLEARED_INSURER",
                "cleared": True,
            }
            self.funding_records[funding_id] = record
            self._audit(
                actor_id,
                actor_role,
                "FINANCIAL_CLEARANCE_GRANTED",
                "FundingRecord",
                funding_id,
                correlation_id,
                {"clearance_type": "INSURER_FUNDED", "authorisation_ref": auth_ref, "psp_called": False},
            )
            return record

        # 3. Patient-paid pathway via Mock PSP (FR 4.2, FR 4.3)
        channel = request_data.get("channel")
        if channel not in ALLOWED_CHANNELS or amount <= 0:
            record = {
                "funding_id": funding_id,
                "patient_id": patient_id,
                "funding_source": "PATIENT_PAID",
                "state": "PENDING_FINANCIAL_RESOLUTION",
                "cleared": False,
                "reason": "Invalid payment channel or non-positive charge amount",
            }
            self.funding_records[funding_id] = record
            self._audit(
                actor_id,
                actor_role,
                "PAYMENT_VALIDATION_FAILED",
                "FundingRecord",
                funding_id,
                correlation_id,
                {"channel": channel, "amount": amount},
            )
            return record

        payment_id = request_data.get("payment_id") or f"PAY-{uuid.uuid4().hex[:8].upper()}"
        idempotency_key = request_data.get("idempotency_key") or f"IDEM-{uuid.uuid4().hex[:12].upper()}"

        # Persist payment intent locally with idempotency_key before calling PSP (no card PAN/CVV stored)
        self.payment_transactions[payment_id] = {
            "payment_id": payment_id,
            "funding_id": funding_id,
            "patient_id": patient_id,
            "amount": amount,
            "currency": currency,
            "channel": channel,
            "idempotency_key": idempotency_key,
            "status": "PAYMENT_REQUESTED",
            "psp_reference": None,
        }
        self._audit(
            actor_id,
            actor_role,
            "PSP_PAYMENT_INITIATED",
            "PaymentTransaction",
            payment_id,
            correlation_id,
            {"idempotency_key": idempotency_key, "channel": channel, "amount": amount, "currency": currency},
        )

        psp_result = self._call_psp_initiate_payment(
            {
                "paymentId": payment_id,
                "patientRef": patient_id,
                "amount": amount,
                "currency": currency,
                "channel": channel,
                "idempotencyKey": idempotency_key,
            }
        )

        if psp_result["ok"] and psp_result["data"].get("status") == "PAID":
            psp_ref = psp_result["data"]["pspReference"]
            self.payment_transactions[payment_id]["status"] = "PAYMENT_CONFIRMED"
            self.payment_transactions[payment_id]["psp_reference"] = psp_ref

            record = {
                "funding_id": funding_id,
                "payment_id": payment_id,
                "patient_id": patient_id,
                "treatment_id": treatment_id,
                "appointment_id": appointment_id,
                "funding_source": "PATIENT_PAID",
                "psp_reference": psp_ref,
                "idempotency_key": idempotency_key,
                "state": "CLEARED_PAID",
                "cleared": True,
            }
            self.funding_records[funding_id] = record
            self._audit(
                actor_id,
                actor_role,
                "FINANCIAL_CLEARANCE_GRANTED",
                "PaymentTransaction",
                payment_id,
                correlation_id,
                {"clearance_type": "PATIENT_PAID", "psp_reference": psp_ref, "idempotency_key": idempotency_key},
            )
            return record

        self.payment_transactions[payment_id]["status"] = "PAYMENT_FAILED"
        self._audit(
            actor_id,
            actor_role,
            "PSP_PAYMENT_FAILED",
            "PaymentTransaction",
            payment_id,
            correlation_id,
            {"idempotency_key": idempotency_key, "error": psp_result.get("error")},
        )
        return {
            "funding_id": funding_id,
            "payment_id": payment_id,
            "patient_id": patient_id,
            "funding_source": "PATIENT_PAID",
            "state": "PENDING_FINANCIAL_RESOLUTION",
            "cleared": False,
            "reason": "PSP payment did not complete",
        }
