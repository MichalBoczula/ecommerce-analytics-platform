# Example | November order value by brand

Draft for discussion · Owner analytics platform · [Baseline](../project.md) · [SDD review](https://majk-in-clouds.atlassian.net/browse/KAN-45)

This example spans several future tasks. EA-01 covers the versioned contracts and reference data. The endpoint, pipeline and connected screen below are proposed designs. No implementation evidence is claimed.

## User outcome and scope

As a sales analyst, I want the value of ordered items by brand in PLN for November 2026 so I can identify the leading brand. Start with the manual form. Payment reporting, returns, conversion between currencies and AI interpretation are separate features.

## Rules and reference data

| ID | Proposed rule |
|---|---|
| BR-01 | Sum quantity × historical unit price per brand at order-item grain. Match exactly one product version per line. Include Created and Paid, exclude Cancelled. |
| BR-02 | Filter by order creation time from local midnight on 1 November inclusive to local midnight on 1 December exclusive in Europe/Warsaw. Require a single currency. |
| BR-03 | Publish a complete snapshot after quality checks. Pin it for the entire request. A failed refresh keeps the last complete version available. |
| BR-04 | Only authorized users can execute an allowed metric and grouping. |
| BR-05 | Distinguish a valid empty result from an unavailable snapshot. |

| Input | Status and local time | Lines in PLN |
|---|---|---|
| O1 | Paid, 10 November | A 2 × 100, B 1 × 50 |
| O2 | Created, 20 November | B 1 × 80 |
| O3 | Cancelled, 25 November | A 1 × 900 |
| O4 | Created, 1 December 00:00 | B 1 × 500 |

Independent expectation for November is A 200.00, B 130.00, total 330.00 PLN. The catalog price of A is now 120.00. O1 has a single payment of 250.00, which plays no role in this calculation. Add a EUR line in a separate currency test.

## Proposed contracts

The form submits `ordered_item_value`, grouping `brand`, currency `PLN`, start `2026-11-01` and exclusive end `2026-12-01`. The backend defines the timezone. Gold supplies an item key, order creation time, status, historical brand and price, quantity and currency. The result includes exact decimal strings, ordered rows, total, currency, snapshot ID, metric revision and freshness. Sort by value descending then brand ascending. Contract owner to settle wire field names, precision and stable item key in EA-01. The [contract directory](../../../contracts/README.md) currently records intent.

## Flow through objects

Names below describe proposed responsibilities. The two triggers are independent.

| Step | Layer and object | Input → output | Error or side effect |
|---|---|---|---|
| B1 | Airflow DAG → PySpark transform | Orders and versions → historical items in Gold | Missing or duplicate version aborts publication (BR-01). |
| B2 | Snapshot publisher | Validated Gold → Parquet and manifest | On failure leave current unchanged (BR-03). |
| F1 | AnalysisPage → useAnalysisFacade → API adapter | Form → structured request | Show loading and retain draft on failure. |
| F2 | FastAPI route → AnalysisService.run_analysis | DTO and trusted caller → application input | Reject invalid structure and unauthenticated caller. |
| F3 | Service → access policy and metric resolver | Metric, grouping and dates → authorized logical plan | Deny access or unsupported grouping before execution (BR-02, BR-04). |
| F4 | Service → snapshot reader port → manifest adapter | Published pointer → pinned snapshot | Missing snapshot returns unavailable (BR-03, BR-05). |
| F5 | QueryExecutor port → DuckDB adapter | Plan and snapshot → grouped exact values | A read failure produces an error. No write or refresh. |
| F6 | Response mapper → facade → chart and table | Result → one shared set of rows and provenance | Empty rows display an empty state (BR-05). |

## Acceptance criteria and scenarios

The criteria describe behavior. Each scenario supplies a concrete way to prove it. All are planned.

| Criterion | Rule | Outcome |
|---|---|---|
| AC-01 | BR-01 | Historical prices and qualifying statuses determine the amounts. |
| AC-02 | BR-02 | Only records inside the local period and selected currency contribute. |
| AC-03 | BR-03 | A failed publication preserves the last valid snapshot for readers. |
| AC-04 | BR-04 | A forbidden request stops before executor invocation. |
| AC-05 | BR-05 | A valid empty period and a missing published snapshot have distinct responses. |
| AC-06 | BR-01, BR-03 | The chart and table show the same values and identify the published version. |

| Scenario | Criterion | Given | When | Then | Level |
|---|---|---|---|---|---|
| TS-01 | AC-01 | O1–O4 and current catalog price 120 | Query November | A 200.00, B 130.00 and total 330.00 PLN | Contract fixture and DuckDB integration |
| TS-02 | AC-02 | A line at each local midnight boundary | Query November | Include the lower bound, exclude the upper | Unit and integration |
| TS-03 | AC-02 | Add a EUR line | Query PLN | Total remains 330.00 PLN | Integration |
| TS-04 | AC-03 | Published S1, S2 has an unmatched version | Run refresh then query | S2 fails and response identifies S1 | Pipeline integration |
| TS-05 | AC-04 | Caller lacks the required permission | Submit valid query | HTTP 403 and zero calls to executor | Service unit and API |
| TS-06 | AC-05 | Valid S1 with no matching items | Query empty period | HTTP 200, empty rows and total 0.00 | Contract |
| TS-07 | AC-05 | No published version | Query November | HTTP 503 and no fabricated total | API |
| TS-08 | AC-06 | S1 contains O1–O4 | Submit the form | Table and chart identify A and B with identical amounts, PLN and S1 visible | Playwright |

## Tasks and verification

| Task | Scope | Depends on | Evidence to collect |
|---|---|---|---|
| T-01 | Platform contracts and independent fixture in EA-01 | Agreement on rules and wire format | Contract tests for TS-01, TS-02, TS-03 and TS-06 |
| T-02 | Pipeline transform and publisher | T-01 | Integration tests TS-01 and TS-04 |
| T-03 | Application service, route and DuckDB adapter | T-01, use fixture while pipeline is built | Service and adapter tests TS-01–03, TS-05–07 |
| T-04 | React facade, form and result components | T-01 for mock, T-02 and T-03 for integrated run | TS-08 against the published fixture |

No Terraform change is needed for the local slice. Link test paths and CI runs as tasks land. Before accepting the feature, settle the contract questions and confirm inclusion of Created orders with the metric owner. Measure end-to-end behavior on the same fixture after integrating the producer and consumers.
