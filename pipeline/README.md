# Synthetic order items

Install Java 21 and uv. From the repo root run `uv run --locked --group pipeline python -m pipeline.publish`. The job joins nested order lines to unique versions and writes an immutable Parquet file under .gold/snapshots. One writer replaces current.json atomically on the same local filesystem after validation. A new run creates a fresh version and replaces the active dataset. Existing IDs cannot be overwritten. For a disposable demo remove .gold after stopping readers.

The manual Airflow 3 DAG in dags requires the standard provider, Java and uv on its worker. Set ANALYTICS_CHECKOUT and ANALYTICS_GOLD_ROOT to absolute paths. CI exercises the DAG in a separate environment. The publisher accepts small synthetic JSON batches. Live connectors, Delta and Azure publication are future work.
