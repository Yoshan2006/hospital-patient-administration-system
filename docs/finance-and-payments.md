# HPAS — Finance & Payments (FR 4.1–4.6)

**Module:** UFCFAF-30-3 — Development of Information Systems Project  
**GitHub issue:** #8, *Task 8: FR-11: Design Operational BPMN for Funding Checks & External Payment Gateway Integration*  
**Owner:** Mihiranga Ponaduwa (`Yoshan2006`)  
**Status:** Operational design specification aligned to the client-approved Revised Master Specification (signed off 30 November 2026); **not implemented clinical or financial software**.

## 1. Scope and source of truth

This deliverable models the hospital's funding verification, patient payment processing, exception handling, urgent clinical overrides, and post-change financial adjustments (refund, retain, or transfer). It covers **Module 4 — Finance and payment (FR 4.1–4.6)** and cross-cutting non-functional requirements (**NFR 1, NFR 2, NFR 3, NFR 5, NFR 7**) from the client-approved Revised Master Specification.

**Requirement numbering reconciliation:** GitHub Issue #8 uses the earlier identifier **FR-11** in its title, whereas the signed-off Revised Master Specification groups Finance and Payments under **FR 4.1–4.6**. This document maps directly to **FR 4.1–4.6** while retaining the link to Issue #8 for full repository traceability.

**Upstream and downstream triggers:**
- **Treatment Management (Model 05):** Calls Finance & Payments before confirming paid treatment bookings and whenever a formal treatment modification affects charges or funding.
- **Cancellation and DNA (Model 04):** Refers paid appointment cancellations or rescheduling events to Finance for a retain, transfer, or refund decision.

## 2. Editable BPMN 2.0 model

- [`bpmn/finance-and-payments.bpmn`](bpmn/finance-and-payments.bpmn): end-to-end operational BPMN 2.0 model covering initial funding clearance (hospital-funded, insurer/funding approval, patient payment), payment failures and uncertain/duplicate reconciliation, urgent clinical override, and financial adjustments (refund/retain/transfer).

### Rendered preview

![Finance and Payments operational BPMN overview](bpmn/finance-and-payments.png)

The PNG above is a read-only preview. The `.bpmn` file is the editable assessment artefact (validated in Camunda Desktop Modeler with Token Simulation), and an `.svg` export (`bpmn/finance-and-payments.svg`) is included for high-resolution reference.

The model uses BPMN 2.0 XML with a collaboration pool (`Hospital / HPAS`), role-based swimlanes (`Finance Team`, `HPAS / payment integration`, `Authorised clinical professional`), and a black-box external pool (`External Payment Service Provider`) connected via explicit message flows.

## 3. Actor responsibilities / swimlanes

| Actor | Allowed responsibilities | Must not do |
| --- | --- | --- |
| Finance Team / Authorised Finance Officer | Identify funding sources; record insurer/funding organisation details, authorisation references, approved amounts and limitations; confirm applicable charges and approved payment channels; review failed/incomplete payments and authorise retries; investigate held transactions; decide full/partial refunds, retention, or transfers. | Make clinical suitability decisions; override urgent clinical safety decisions; store full patient card numbers or CVV values in HPAS. |
| HPAS / payment integration | Send secure payment, status-query, and refund requests to the external PSP; persist non-sensitive payment status, external references, dates and amounts; notify patients and administrative teams of failed, duplicate, or incomplete payments; prevent automatic duplicate charges; maintain immutable audit logs and entity links. | Store full payment card details; automatically re-charge a patient when confirmation is missing; approve refunds or clinical overrides autonomously. |
| Authorised clinical professional | Assess patient safety risk when payment/funding is unresolved; authorise an urgent clinical override to proceed without confirmed payment; record clinical justification and trigger referral to Finance. | Approve full or partial refunds or alter financial settlement decisions without explicit financial authority. |
| External Payment Service Provider (PSP) | Process online, authorised telephone, or other approved payment channels; return transaction status and external references; respond to transaction status reconciliation queries; process approved refund requests. | Confirm clinical appointments or treatment schedules; bypass HPAS clinical or financial authorisation rules. |

## 4. Socio-technical traceability (i* to BPMN)

To demonstrate how socio-technical stakeholder goals from our `i*` Strategic Dependency (SD) and Strategic Rationale (SR) models translate into operational workflow behaviour:

