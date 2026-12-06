# F-04 | Track confirmed payments and outstanding invoices for orders placed in a period

Status **Local implementation merged** · Owner **Analytics platform and portal** · [KAN-51](https://majk-in-clouds.atlassian.net/browse/KAN-51) · [Product master](../../master.md) · Revision 2026-12-06

## 1. Feature description and scope

As a commerce operations analyst, I want to see how much has been paid for orders placed in a selected period and how many confirmed orders still need a completed invoice. This helps me decide whether to investigate invoice generation. The report describes the state captured by a published snapshot. An order placed on 30 November and paid on 2 December belongs to the November cohort in a 3 December snapshot.

The analyst selects the order creation period and one currency and runs a manual report. Show the cohort size, confirmed order count, confirmed payment amount and invoice counts for those confirmed orders. Distinguish a missing document, generation in progress and generation failure. Show the applied filters and the snapshot time. No individual customer or order details are returned.

Start with synthetic data locally and the Azure publication contract. Live source access depends on [F-01](../publish-order-items/feature.md) delivery and source profiling. Cash flow by payment date, refunds, net revenue, currency conversion, allocations by brand, historical state reconstruction and invoice generation actions are outside scope. [F-02](../order-value-by-brand/feature.md) keeps its item-value definition. [F-03](../interpret-business-question/feature.md) keeps its existing vocabulary until a separate AI contract and evaluation are reviewed.

| Master rule | Feature rules | Product criterion | Contribution |
|---|---|---|---|
| MR-01 | BR-01–04 | MAC-06 | Separate order creation time, payment amount and invoice state at order grain. |
| MR-02 | BR-05 | MAC-02, MAC-06 | Publish a complete version, retain previous data on failure and pin it for the report. |
| MR-03 | BR-06 | MAC-04 | Authorize before reading data. Keep manual execution independent of the model. |
| MR-04 | BR-07 | MAC-06 | Distinguish empty cohort, zero confirmations and unavailable sources. |

## 2. Business rules and decisions

| Rule | Meaning | Source or owner |
|---|---|---|
| BR-01 | Select orders by CreatedAt in Europe/Warsaw, start inclusive and end exclusive. Include Created and Paid, exclude Cancelled. Derive the order currency from all historical product versions. Require exactly one currency per order, even when no payment exists. Restrict v1 to PLN and EUR. | [Order](https://github.com/MichalBoczula/ECommerceStoreInvoice/blob/8a03f29a8acbbe07e4cccba2720497e9bc76b9fd/src/ECommerceStoreInvoice.Infrastructure/Persistence/Orders/OrderDocument.cs), [historical version](https://github.com/MichalBoczula/ECommerceStoreInvoice/blob/8a03f29a8acbbe07e4cccba2720497e9bc76b9fd/src/ECommerceStoreInvoice.Infrastructure/Persistence/ProductVersions/ProductVersionDocument.cs), F-02 and proposed cohort policy |
| BR-02 | A confirmed order has one current payment with status succeeded. Count it once and sum its amount_minor once. Other current statuses and absent payments contribute zero to confirmed count and amount. History and retry attempts are excluded. An order still marked Created can already have a succeeded payment. A Paid order alone does not establish a payment amount. | [Payment fields](https://github.com/MichalBoczula/ECommerceStorePayments/blob/681078f4d57bd255367574980450e95c9a764704/src/ecommerce_store_payments/infrastructure/persistence/mongodb/documents/payment_document.py), [status enum](https://github.com/MichalBoczula/ECommerceStorePayments/blob/681078f4d57bd255367574980450e95c9a764704/src/ecommerce_store_payments/domain/aggregates/payments/enums/payment_status.py), [retry ADR](https://github.com/MichalBoczula/ECommerceStorePayments/blob/681078f4d57bd255367574980450e95c9a764704/docs/adr/0009-pay-get-semantics.md) |
| BR-03 | Classify only confirmed orders into completed, missing, generating or failed. An existing legacy invoice with the status field absent is completed. An absent document is missing. Explicit null and unknown status are invalid. Outstanding = missing + generating + failed. Confirmed = completed + outstanding. | [Invoice document](https://github.com/MichalBoczula/ECommerceStoreInvoice/blob/8a03f29a8acbbe07e4cccba2720497e9bc76b9fd/src/ECommerceStoreInvoice.Infrastructure/Persistence/Invoices/InvoiceDocument.cs), [generation transitions](https://github.com/MichalBoczula/ECommerceStoreInvoice/blob/8a03f29a8acbbe07e4cccba2720497e9bc76b9fd/src/ECommerceStoreInvoice.Infrastructure/Repositories/InvoiceGenerationRepository.cs), [unique order index](https://github.com/MichalBoczula/ECommerceStoreInvoice/blob/8a03f29a8acbbe07e4cccba2720497e9bc76b9fd/src/ECommerceStoreInvoice.Infrastructure/Configuration/MongoInitializer.cs) |
| BR-04 | Normalize UUIDs and join by order ID. One row per order after collapsing line currencies. Require at most one current payment and one invoice per order. Reject duplicate keys, unmatched version references, orphan payments or invoices, invalid statuses, currency mismatch and invalid amounts. Use exact positive integer minor units and aggregate with checked decimal precision. Never multiply payment amount by line count. | Source contracts and proposed quality policy |
| BR-05 | Seal complete exports with a common batch ID and per-source extraction windows. Missing or incomplete exports block publication. A complete empty payments or invoices collection is valid. Cross-service reads are not a distributed transaction. Record state disagreements and apply the policy below. | F-01 and proposed publication policy |
| BR-06 | Require the existing delegated caller and Analytics.Read role before snapshot resolution. Only allow the fixed report and its three filters. Exclude identity, payment provider references and invoice URLs from Gold and responses. | F-02 authorization and platform owner |
| BR-07 | A valid empty cohort returns zero counts and amount 0.00. An unpaid cohort has positive cohort count and zero confirmations. No valid snapshot returns 503 without totals. Keep the applied period and publication time visible, including after a failed refresh. | Product and portal owners |

**Reconciliation policy for the local implementation.** Count Created + succeeded as confirmed and log the aggregate mismatch count. Count Paid without succeeded in the cohort with zero confirmed contribution and expose a data-quality warning. A Cancelled order with succeeded remains outside the cohort and requires a warning for the selected period and currency. Never label these cases refunded. A completed invoice without a confirmed payment does not enter the invoice denominator. Record the disagreement as a warning. Structural errors in BR-04 fail the refresh. A present payment amount is authoritative even if it differs from the order item total. Flag differences for reconciliation without rewriting amounts.

The product owner should approve the eligibility and warning rules and whether outstanding includes all three unfinished states. The data owner should confirm deployed UUID representations, currency coverage, current-record uniqueness, legacy field behavior and acceptable extraction skew before enabling live sources. Payment documents expose created_at and nullable updated_at. Neither is used as a confirmation timestamp. A separate receipts-by-date report would need a verified event clock.

## 3. Architecture and technology

Platform owns the PySpark transformation, Airflow dependency graph, versioned Gold contract, domain policies, application service, FastAPI route and DuckDB adapter. Reuse F-01 publication semantics and F-02 date, identity and snapshot conventions. Introduce an order-level dataset to keep payment amounts independent of the number of items. Keep the existing order-items manifest and reader compatible. Use a separate publication prefix for the new schema.

React owns a manual settlement report with a repository port, generated OpenAPI types, DTO mapper, RTK Query mutation, facade hook, filter form and summary components. Reuse the period and currency controls. Terraform is involved only if the Azure publication prefix requires a new resource or access grant. No provisioning, model calls or deployment in this specification.

## 4. Contracts

| Boundary | Producer → consumer | Version and source | Inputs and outputs | Failure or compatibility behavior |
|---|---|---|---|---|
| Source → Bronze | Orders/Invoice and Payments → batch | Pinned source models in section 2 | Orders, lines, historical currencies and prices, current payment ID/order ID/status/amount/currency, invoice ID/order ID/status with field presence. Capture export completion, counts and time windows. | Preserve missing field vs null. Abort incomplete batch. |
| Silver → Gold | PySpark → snapshot reader | Proposed order-settlement.v1 | One row per order ID, UTC creation instant, order status, currency, nullable payment status and amount_minor, normalized invoice state, warning flags. Retain cancelled rows for reconciliation. | Validate keys before joins and counts after joins. Separate manifest under order-settlement/v1 with checksum, row count, snapshot ID, publication time and source windows. No change to order-items.v1. |
| POST /api/v1/order-cohort-settlements | React → FastAPI | Proposed additive OpenAPI operation runOrderCohortSettlement | Three required filters, ISO dates and PLN or EUR. Return applied filters, revision, snapshot, timestamp, exact two-decimal amount string, nonnegative counts and warning codes with counts. | 401/403 for identity/access, 422 for invalid or extra fields, 503 for unavailable or invalid snapshot. Preserve existing analyses and proposals contracts. |

Counts and amounts refer to the selected currency. Convert the summed minor units once using two fractional digits for PLN/EUR. Use DECIMAL(38,0) for the sum and reject overflow. Warning entries have code and order_count, one count per affected order per code. Codes are created_with_confirmation, paid_without_confirmation, cancelled_with_confirmation, invoice_without_confirmation and amount_mismatch. Apply the date and currency filter before warning aggregation. Cancelled rows contribute only to the cancellation warning. Display the source observation window separately from publication time. The overall window spans the earliest export start to the latest export finish.

```json
{"start_date":"2026-11-01","end_date_exclusive":"2026-12-01","currency":"PLN"}
```

```json
{
  "start_date":"2026-11-01","end_date_exclusive":"2026-12-01","currency":"PLN",
  "metric_revision":"v1","snapshot_id":"C2","published_at":"2026-12-03T09:00:00Z",
  "source_window_start":"2026-12-03T08:55:00Z","source_window_end":"2026-12-03T08:58:00Z",
  "cohort_order_count":6,"confirmed_order_count":5,"confirmed_amount":"400.00",
  "invoices":{"completed":2,"outstanding":3,"missing":1,"generating":1,"failed":1},
  "warnings":[]
}
```

### Independent reference fixture

Synthetic C2 is separate from the existing F-02 S1 fixture. Dates below are Warsaw local times. A dash means the record is absent in a complete export. For paid rows, item totals equal the payment amount. The legacy invoice exists and lacks only the status field.

| Order | Created | Currency | Order status | Current payment | Minor units | Invoice | Detail |
|---|---|---|---|---|---:|---|---|
| A | 2026-11-01 00:00 | PLN | Paid | succeeded | 25000 | Completed | Two lines, one failed historical attempt on same payment ID |
| B | 2026-11-30 23:59 | PLN | Paid | succeeded | 8000 | — | Payment confirmed in December |
| C | 2026-11-15 12:00 | PLN | Paid | succeeded | 4000 | Generating | Generation in progress |
| D | 2026-11-16 12:00 | PLN | Paid | succeeded | 2000 | Failed | Requires follow-up |
| E | 2026-11-17 12:00 | PLN | Paid | succeeded | 1000 | Legacy | Completed by source convention |
| F | 2026-11-18 12:00 | PLN | Created | pending | 7000 | — | Included in cohort only |
| G | 2026-11-19 12:00 | PLN | Cancelled | canceled | 9000 | — | Excluded |
| H | 2026-12-01 00:00 | PLN | Paid | succeeded | 50000 | Completed | Upper boundary excluded |
| I | 2026-11-20 12:00 | EUR | Paid | succeeded | 1234 | Completed | Separate EUR cohort |

C2 November PLN includes A–F. A–E contribute 250 + 80 + 40 + 20 + 10 = 400.00 PLN. A and E have completed invoices. B, C and D are outstanding. November EUR yields one confirmed order for 12.34 EUR. In C1 captured on 1 December, B is Created with a pending payment. With all other rows unchanged the November PLN cohort still has six orders, four confirmed, 320.00 PLN, two completed and two outstanding. These examples test the distinction between the order period and the observation window.

## 5. Feature flow through layers and objects

Proposed names below describe responsibilities. Batch publication and analyst requests have separate triggers.

| Step | Layer and object.method | Input → output | Rule or side effect | Failure path |
|---|---|---|---|---|
| B1 | Airflow → BatchService.capture | Source projections → sealed Bronze manifest | BR-05, record completeness and windows | Incomplete input stops refresh |
| B2 | SettlementTransform.normalize | Bronze → typed Silver | BR-01–04, derive one currency and total per order, normalize statuses and keys | Reject invalid rows and duplicate current records |
| B3 | SettlementTransform.join → CandidateValidator.verify | Order-grain left joins → Gold candidate | BR-03–05, reconcile counts, set warning flags, export Parquet | Orphan or count mismatch blocks publication |
| B4 | PublicationService.commit | Verified candidate → current settlement pointer | BR-05, reuse F-01 conditional publication | Retain previous version on failure |
| R1 | SettlementPanel → useSettlementFacade.run → SettlementRepository.run | Draft filters → typed request | Explicit manual action, loading state | Invalid period blocks submission |
| R2 | FastAPI route → SettlementService.run | Caller and DTO → validated cohort plan | BR-01, BR-06, authorize and resolve Warsaw boundaries | 401/403/422 before read |
| R3 | SnapshotReader.get_published → SettlementExecutor.summarize | Pinned snapshot → counts, amount and warning counts | BR-01–05, DuckDB binds values and reads one order-grain dataset | 503 on integrity or availability failure |
| R4 | Response mapper → facade → SettlementSummary | One response → amounts, invoice breakdown and provenance | BR-07, display applied filters and warnings | Preserve draft, label prior result, ignore stale responses |

## 6. Acceptance criteria

| ID | Observable outcome | Rule |
|---|---|---|
| AC-01 | November PLN on C2 has six orders, five confirmed and 400.00 PLN. The two-line order and retry contribute once. | BR-01, BR-02, BR-04 |
| AC-02 | Local period boundaries and currency isolate the cohort. C1 and C2 show the same November orders with different current confirmations. | BR-01, BR-02 |
| AC-03 | C2 has two completed invoices and three outstanding, split 1/1/1. The two reconciliation identities hold for all valid results. | BR-03 |
| AC-04 | Invalid or incomplete input prevents replacing the current snapshot. Each query sees one complete version. | BR-04, BR-05 |
| AC-05 | State disagreements produce scoped warnings and preserve the documented counting rules. | BR-01–05 |
| AC-06 | Empty, unpaid, denied, invalid and unavailable have distinct outcomes. Denied and invalid requests perform zero dataset reads. | BR-06, BR-07 |
| AC-07 | React shows amounts, breakdown, warnings and provenance from one response, supports keyboard use and retains filters on error. | BR-05–07 |
| AC-08 | F-02 and F-03 keep their contracts, November S1 result and supported vocabulary. | BR-01, BR-06 |

## 7. Test scenarios

| ID | Criterion | Given | When | Then | Test level and fixture |
|---|---|---|---|---|---|
| TS-01 | AC-01 | C2 and historical retry for A | Publish and query November PLN | Exact section 4 counts and amount, one row per order | Spark, DuckDB and API contract |
| TS-02 | AC-02 | A and H at local midnight, I in EUR | Query November PLN and EUR | Include A, exclude H, separate EUR 12.34 | Resolver unit and integration |
| TS-03 | AC-02 | B changes from pending in C1 to succeeded in C2 | Repeat November query | 320.00 → 400.00 with unchanged cohort size, snapshot ID changes | Paired snapshot integration |
| TS-04 | AC-03 | Completed, legacy, absent, Generating and Failed invoices | Classify confirmed orders | 2 completed + 3 outstanding = 5 confirmed, outstanding = 1 + 1 + 1 | Mapper and aggregate tests |
| TS-05 | AC-04 | C1 current | Inject duplicate key, orphan, invalid status, explicit null invoice status, missing version, mixed currencies, mismatched payment currency or invalid amount | Candidate rejected, C1 remains current | Parameterized pipeline integration |
| TS-06 | AC-04 | C1 pinned and one source export interrupted | Retry complete C2 and publish | Partial batch blocked, old read uses C1, next read uses C2, retry adds no rows | Publisher integration |
| TS-07 | AC-05 | Created + succeeded, Paid without succeeded, Cancelled + succeeded, completed invoice without confirmation or differing amounts | Query affected cohort and unrelated period | Exact warning codes/counts only in affected period, confirmed amount follows payment, cancelled excluded | Policy and API tests |
| TS-08 | AC-06 | Empty period, complete unpaid batch or missing snapshot | Run report | 200 all zero, 200 positive cohort with zero confirmations, or 503 without totals respectively | API contract |
| TS-09 | AC-06 | Missing identity, missing role, invalid dates, extra grouping or unsupported currency | Submit | 401/403/422, reader and executor untouched | API and service spies |
| TS-10 | AC-07 | Published C2, Spark stopped | Run by keyboard on desktop and mobile | Exact amount, counts, applied filters, source window and C2 visible | Playwright against real API |
| TS-11 | AC-07 | Delayed response, warning or failed request | Change filters and retry | No stale overwrite, warnings visible, draft retained, prior amount labeled | React unit and Playwright |
| TS-12 | AC-08 | F-02 S1 and F-03 pilot | Run existing suites after new contract generation | 330.00 PLN unchanged, payment question remains unsupported in Ask AI | Contract diff, offline evaluation and E2E |
| TS-13 | AC-01 | Two orders with equal succeeded amounts, plus created, pending, failed, canceled and absent payments | Aggregate | Count both equal amounts, zero contributions for all other states | DuckDB integration |

## 8. Implementation tasks and dependencies

| Task | Repository and scope | Depends on | Criteria and scenarios | Verification |
|---|---|---|---|---|
| T-01 | Platform contracts, C1/C2 fixtures, metric policies and API examples | Review decisions in section 2 | AC-01–03, AC-05 / TS-01–04, TS-07, TS-13 | Schema checks and independent fixture calculation |
| T-02 | Platform synthetic PySpark batch, quality gates and separate snapshot | T-01 | AC-01–05 / TS-01–07 | Integration tests and failed-publication replay |
| T-03 | Platform service, route and DuckDB adapter | T-01, fixture before T-02 | AC-01–06, AC-08 / TS-01–04, TS-07–09, TS-12–13 | pytest, generated OpenAPI and regression suite |
| T-04 | React report, generated types, facade and paired browser tests | T-01 for mock, T-02/03 for integration | AC-07–08 / TS-10–12 | Vitest and Playwright on pinned platform commit |
| T-05 | Source profiling, read-only exports and Azure publication | F-01 implementation, T-02/03, environment review | AC-04–05 / TS-05–07 | Record counts, extraction skew, state mismatches and rollback evidence separately |

## 9. Evidence and completion

[Implementation tracking](https://majk-in-clouds.atlassian.net/browse/KAN-52) covers T-01 through T-04. Platform CI runs pytest, both Airflow DAGs and the existing proposal corpus. Portal CI checks the contract against a pinned platform commit and runs desktop and mobile tests. Merged [platform #9](https://github.com/MichalBoczula/ecommerce-analytics-platform/pull/9) and [portal #4](https://github.com/MichalBoczula/ecommerce-analytics-platform-web/pull/4) passed [platform CI](https://github.com/MichalBoczula/ecommerce-analytics-platform/actions/runs/47594729379) and [portal CI](https://github.com/MichalBoczula/ecommerce-analytics-platform-web/actions/runs/47594976462) for the synthetic slice.

| Criteria | Scenarios | Executable evidence |
|---|---|---|
| AC-01–03 | TS-01–04, TS-13 | tests/test_settlement.py · test_cohort and test_reconciliation, contract expected.json |
| AC-04 | TS-05–06 | test_rejected and test_cohort, including interrupted pointer replacement and a pinned C1 read |
| AC-05 | TS-07 | test_reconciliation checks five warning codes and unaffected filters |
| AC-06 | TS-08–09 | test_complete_unpaid, test_cohort and test_access_and_input |
| AC-07 | TS-10–11 | Portal tests/acceptance/settlement.spec.ts and tests/unit/settlement.spec.ts |
| AC-08 | TS-12 | Existing analysis and proposal suites, offline evaluation and paired portal CI |

Local scope uses four sealed synthetic projections in one JSON file, normalized in memory before Spark joins. Publication uses a POSIX file lock and atomic rename on one filesystem. Fixture timestamps are simulated. T-05 remains pending F-01 and Azure infrastructure. Source profiling, real extraction consistency, cloud publication and operational rollback need separate evidence.
