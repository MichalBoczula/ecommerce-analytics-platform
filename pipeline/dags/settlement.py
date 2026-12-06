"""Manual Airflow 3 DAG. Worker needs the checkout, uv and Java 21."""

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

with DAG("publish_synthetic_settlement", schedule=None, catchup=False, max_active_runs=1) as dag:
    BashOperator(
        task_id="publish",
        bash_command='set -eu; cd "${ANALYTICS_CHECKOUT:?}"; '
        'uv run --locked --group pipeline python -m pipeline.settlement --root "${ANALYTICS_GOLD_ROOT:?}"',
    )