| i* Goal / Softgoal | Stakeholder concern | Operational BPMN translation | Requirement link |
| --- | --- | --- | --- |
| **Financial Clearance Before Treatment** (Goal) | Hospital prevents unapproved financial losses before committing expensive treatment resources. | Gateways enforce funding verification (`Hospital-funded`, `Insurer approved`, or `Payment successful`) prior to reaching `Financial clearance recorded`. | FR 4.1, FR 4.3 |
| **Patient Safety Over Financial Delay** (Softgoal) | Clinicians must never let an administrative or payment delay endanger an urgent patient. | Explicit `Urgent clinical exception requested?` branch routes to the `Authorised clinical professional` lane to record safety rationale and proceed, while referring the balance to Finance. | FR 4.4, NFR 1 |
| **Payment Data Security / Minimisation** (Softgoal) | Hospital avoids PCI exposure and unauthorised access to sensitive card data. | Payment capture is delegated across the pool boundary to the `External Payment Service Provider`; HPAS persists only tokens/references, status, date, and amount. | FR 4.2, NFR 1 |
| **Prevent Duplicate Charging** (Softgoal) | Patients must not be charged twice due to network timeouts or missing callbacks. | `Uncertain / duplicate` branch invokes `Flag uncertain / duplicate payment; investigate original` and queries PSP status by idempotency/correlation reference before any retry is permitted. | FR 4.3, FR 4.5, NFR 5 |
| **Separation of Financial & Clinical Authority** (Softgoal) | Governance requires strict role boundaries between clinical care and money handling. | Distinct BPMN swimlanes restrict refund/retain/transfer decisions strictly to `Finance Team`, while safety overrides stay strictly in `Authorised clinical professional`. | FR 4.6, NFR 1, NFR 2 |

## 5. Business rules

| Rule | Testable specification | Traceability |
| --- | --- | --- |
| BR-FIN-01 | Every chargeable care episode must record a funding source: `HOSPITAL_FUNDED`, `INSURER_FUNDED`, or `PATIENT_PAID`. | FR 4.1 |
| BR-FIN-02 | For `INSURER_FUNDED` or third-party funding, Finance must record the organisation name, authorisation reference, approved amount, and any coverage limitations before clearance. | FR 4.1, NFR 3 |
| BR-FIN-03 | When payment is required, HPAS obtains/confirms the charge and submits a secure request via an approved channel (online, authorised telephone, or other approved method). Full card numbers, expiry, and CVV must **never** be stored in HPAS. | FR 4.2, NFR 1 |
| BR-FIN-04 | Treatment requiring advance payment must not be confirmed until payment succeeds, OR an authorised exemption, funding approval, or approved payment arrangement is recorded. | FR 4.3 |
| BR-FIN-05 | Declined, cancelled, duplicate, or incomplete payments must notify both the patient and the responsible administrative team. A retry is permitted only after review and without duplicating the booking or double-charging. | FR 4.3, NFR 5 |
| BR-FIN-06 | If payment may have been taken but confirmation is missing (e.g., timeout/outage), mark the transaction `PENDING_INVESTIGATION` and query the existing transaction with the PSP. Do **not** automatically initiate a second payment request. | FR 4.5, NFR 5 |
| BR-FIN-07 | Only an authorised clinician may invoke an urgent clinical override when delaying treatment risks patient safety. The clinical reason, clinician ID, and timestamp must be recorded, and the unpaid balance referred to Finance. | FR 4.4, NFR 1, NFR 2 |
| BR-FIN-08 | Only an authorised Finance Officer may approve a full or partial refund following treatment modifications. Clinical staff cannot approve refunds without explicit financial authority. | FR 4.6, NFR 1 |
| BR-FIN-09 | For paid appointments that are cancelled or rescheduled, Finance decides whether to **retain**, **transfer** (credit to a rescheduled appointment), or **refund** the payment. | FR 4.6, FR 2.5 |
| BR-FIN-10 | All approved refunds must be transmitted to the PSP and the returned result linked to the patient's account, preserving end-to-end links across patient, referral, treatment, appointment, funding, payment, and refund records. | FR 4.6, NFR 3 |
| BR-FIN-11 | All funding approvals, payment attempts, overrides, investigations, and refund decisions must write append-only audit records capturing actor ID, role, timestamp, action, and rationale. | NFR 2, NFR 7 |

## 6. Operational workflows (textual cross-check)

### 6.1 Initial funding, payment clearance, and clinical override (FR 4.1–4.5)

