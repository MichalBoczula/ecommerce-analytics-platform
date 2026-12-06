from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from azure.core.exceptions import ResourceNotFoundError

from ecommerce_analytics_platform.application.analysis_service import SnapshotUnavailable
from ecommerce_analytics_platform.domain.analysis import METRIC, AnalysisInput, resolve
from ecommerce_analytics_platform.infrastructure.gold import (
    AzureStore,
    DuckDbQueryExecutor,
    LocalStore,
    PublishedReader,
)
from pipeline.publish import Batch, publish, session


def test_request_pins_s1_while_s2_becomes_current(tmp_path):
    source = Batch.model_validate_json(Path("contracts/order-value/v1/source.json").read_bytes())
    reader = PublishedReader(LocalStore(tmp_path))
    spark = session()
    try:
        publish(spark, source, tmp_path, "S1")
        first = reader.get_published()
        source.orders[0].lines[0].quantity = 3
        publish(spark, source, tmp_path, "S2")
        second = reader.get_published()
    finally:
        spark.stop()
    plan = resolve(AnalysisInput(METRIC, ("brand",), "PLN", date(2026, 11, 1), date(2026, 12, 1)))
    executor = DuckDbQueryExecutor()
    assert (first.snapshot_id, second.snapshot_id) == ("S1", "S2")
    assert executor.execute(plan, first)[0].value == 200
    assert executor.execute(plan, second)[0].value == 300
    container = Mock()

    def download(key, offset, length):
        blob = Mock()
        blob.readall.return_value = (tmp_path / key).read_bytes()[offset : offset + length]
        return blob

    container.download_blob.side_effect = download
    assert PublishedReader(AzureStore(container)).get_published() == second


def test_missing_blob_maps_to_unavailable():
    container = Mock()
    container.download_blob.side_effect = ResourceNotFoundError()
    with pytest.raises(SnapshotUnavailable):
        PublishedReader(AzureStore(container)).get_published()


def test_warsaw_dst_adjusts_utc_bounds():
    plan = resolve(AnalysisInput(METRIC, ("brand",), "PLN", date(2026, 10, 25), date(2026, 10, 26)))
    assert (plan.end - plan.start).total_seconds() == 25 * 3600
