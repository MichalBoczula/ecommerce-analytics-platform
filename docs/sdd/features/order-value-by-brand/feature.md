# F-02 | Compare ordered item value by brand

Local implementation in review · Owner analytics platform · [Product master](../../master.md) · [SDD review](https://majk-in-clouds.atlassian.net/browse/KAN-46)

**Release scope** — Azure MVP with DuckDB. Local tests use the same engine and synthetic Gold. In Azure the API reads a published Parquet snapshot from ADLS Gen2. Acceptance requires only the local and Azure paths.

This slice implements the F-02 contract, synthetic publisher and manual analysis. The generic DSL, production ingestion and Azure deployment remain separate tasks. See [delivery evidence](https://majk-in-clouds.atlassian.net/browse/KAN-47).

## User outcome and scope

As a sales analyst, I want the value of ordered items by brand in PLN for November 2026 so I can identify the leading brand. Start with the manual form. Payment reporting, returns, conversion between currencies and AI interpretation are separate features.

## Relationship to the master

| Product rule | Feature rule and criteria | Contribution to product acceptance |
|---|---|---|
| MR-01 | BR-01 and BR-02 → AC-01 and AC-02 | MAC-01 verifies the meaning of the amount. |
| MR-02 | BR-03 → AC-03 and AC-06 | MAC-01 and MAC-02 verify publication and consistent reads. F-01 owns publication. |
| MR-03 | BR-04 → AC-04 | F-02 covers the manual path of MAC-04. F-03 adds AI confirmation and MAC-03. |
| MR-04 | BR-05 → AC-05, BR-02 → AC-07 | Distinguish invalid, empty and unavailable. MAC-02 covers loss of availability. |

## Rules and reference data

| ID | Rule |
|---|---|
| BR-01 | Sum quantity × historical unit price per brand at order-item grain. Match exactly one product version per line. Include Created and Paid, exclude Cancelled. |
| BR-02 | Filter by order creation time in Europe/Warsaw, start inclusive and end exclusive. Require start before end and a single currency. The November fixture uses 1 November through the start of 1 December. |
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

## Contracts

The form submits `ordered_item_value`, grouping `brand`, currency `PLN`, start `2026-11-01` and exclusive end `2026-12-01`. The backend defines the timezone. Gold supplies an item key, order creation time, status, historical brand and price, quantity and currency. The result includes exact decimal strings, ordered rows, total, currency, snapshot ID, metric revision and freshness. Sort by value descending then brand ascending. The [versioned contract](../../../../contracts/order-value/v1/openapi.json) defines the wire fields. Gold uses DECIMAL(18,2) and the order ID plus zero-based line index within a full snapshot.

### Wire example

`POST /api/v1/analyses` with authenticated caller context supplied by the backend. The example represents a resolved metric selection from the form. EA-01 will specify how the technical DSL maps to the same logical plan.

```json
{
  "metric": "ordered_item_value",
  "group_by": ["brand"],
  "currency": "PLN",
  "start_date": "2026-11-01",
  "end_date_exclusive": "2026-12-01"
}
```

Illustrative success response for the synthetic fixture. The timestamp is the publication time of S1.

```json
{
  "metric": "ordered_item_value",
  "group_by": ["brand"],
  "start_date": "2026-11-01",
  "end_date_exclusive": "2026-12-01",
  "metric_revision": "v1",
  "snapshot_id": "S1",
  "published_at": "2026-12-02T09:00:00Z",
  "currency": "PLN",
  "rows": [{"brand": "A", "value": "200.00"}, {"brand": "B", "value": "130.00"}],
  "total": "330.00"
}
```

## Flow through objects

Names below describe the local flow. The two triggers are independent.

| Step | Layer and object | Input → output | Error or side effect |
|---|---|---|---|
| B1 | Airflow DAG → PySpark transform | Orders and versions → historical items in Gold | Missing or duplicate version aborts publication (BR-01). |
| B2 | Snapshot publisher | Validated Gold → Parquet and manifest | On failure leave current unchanged (BR-03). |
| F1 | AnalysisForm.onSubmit → useAnalysisFacade.run → AnalysisRepository.run | Form → structured request | Show loading and retain draft on failure. |
| F2 | FastAPI route → AnalysisService.run_analysis | DTO and trusted caller → application input | Reject invalid structure and unauthenticated caller. |
| F3 | AnalysisService role check → domain.resolve | Metric, grouping and dates → authorized logical plan | Deny access or unsupported grouping before execution (BR-02, BR-04). |
| F4 | AnalysisService → SnapshotReader.get_published → manifest adapter | Published pointer → pinned snapshot | Missing snapshot returns unavailable (BR-03, BR-05). |
| F5 | QueryExecutor.execute → DuckDbQueryExecutor.execute | Plan and snapshot → grouped exact values | A read failure produces an error. No write or refresh. |
| F6 | Response mapper → facade → chart and table | Result → one shared set of rows and provenance | Empty rows display an empty state (BR-05). |

**State ownership.** React keeps the editable filters in workspace state and the server response in RTK Query. Both result components receive the same response via the facade. A result remains labeled with the filters used to obtain it. Python application services own orchestration, domain policies own metric validation, and the DuckDB adapter binds filter values to parameters. The pipeline runs independently of HTTP.

## Acceptance criteria and scenarios

The criteria describe behavior. Each scenario supplies a concrete way to prove it. The delivery matrix below identifies the executable checks.

| Criterion | Rule | Outcome |
|---|---|---|
| AC-01 | BR-01 | Historical prices and qualifying statuses determine the amounts. |
| AC-02 | BR-02 | Only records inside the local period and selected currency contribute. |
| AC-03 | BR-03 | A failed publication preserves the last valid snapshot for readers. |
| AC-04 | BR-04 | A forbidden request stops before executor invocation. |
| AC-05 | BR-05 | A valid empty period and a missing published snapshot have distinct responses. |
| AC-06 | BR-01, BR-03 | The chart and table show the same values and identify the published version. |
| AC-07 | BR-02 | An invalid period returns a validation error before execution. |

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
| TS-09 | AC-07 | Start equals exclusive end | Submit the form payload to the API | HTTP 422, zero executor calls | API and service unit |

## Tasks and verification

| Task | Scope | Depends on | Evidence to collect |
|---|---|---|---|
| T-01 | Platform contracts and independent fixture in EA-01 | Agreement on rules and wire format | Contract tests for TS-01, TS-02, TS-03 and TS-06 |
| T-02 | Pipeline transform and publisher | T-01 | Integration tests TS-01 and TS-04 |
| T-03 | Application service, route and DuckDB adapter | T-01, use fixture while pipeline is built | Service and adapter tests TS-01–03, TS-05–07 and TS-09 |
| T-04 | React facade, form and result components | T-01 for mock, T-02 and T-03 for integrated run | TS-08 against the published fixture |

No Terraform change is needed for the local slice. Link test paths and CI runs as tasks land. This implementation follows the reviewed Created and Paid rule. Measure end-to-end behavior on the same fixture after integrating the producer and consumers.

## Local delivery

TS-01 through TS-07 and TS-09 are covered in [platform tests](../../../../tests/test_analysis.py). TS-08 is exercised in the [React repository](https://github.com/MichalBoczula/ecommerce-analytics-platform-web) by tests/acceptance/analysis.spec.ts against the pinned platform commit. CI evidence for both PRs lives on KAN-47. Live Entra and ADLS integration remains pending Azure acceptance. The synthetic demo runs with an isolated identity on loopback after Spark stops.
