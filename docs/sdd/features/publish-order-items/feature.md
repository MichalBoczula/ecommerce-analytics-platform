# F-01 | Publish a recoverable order items snapshot

Specification accepted, implementation pending · [KAN-48](https://majk-in-clouds.atlassian.net/browse/KAN-48) · [Product master](../../master.md) · Consumer [F-02](../order-value-by-brand/feature.md)

## Outcome and boundaries

As the pipeline operator, I want to refresh the data used by the brand ranking and restore a previous version when necessary. An analyst already running a query must finish on the version originally selected. This feature targets Azure France Central with a local equivalent for CI. It extends the [synthetic publisher](../../../../pipeline/publish.py) and the [single-task DAG](../../../../pipeline/dags/order_items.py) delivered for F-02.

Start with one complete batch of orders and historical product versions from the Orders domain. Reuse the existing synthetic input in tests and add a read-only MongoDB exporter behind a port. Include Bronze, Silver, Gold and a manual publication workflow. Additional domains, CDC, incremental processing, model calls and other clouds remain separate features. A live deployment requires a later environment review. F-02 keeps its existing API, React workflow and result contract.

## Rules and ownership

| ID | Master | Rule |
|---|---|---|
| BR-01 | MR-01 | Extract orders and versions from a consistent source view. Preserve UTC instants, status, quantity, currency and exact historical unit price. Include all statuses in Gold. F-02 owns the status filter. |
| BR-02 | MR-01 | One item per order ID and zero-based line index within a full snapshot. Reject missing or duplicate versions, duplicate order IDs, invalid quantities, unsupported currency, prices that require rounding and an unexpectedly empty batch. Reconcile input line count and output count. |
| BR-03 | MR-02 | One batch owns immutable inputs and a stable ID across task retries. A published version is immutable. Replaying an already committed batch leaves the active pointer unchanged, including after a later publication. |
| BR-04 | MR-02 | Capture the pointer generation at run start. Publish by conditional replacement only after candidate verification. A competing change, including rollback, invalidates the captured generation. Readers resolve the pointer once. |
| BR-05 | MR-02, MR-04 | Failure preserves the last complete version. Without a first publication the query API reports unavailable. An operator can explicitly restore a retained version after revalidation. |
| BR-06 | MR-03 | Only the publisher writes published Gold. The query identity reads the published container only. Keep staging, Bronze and Silver private. |

## Contracts and technical choices

| Boundary | Producer → consumer | Contract |
|---|---|---|
| Source → Bronze | Orders exporter → PySpark | Versioned projection of order ID, created time, status, ordered lines and version ID, brand, price and currency. Consistent export of both collections in one read-only snapshot transaction where supported. Otherwise require a source-owned immutable export. Abort when neither is available. No customer identifiers. |
| Bronze → Silver | Batch manifest → transform | Batch ID, extraction time, source contract revision, artifact hashes and counts. Seal the manifest after both exports complete. Retry uses the sealed batch. |
| Silver → Gold | PySpark → candidate validator | Normalized orders and versions in Delta, pinned table versions per batch. Export an independent single Parquet from the joined Gold version. Keep the F-02 column types and 128 MiB reader limit. |
| Publication → API | Publisher → PublishedReader | [Manifest v1](../../../../contracts/order-value/v1/manifest.schema.json) and [columns](../../../../contracts/order-value/v1/gold.columns.json). Keep current.json and snapshots/<id>/items.parquet compatible. Store provenance, pointer generation and publication history separately. |

## Task dependencies and objects

The existing DAG has one task. The proposed DAG below uses independent validations after the input batch is sealed. Arrows express prerequisites for successful downstream execution. Airflow passes artifact references and IDs between tasks.

```mermaid
flowchart TD
    extract["Seal Bronze batch"] --> orders["Validate orders"]
    extract --> versions["Validate versions"]
    orders --> build["Build Silver and Gold"]
    versions --> build
    build --> check["Verify Parquet"]
    check --> publish["Publish pointer"]
```

| Step | Object and layer | Input → output | Failure behavior |
|---|---|---|---|
| 1 | Airflow → BatchService.capture → OrdersExporter | Run ID and initial pointer generation → sealed Bronze batch | Reuse sealed inputs. Discard incomplete attempts before retry. |
| 2 | OrderPolicy.validate and VersionPolicy.validate | Sealed batch → two validation reports | Either failure stops the join. Retry transient IO only. |
| 3 | SparkTransform.build | Valid inputs → versioned Silver and Gold, candidate Parquet | Reject join loss or multiplication. Keep candidates separate per run. |
| 4 | CandidateValidator.verify | Candidate → validated manifest | Verify types, size, checksum and counts through the consumer reader. |
| 5 | PublicationService.commit → SnapshotStore | Verified candidate and original generation → current.json | Create immutable files first. Conditional create for initial publication, compare-and-set for replacement. On uncertain outcome read back the pointer and reconcile. Never blindly overwrite. |
| 6 | AnalysisService → PublishedReader | Pointer → pinned immutable bytes | Existing F-02 contract, including HTTP 503 when no snapshot is available. |

Rollback is a separate manual operation. Verify the retained target, record the operator and reason, then conditionally replace the pointer against its observed generation. Preserve the target's original publication timestamp and record rollback time separately. Use a fresh generation for every pointer update even when restoring an earlier ID. Start with one active DAG run. Retain all validated snapshots for the small demo until a separate cleanup policy protects active readers.

## Acceptance and scenarios

All scenarios below are planned for F-01. Existing F-02 tests provide regression evidence for the synthetic path.

| Criterion | Rule | Scenario | Given → when → then | Level |
|---|---|---|---|---|
| AC-01 | BR-01, BR-02 | TS-01 | Reference batch → refresh and stop Spark → five Gold lines and November A 200.00, B 130.00, total 330.00 PLN in F-02. | Spark, DuckDB and Playwright · MAC-01 |
| AC-02 | BR-01 | TS-02 | Source changes between reads → export → one consistent view or abort before sealing. | MongoDB replica set integration |
| AC-03 | BR-02, BR-05 | TS-03 | S1 current → missing version, duplicate, invalid amount or empty S2 → fail quality checks and preserve S1. | Parameterized pipeline tests · MAC-02 |
| AC-04 | BR-03 | TS-04 | S1 committed, S2 current → retry S1 → no duplicates and S2 stays current. | Store integration |
| AC-05 | BR-04 | TS-05 | Two writers capture one generation → commit concurrently → exactly one wins. Repeat with no initial pointer and with rollback to an earlier ID. | Local and Azure adapter contract |
| AC-06 | BR-04, BR-05 | TS-06 | Reader pins S1 → publish S2 → existing read returns S1 and next read returns S2. Inject failures before and after pointer write and reconcile. | Failure injection · MAC-02 |
| AC-07 | BR-05 | TS-07 | S2 current → restore valid S1 → report identifies S1. Corrupt target leaves S2 untouched. First refresh failure yields HTTP 503. | Operator and API integration |
| AC-08 | BR-06 | TS-08 | Query identity → read published Gold, attempt staging read and pointer write → only published read succeeds. | Azure environment acceptance |

## Delivery after review

| Task | Scope | Depends on | Verification |
|---|---|---|---|
| T-01 | Platform source contract, fixture and MongoDB exporter | Confirm source consistency mechanism and BSON mappings | TS-02 |
| T-02 | Platform DAG, Delta transformations and candidate checks | T-01 contract | TS-01, TS-03 and DAG dependency tests |
| T-03 | Local and ADLS stores, conditional publication, replay and rollback | Manifest contract | TS-04–07 with failure injection |
| T-04 | Terraform for separate private staging and published storage, scoped roles | Agreed environment and identities | Review plan then TS-08 in Azure |
| T-05 | Integrated evidence and operator instructions | T-01–03 locally, T-04 for cloud verification | Reuse F-02 Playwright and record run ID, snapshot, counts, timings and failures |

Open decisions for review include support for a consistent read on the deployed MongoDB service and the operator identity for rollback. Local CI cannot establish live Azure role assignments. Capture cloud evidence separately. No implementation or provisioning is part of this specification PR.
