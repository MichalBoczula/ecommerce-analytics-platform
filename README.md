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
uv run --locked pytest
uv build
```

CI also installs the wheel into a clean environment and constructs the application. The src layout keeps tests separate from the distributed package. See [contracts](contracts/) and [pipeline](pipeline/) for the next boundaries. DuckDB and semantic queries arrive after the first Gold contract.

## Specification-driven development

Read the [product master](docs/sdd/master.md) and [order value by brand](docs/sdd/features/order-value-by-brand/feature.md). The [SDD guide](docs/sdd/README.md) contains reusable templates.
