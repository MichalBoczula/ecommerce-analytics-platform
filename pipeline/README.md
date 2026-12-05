# Pipeline

Airflow will orchestrate extraction and PySpark transformations. The pipeline will publish a versioned Parquet snapshot for the query API. Keep batch dependencies in a separate environment so starting the API never starts a scheduler or Spark. EA-0 reserves this boundary without a runnable DAG.
