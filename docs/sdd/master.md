# E-commerce Analytics Platform | Product specification

Status **Product scope reviewed, F-02 local slice merged, F-01 specification accepted, F-03 local implementation merged, F-04 local implementation merged, TF-01 specification in review** · Owner **Analytics platform** · [KAN-46](https://majk-in-clouds.atlassian.net/browse/KAN-46) · [SDD guide](README.md)

## Product outcome

A commerce analyst can compare store performance across periods and brands, inspect how a number was calculated and repeat the analysis on a known version of the data. The first release answers a concrete question. Which brands led by the value of items ordered in November, in PLN? A later release lets the analyst ask the same question in Polish or English and edit the interpreted filters before running it.

**Setup baseline.** EA-0 delivered FastAPI liveness, a React workspace with two selectable modes and a Terraform configuration that validates. F-02 adds a local synthetic publisher and connected manual analysis in [KAN-47](https://majk-in-clouds.atlassian.net/browse/KAN-47). F-03 adds local bilingual proposals and an optional Foundry adapter. Live ingestion, model evaluation and cloud deployment remain future work. The sections below specify target behavior. [EA-0](https://majk-in-clouds.atlassian.net/browse/KAN-44) records the setup evidence.

## Phase 1 · Azure MVP

Azure France Central is the only cloud target for this release. Local development and CI use synthetic fixtures. DuckDB is the query engine in both environments. Provisioning, credentials, tests and release approval are independent of any second cloud. EA-12 is the Azure acceptance milestone.

## High-level design for Azure

Two independent triggers meet at a published dataset. The operator refreshes data. The analyst queries a complete version while batch compute can remain stopped.

```mermaid
flowchart TD
    sources["Four commerce domains"] --> batch["Airflow and PySpark"]
    batch --> quality{"Gold checks pass?"}
    quality -->|Yes| publish["Publish snapshot"]
    quality -->|No| retain["Keep previous snapshot"]
    publish --> gold["Gold Parquet on ADLS Gen2"]
    retain --> gold
    gold --> duck["DuckDB"]
    form["React form"] --> service["FastAPI on Azure Container Apps"]
    ai["Ask AI"] --> interpret["Azure Foundry and user confirmation"]
    interpret --> form
    service --> duck
```

If the first publication fails, there is no previous version. The API reports unavailability.

| Repository and owner | Architecture and technology | Boundary |
|---|---|---|
| [Platform API](../../README.md) | Python 3.12, FastAPI, Pydantic. Thin routes call application services, domain policies validate meaning, typed ports isolate adapters. | Owns permissions, the metric catalog, query plans and results. The composition root wires DuckDB for execution and Foundry for interpretation. |
| [Pipeline in platform](../../pipeline/README.md) | Airflow runs extraction and PySpark transformations. Bronze preserves selected source fields. Silver normalizes keys and types. Gold models facts and dimensions. Delta tables are exported to independent Parquet snapshots. | Reads Products from SQL Server and Users, Orders/Invoice and Payments from MongoDB. Separate batch environment. Start with Orders and product versions. |
| [React portal](https://github.com/MichalBoczula/ecommerce-analytics-platform-web) | React 19, TypeScript, Vite, Redux Toolkit, MUI. A facade hook connects presentation components to state and an API adapter. | Owns form drafts and presentation. Chart and table consume one response. |
| [Terraform](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform) | Azure France Central, ADLS Gen2, ACA and identities. Optional Azure Databricks Jobs for batch processing. | Owns resources and access grants. Runtime releases and dataset publication are independent. |

## Shared rules and contract ownership

| ID | Product rule | Owner |
|---|---|---|
| MR-01 | Each metric has one versioned definition with grain, units, relevant clock, permitted groupings and status policy. Use exact money and explicit currency. | Domain and metric catalog |
| MR-02 | Each analysis pins one complete Gold snapshot. A failed refresh leaves the last complete snapshot available. Responses identify the snapshot, publication time and metric revision. | Publisher and analysis service |
| MR-03 | Form and confirmed AI proposals use the same authorization and plan validation. The model proposes structured fields. The backend controls identifiers and computes amounts. | API and application services |
| MR-04 | A valid empty result, invalid input, denied access and unavailable data have distinct outcomes. The portal preserves the user's filters and identifies the outcome. | API contract and React |

[Contracts](../../contracts/README.md) will own the Gold schema and manifest, technical DSL for the builder, business DSL for metric selection, logical plan and OpenAPI. EA-01 defines the first schemas and fixture. The pipeline produces Gold, the API consumes it and the portal consumes OpenAPI. Consumer PRs reference the reviewed contract revision. Source identities are read-only and the API reads published Gold only. Use synthetic data for acceptance tests. Exclude personal data from prompts, fixtures and logs.

## Azure feature index

A feature ID identifies a capability. EA numbers identify delivery tasks. One task can support multiple capabilities. Create a feature file when its behavior is ready for design review.

| ID | Capability | Depends on | Specification |
|---|---|---|---|
| F-01 | Publish a complete dataset and recover from a failed refresh | Source contracts and quality checks | [Feature specification](features/publish-order-items/feature.md) |
| F-02 | Compare ordered item value by brand using the manual builder | Gold contract for development, F-01 for integrated delivery | [Feature specification](features/order-value-by-brand/feature.md) |
| F-03 | Interpret a business question, clarify ambiguity and confirm filters | Metric catalog and the F-02 execution path | [Feature specification](features/interpret-business-question/feature.md) |
| F-04 | Analyze payments and invoice completion for an order cohort | Validated order keys, current payment state and invoice classification | [Feature specification](features/order-cohort-settlement/feature.md) |
| TF-01 | Prepare the Azure DEV foundation | Dedicated state backend for live use, F-01 storage isolation and existing reader contracts | [Terraform specification](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform/blob/272c027fc9edc73462be228b9549e1d79f6f6e16/docs/sdd/features/azure-dev-foundation/feature.md) |

## Azure acceptance across components

| ID | Scope | Scenario and expected outcome | Evidence to collect |
|---|---|---|---|
| MAC-01 | Local vertical slice · F-01, F-02 | Publish S1, stop Spark and run the November fixture from React. The chart and table show A 200.00 and B 130.00 PLN, total 330.00, on S1. | Pipeline integration, API contract and Playwright on one fixture |
| MAC-02 | Recovery · F-01, F-02 | Fail S2 validation during refresh. An in-flight and a subsequent query both use complete S1. With no previous version the portal shows unavailable. | Failure injection and manifest assertions |
| MAC-03 | AI release · F-02, F-03 | Confirm the same plan in the form and Ask AI on S1. Rows and totals match. Ambiguous intent prompts clarification before execution. | PL/EN evaluation and paired E2E tests |
| MAC-04 | Authenticated release · F-02, F-03 | A caller lacking metric access is denied on either path before query execution. | API authorization tests and executor spy |
| MAC-06 | Settlement report · F-01, F-04 | Query November PLN on C1 and C2 after a late confirmation. Cohort size stays six, confirmed amount changes from 320.00 to 400.00, C2 has two completed invoices and three outstanding. | Paired snapshots, invoice reconciliation and React E2E |
| MAC-07 | Azure foundation · TF-01 | First apply creates the reviewed DEV inventory. The query identity reads published Gold, is denied staging read and published write. Repeat plan has zero changes. | Sanitized plan, effective role probes, cleanup and repeat plan |

## Delivery and unresolved decisions

F-02 through F-04 are merged for local synthetic use. F-01 live publication remains pending. [TF-01](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform/blob/272c027fc9edc73462be228b9549e1d79f6f6e16/docs/sdd/features/azure-dev-foundation/feature.md) proposes the first Azure deployment step, an empty storage and hosting foundation with managed identities. Next come browser sign-in, application delivery, then S1 and C2 publication with authenticated portal checks. MAC-07 covers the foundation. Live data and model evaluation require separate evidence. See the Terraform feature for the proposed network and cost decisions.

Start with EA-01 contracts and the small reference fixture. Develop the publisher, manual query service, resolver and React consumer against those contracts. Integrate locally before enabling Azure, Entra ID and Foundry. Benchmark the same PySpark package in Databricks on demand. Explore incremental processing after validating complete refreshes. Use roughly 100 MB of synthetic inputs for the benchmark. Record refresh duration, cost per successful publication, query latency and token usage separately. Numeric budgets await measurement.

F-02 includes Created and Paid and excludes Cancelled. Synthetic full snapshots use decimal prices and positional line keys. Confirm source dates and a stable key before live incremental ingestion. The data owner must profile cross-domain links before live F-04 exports. Refunds, margin and currency conversion await verified data and separate definitions. A change to an MR rule triggers review of every feature referencing its ID. Update affected contracts, scenarios and consumer links in the same change sequence.

## Phase 2 · GCP roadmap

**Deferred until the product owner activates Google Cloud as the second cloud.** January 2027 is an indicative start. The calendar alone triggers no provisioning or delivery task. This phase is outside Azure development, CI, deployment and acceptance. Azure acceptance covers MAC-01 through MAC-04, MAC-06 when the settlement report ships and MAC-07 for the Azure foundation.

| ID | Deferred scope | Activation and evidence |
|---|---|---|
| F-05 | Serve a copy of an approved Azure Gold snapshot through BigQuery. | After GCP activation, EA-13 introduces separate Terraform state, identities and a batch loader. Begin with synthetic data and an independent publication pointer. |
| MR-05 | Identical plans, metric revisions and snapshots yield matching normalized results across adapters. | Applies when the second adapter exists. EA-14 adds GoogleSQL and the BigQuery executor. |
| MAC-05 | Compare ten reference questions for decimals, nulls and ordering on the same snapshot. | Record snapshot IDs, billed bytes and transfer costs in the phase 2 parity report. |
