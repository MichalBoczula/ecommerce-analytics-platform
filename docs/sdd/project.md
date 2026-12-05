# E-commerce Analytics | Project baseline

Draft for [KAN-45](https://majk-in-clouds.atlassian.net/browse/KAN-45) after the [EA-0 setup](https://majk-in-clouds.atlassian.net/browse/KAN-44). A business user should be able to inspect a metric, adjust the query and reproduce the result on a known snapshot.

| Boundary | Implemented in EA-0 | Proposed direction |
|---|---|---|
| [Platform](../../README.md) | Python 3.12, uv, FastAPI liveness, pytest and Ruff | Thin routes, application service methods, domain policies and typed ports implemented by infrastructure. Follow the service pattern from [Users](https://github.com/MichalBoczula/ECommerceStoreUsers). |
| [Pipeline](../../pipeline/README.md) | Documented boundary | Airflow schedules PySpark transformations, Delta tables and independent Parquet exports on ADLS. Local first, Databricks on demand. |
| [Contracts](../../contracts/README.md) | Reserved directory | EA-01 owns Gold v1, technical and business query schemas, logical plan and reference fixture. |
| [React](https://github.com/MichalBoczula/ecommerce-analytics-platform-web) | React 19, TypeScript, Vite, Redux Toolkit, MUI, facade hook, Vitest and Playwright | Feature folders contain domain, state, application, infrastructure and presentation. Add typed API access and RTK Query when a contract exists. |
| [Terraform](https://github.com/MichalBoczula/ecommerce-analytics-platform-terraform) | Pinned AzureRM, formatting and validation | France Central for Azure. Separate GCP state when BigQuery is introduced. |

## Boundaries to preserve

- API maps transport DTOs into application inputs. A service coordinates the operation and depends on domain rules and ports. Domain imports stay independent of FastAPI, Spark and database clients. The composition root selects concrete adapters.
- A React page calls a facade hook. Presentation children receive props and callbacks. Keep local drafts local, share analysis settings through Redux when needed and give fetched results a single owner.
- The batch pipeline owns writes and publication. The analysis service reads one published Gold version through a port. DuckDB is the first execution adapter. BigQuery will consume the same snapshot.
- A model proposes a structured business query. The backend determines permissions, validates the plan and computes the result. Both form and AI paths use the same execution service.
- Keep money exact, pin the business timezone and define the grain of every metric. Audit the snapshot and metric versions without copying personal data into fixtures or logs.

## Ownership and evidence

Shared feature specs live in the platform repo. A web-only or infrastructure-only spec can live in its owning repo. Refer to exact contract revisions in consumer changes. Each repository README and lockfile owns runtime versions and local commands. CI results establish only the checks that actually ran. Deployment and model evaluation have separate evidence.