```mermaid
flowchart TD
    A[Funding request received] --> B[Identify funding source and approval]
    B --> C{Funding outcome?}
    C -- Hospital-funded --> M[Record verified funding clearance]
    C -- Insurer / exemption --> D[Record insurer / funding approval details]
    D --> E{Approval or arrangement recorded?}
    E -- Yes --> M
    E -- No --> H[Hold for investigation / financial resolution]
    C -- Patient payment --> F[Confirm charge and approved payment channel]
    F --> G[Submit secure payment request to PSP]
    G --> I{Payment outcome?}
    I -- Successful --> M
    I -- Failed / incomplete --> N[Notify patient and responsible team]
    N --> R[Finance reviews failed / incomplete payment]
    R --> Q{Another attempt authorised?}
    Q -- Yes --> G
    Q -- No --> H
    I -- Uncertain / duplicate --> U[Flag transaction and query original status at PSP]
    U --> K{Verified PSP outcome?}
    K -- Paid --> M
    K -- Not paid --> N
    K -- Unresolved --> H
    M --> Z1((Financial clearance recorded))
    H --> O{Urgent clinical exception requested?}
    O -- No --> Z2((Pending financial resolution))
    O -- Yes --> CL[Authorised clinician assesses and records safety reason]
    CL --> OK{Urgent treatment authorised?}
    OK -- No --> Z2
    OK -- Yes --> REF[Refer unresolved finance matter to Finance]
    REF --> Z3((Clinical exception recorded))
```

### 6.2 Post-change financial adjustment and refunds (FR 4.6)

```mermaid
flowchart TD
    A[Paid cancellation / reschedule / treatment change] --> B[Finance Officer reviews charge, funding and payment impact]
    B --> C{Finance decision?}
    C -- Approved full / partial refund --> D[Send approved refund request to PSP]
    D --> E{Refund confirmed?}
    E -- Yes --> F[Link adjustment and PSP result to patient account]
    E -- No / uncertain --> G[Investigate / reconcile refund result with PSP]
    G --> F
    C -- Retain / transfer / other --> H[Record retain / transfer / credit decision]
    H --> F
    F --> Z((Adjustment outcome recorded))
```

## 7. Financial states and failure handling

| State | Entry reason | Next allowed action |
| --- | --- | --- |
| `PENDING_FUNDING_CHECK` | Finance clearance request created from Treatment/Bookings | Finance identifies funding source |
| `CLEARED_HOSPITAL` | Confirmed hospital-funded care | Release treatment/booking for confirmation |
| `CLEARED_INSURER` | Insurer/organisation authorisation reference & amount recorded | Release treatment/booking for confirmation |
| `CLEARED_ARRANGEMENT` | Authorised exemption or payment arrangement recorded | Release treatment/booking for confirmation |
| `PAYMENT_REQUESTED` | Charge confirmed; secure PSP request dispatched with idempotency key | Await PSP result |
| `PAYMENT_CONFIRMED` | PSP returns verified success | Persist reference/amount/date; release clearance |
| `PAYMENT_FAILED` | PSP returns declined, cancelled, or incomplete | Notify patient & admin team; review before any retry |
| `PENDING_INVESTIGATION` | Missing confirmation, timeout, or suspected duplicate payment | Query PSP by original idempotency/correlation key; block automatic recharge |
| `PENDING_FINANCIAL_RESOLUTION` | Funding unapproved, retry not authorised, or investigation unresolved | Hold treatment confirmation unless clinical override is authorised |
| `CLINICAL_OVERRIDE_ACTIVE` | Authorised clinician recorded safety reason for urgent care | Proceed with urgent treatment; track unpaid balance in Finance queue |
| `REFUND_PENDING` | Finance Officer approved full or partial refund | Dispatch refund to PSP and await confirmation |
| `REFUND_RECONCILIATION` | Refund failed or PSP confirmation missing | Investigate with PSP before retrying refund |
| `ADJUSTED_CLOSED` | Refund confirmed, or payment retained/transferred | Link outcome to patient account and close adjustment |

**PSP outage / timeout handling (FR 4.5, NFR 5):** HPAS persists an `idempotency_key` locally *before* calling the PSP. If a network error or timeout occurs, HPAS transitions the transaction to `PENDING_INVESTIGATION` and queries `getTransactionStatus(idempotencyKey)` once connectivity returns. A new payment attempt is strictly blocked until the original transaction is confirmed `NOT_PAID`.

**Refund reconciliation handling (FR 4.6):** If a refund request times out or returns an uncertain response, HPAS flags it for Finance reconciliation rather than issuing a blind second refund.

## 8. Proposed data model (logical, synthetic data only)

