# E-commerce Analytics Platform

The platform owns the Python API, batch pipeline and shared contracts. The [React portal](https://github.com/MichalBoczula/ecommerce-analytics-platform-web) and [Terraform root](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform) live in separate repositories.

## Run locally

Install uv 0.13.9. Use Python 3.12 for the initial distribution.

```sh
uv python install 3.12
uv sync --locked
uv run --locked uvicorn ecommerce_analytics_platform.api.app:create_app --factory
```

Open [liveness](http://localhost:8000/health/live) or [API docs](http://localhost:8000/docs). Liveness checks the HTTP process only. No database, cloud account or analytics dataset is required.

## Verify

```sh
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked --group pipeline pytest
uv build
```

CI also installs the wheel into a clean environment and constructs the application. The src layout keeps tests separate from the distributed package. See [contracts](contracts/) and [pipeline](pipeline/) for the next boundaries. The F-02 manual analysis uses DuckDB.

## Specification-driven development

Read the [product master](docs/sdd/master.md) and [order value by brand](docs/sdd/features/order-value-by-brand/feature.md). The [SDD guide](docs/sdd/README.md) contains reusable templates.

## Order value demo

Install Java 21 for pipeline tests. Run `uv run --locked --group pipeline python -m scripts.demo` from this checkout and start the React portal in a second terminal. The isolated demo publishes the bundled synthetic S1, stops Spark, then serves on loopback port 8000 with a fixed test analyst. It uses temporary data only. Keep it local. November PLN yields A 200.00, B 130.00 and total 330.00.

The packaged API denies analysis unless configured with ANALYTICS_TENANT_ID and ANALYTICS_API_CLIENT_ID for Entra v2 delegated tokens with access_as_user scope and Analytics.Read app role. Set ANALYTICS_GOLD_ROOT for local snapshots or ANALYTICS_GOLD_CONTAINER_URL for a dedicated Gold container read with managed identity. The reader expects current.json and snapshots/<id>/items.parquet. It validates checksum, row count and types. The small single-file adapter reads up to 128 MiB per request. Cloud identity, publication, browser sign-in and deployment are outside this local delivery.

## Ask AI

The loopback demo uses a deterministic bilingual interpreter with a limited vocabulary. Open Ask AI and try “Porównaj wartość zamówionych pozycji według marki za listopad 2026 w PLN”. Inspect the proposal, edit filters and run it explicitly. The proposal service has no Gold reader or executor. [F-03](docs/sdd/features/interpret-business-question/feature.md) describes the contract and [pilot corpus](contracts/proposals/v1/corpus.json).

The packaged API requires the same delegated access as manual analysis. Interpretation is disabled until ANALYTICS_FOUNDRY_RESOURCE (Azure OpenAI resource name) and ANALYTICS_FOUNDRY_DEPLOYMENT are configured. Choose a deployment supporting [structured Responses](https://learn.microsoft.com/en-us/azure/cognitive-services/openai/chatgpt-quickstart). The adapter uses DefaultAzureCredential, a 15-second SDK timeout, 1024 output tokens and zero SDK retries. The model sees the question and locale. Use questions without personal details. The application audit logger analytics.proposals emits metadata at INFO. Keep HTTP payload logging disabled. Remove deployment configuration and restart to disable model calls. Manual analysis stays available.

Run `uv run --locked python -m scripts.evaluate_proposals` to check the fixed corpus offline. Add `--live` explicitly to send 20 synthetic questions to a configured Azure deployment with an authorized identity, which incurs model costs. The report compares structured results with frozen Warsaw dates. Live acceptance requires 9/10 per language and zero false ready responses. This pilot is small, and a schema-valid interpretation can still misread intent. Review each proposal before running it. The demo and CI use no live model.

## Settlement report

The loopback demo also publishes C2 and stops Spark before serving the manual settlement endpoint. In the portal choose Payments & invoices. November 2026 in PLN yields six eligible orders, five confirmations for 400.00 PLN, two completed invoices and three outstanding. See the [specification](docs/sdd/features/order-cohort-settlement/feature.md) and [contract examples](contracts/order-settlement/v1/).

For a standalone replay on a POSIX host with Java 21, use a fresh directory.

```sh
uv run --locked --group pipeline python -m pipeline.settlement --root .gold --fixture C1
uv run --locked --group pipeline python -m pipeline.settlement --root .gold --fixture C2
```

The Airflow DAG publish_synthetic_settlement runs the same C2 command. The fixtures use fixed synthetic observation and publication times. Replay of the same current version is idempotent. The publisher checks the declared export windows and counts, validates joins in memory for small inputs and uses Spark for grouping and joining. A file lock serializes pointer replacement on one host. A failed refresh leaves the previous pointer. To repeat the C1 to C2 exercise use a fresh root. Gold lives under order-settlement/v1, with current.json and snapshots/<id>/{manifest.json,orders.parquet}. The API uses the existing local or Azure reader configuration and checks the manifest, checksum, grain and schema. It reads a maximum of 128 MiB per snapshot into memory per request. Store access must be limited to trusted publishers. Live extraction, ADLS writes, distributed concurrency and operational rollback remain part of F-01 and T-05.
