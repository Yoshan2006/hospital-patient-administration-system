import threading
import unittest

from finance_workflow import PrincipalFinanceWorkflow
from mock_psp import start_server


class TestSprint03PrincipalPathway(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.store = start_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_hospital_funded_clearance(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-001",
                "treatment_id": "TRT-101",
                "funding_source": "HOSPITAL_FUNDED",
                "amount": 0.0,
            }
        )
        self.assertTrue(res["cleared"])
        self.assertEqual(res["state"], "CLEARED_HOSPITAL")
        self.assertEqual(len(self.store.transactions_by_key), 0)
        self.assertGreaterEqual(len(wf.audit_trail), 2)

    def test_insurer_funded_clearance(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-002",
                "treatment_id": "TRT-102",
                "funding_source": "INSURER_FUNDED",
                "insurer_name": "Bupa Health",
                "authorisation_ref": "AUTH-998877",
                "approved_amount": 500.0,
                "amount": 500.0,
            }
        )
        self.assertTrue(res["cleared"])
        self.assertEqual(res["state"], "CLEARED_INSURER")

    def test_patient_paid_via_mock_psp_and_idempotency(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        idem_key = "IDEM-TEST-0001"
        payload = {
            "patient_id": "PAT-003",
            "treatment_id": "TRT-103",
            "funding_source": "PATIENT_PAID",
            "channel": "ONLINE",
            "amount": 120.0,
            "currency": "GBP",
            "idempotency_key": idem_key,
        }
        res1 = wf.process_principal_clearance(payload)
        self.assertTrue(res1["cleared"])
        self.assertEqual(res1["state"], "CLEARED_PAID")
        self.assertTrue(res1["psp_reference"].startswith("PSP-"))

        # Second call with same idempotency_key must return same psp_reference
        res2 = wf.process_principal_clearance(payload)
        self.assertTrue(res2["cleared"])
        self.assertEqual(res2["psp_reference"], res1["psp_reference"])
        self.assertEqual(len(self.store.transactions_by_key), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestSprint03NegativeAndAuditCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.store = start_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_insurer_missing_authorisation_held(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-004",
                "treatment_id": "TRT-104",
                "funding_source": "INSURER_FUNDED",
                "insurer_name": "Axa Health",
                "authorisation_ref": None,
                "approved_amount": None,
                "amount": 300.0,
            }
        )
        self.assertFalse(res["cleared"])
        self.assertEqual(res["state"], "PENDING_FINANCIAL_RESOLUTION")
        self.assertTrue(any(e.action == "INSURER_CLEARANCE_HELD" for e in wf.audit_trail))

    def test_invalid_payment_channel_rejected_and_audited(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-005",
                "treatment_id": "TRT-105",
                "funding_source": "PATIENT_PAID",
                "channel": "CASH_AT_DESK",
                "amount": 90.0,
            }
        )
        self.assertFalse(res["cleared"])
        self.assertEqual(res["state"], "PENDING_FINANCIAL_RESOLUTION")
        self.assertEqual(len(self.store.transactions_by_key), 0)
        self.assertTrue(any(e.action == "PAYMENT_VALIDATION_FAILED" for e in wf.audit_trail))


class TestSprint03NegativeAndAuditCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.store = start_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_insurer_missing_authorisation_held(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-004",
                "treatment_id": "TRT-104",
                "funding_source": "INSURER_FUNDED",
                "insurer_name": "Axa Health",
                "authorisation_ref": None,
                "approved_amount": None,
                "amount": 300.0,
            }
        )
        self.assertFalse(res["cleared"])
        self.assertEqual(res["state"], "PENDING_FINANCIAL_RESOLUTION")
        self.assertTrue(any(e.action == "INSURER_CLEARANCE_HELD" for e in wf.audit_trail))

    def test_invalid_payment_channel_rejected_and_audited(self):
        wf = PrincipalFinanceWorkflow(self.base_url)
        res = wf.process_principal_clearance(
            {
                "patient_id": "PAT-005",
                "treatment_id": "TRT-105",
                "funding_source": "PATIENT_PAID",
                "channel": "CASH_AT_DESK",
                "amount": 90.0,
            }
        )
        self.assertFalse(res["cleared"])
        self.assertEqual(res["state"], "PENDING_FINANCIAL_RESOLUTION")
        self.assertEqual(len(self.store.transactions_by_key), 0)
        self.assertTrue(any(e.action == "PAYMENT_VALIDATION_FAILED" for e in wf.audit_trail))