| Entity | Key attributes |
| --- | --- |
| `FundingRecord` | `funding_id`, `patient_id`, `referral_id`, `treatment_id`, `appointment_id`, `funding_source` (`HOSPITAL`, `INSURER`, `PATIENT`, `EXEMPTION`), `organisation_name`, `authorisation_ref`, `approved_amount`, `limitations`, `status`, `recorded_by`, `recorded_at` |
| `PaymentTransaction` | `payment_id`, `funding_id`, `patient_id`, `amount`, `currency`, `channel` (`ONLINE`, `TELEPHONE`, `OTHER_APPROVED`), `psp_reference` (unique), `idempotency_key` (unique), `status`, `paid_at`, `created_at` |
| `PaymentAttempt` | `attempt_id`, `payment_id`, `idempotency_key`, `attempted_at`, `psp_response_code`, `outcome`, `error_detail` |
| `ClinicalOverrideRecord` | `override_id`, `funding_id`, `treatment_id`, `clinician_id`, `safety_rationale`, `authorised_at`, `finance_referral_status` |
| `FinancialAdjustment` | `adjustment_id`, `original_payment_id`, `trigger_type` (`CANCELLATION`, `RESCHEDULE`, `TREATMENT_CHANGE`), `decision` (`FULL_REFUND`, `PARTIAL_REFUND`, `RETAIN`, `TRANSFER`), `adjustment_amount`, `target_appointment_id`, `psp_refund_ref`, `decided_by_finance_officer_id`, `status`, `decided_at` |
| `AuditEvent` | `audit_id`, `actor_id`, `actor_role`, `action`, `entity_type`, `entity_id`, `rationale`, `timestamp`, `correlation_id` (append-only) |

**Data minimisation rule:** Full PAN (card number), CVV/CVC, and raw bank credentials are **explicitly excluded** from all HPAS entities. All coursework examples and test data must use strictly fictional/synthetic records.

## 9. Proposed external PSP adapter interfaces

For the coursework prototype, the external Payment Service Provider will be simulated via a mock REST service behind internal adapter contracts:

- `initiatePayment({paymentId, patientRef, amount, currency, channel, idempotencyKey}) -> {pspReference, status, timestamp}`
- `getTransactionStatus({idempotencyKey, pspReference?}) -> {pspReference?, verifiedStatus, amount?, timestamp}`
- `initiateRefund({adjustmentId, originalPspReference, refundAmount, idempotencyKey}) -> {pspRefundReference, status, timestamp}`
- `getRefundStatus({idempotencyKey, pspRefundReference?}) -> {pspRefundReference?, verifiedStatus, timestamp}`

Server-side RBAC checks must enforce that only Finance staff can invoke `initiateRefund`, and every adapter call must log correlation IDs and outcomes to `AuditEvent`.

## 10. Portfolio acceptance tests

| ID | Scenario | Expected result |
| --- | --- | --- |
| AT-FIN-01 | Hospital-funded treatment clearance | Cleared immediately without PSP call; funding record & audit logged |
| AT-FIN-02 | Insurer-funded treatment with valid authorisation ref & approved amount | Insurer details persisted; financial clearance recorded |
| AT-FIN-03 | Insurer-funded treatment missing authorisation approval | Held in `PENDING_FINANCIAL_RESOLUTION`; treatment not confirmed |
| AT-FIN-04 | Patient online payment succeeds | PSP ref, date, amount, and status stored; **zero** card details stored; cleared |
| AT-FIN-05 | Authorised telephone payment succeeds | Processed via approved telephone channel; cleared and audited |
| AT-FIN-06 | Payment declined by PSP | Patient and admin team notified; Finance review required before retry; no duplicate booking |
| AT-FIN-07 | PSP times out / confirmation missing after payment submitted | Marked `PENDING_INVESTIGATION`; PSP queried by idempotency key; **no** automatic second charge |
| AT-FIN-08 | Reconciliation finds timed-out payment was actually `PAID` | Transaction updated to `PAYMENT_CONFIRMED` and cleared without re-charging patient |
| AT-FIN-09 | Urgent patient requires immediate treatment while payment is unresolved | Authorised clinician records safety reason; override granted; matter referred to Finance |
| AT-FIN-10 | Non-clinical or administrative staff attempt urgent clinical override | Action blocked by RBAC; unauthorised attempt audited |
| AT-FIN-11 | Treatment modified; Finance Officer approves partial refund | Refund sent to PSP; PSP refund reference linked to patient account |
| AT-FIN-12 | Clinical staff attempt to approve a refund without financial authority | Action blocked by RBAC; only Finance Officer can approve |
| AT-FIN-13 | Paid appointment cancelled or rescheduled | Finance records `RETAIN`, `TRANSFER`, or `REFUND` decision with full record links |
| AT-FIN-14 | Refund confirmation missing from PSP | Flagged for Finance reconciliation; no automatic duplicate refund sent |

## 11. Integration and scope boundaries

This module **does not** implement clinical referral triage (Model 02), outpatient slot searching (Model 03), clinical consent/chemotherapy scheduling (Model 05), or clinic letter monitoring (Model 08). It acts as a bounded financial service invoked by Models 04 and 05 and exposes funding/payment status for management reporting (NFR 7).

**Sprint 03 implementation boundary:** While this document and BPMN model specify the complete FR 4.1–4.6 lifecycle (including exceptions and refunds), **Sprint 03 (due 14 December 2026)** will implement the executable principal pathway (funding check -> patient payment -> mock PSP service task -> clearance), leaving full exception/refund execution and negative testing for Sprint 05 per the module schedule.