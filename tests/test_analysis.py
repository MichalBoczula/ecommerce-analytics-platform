import json
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from ecommerce_analytics_platform.api.app import create_app
from ecommerce_analytics_platform.application.analysis_service import AnalysisService
from ecommerce_analytics_platform.domain.analysis import ROLE, AccessDenied, AnalysisInput, InvalidAnalysis
from ecommerce_analytics_platform.infrastructure.gold import DuckDbQueryExecutor, LocalStore, PublishedReader
from pipeline.publish import Batch, publish, session

CONTRACT = Path("contracts/order-value/v1")
URL = "/api/v1/analyses"
REQ = json.loads((CONTRACT / "request.json").read_bytes())
SOURCE = (CONTRACT / "source.json").read_bytes()
EXPECTED = json.loads((CONTRACT / "expected.json").read_bytes())


@pytest.fixture(scope="module")
def spark():
    value = session()
    yield value
    value.stop()


@pytest.fixture(scope="module")
def gold(spark, tmp_path_factory):
    root = tmp_path_factory.mktemp("gold")
    publish(spark, Batch.model_validate_json(SOURCE), root, "S1")
    return root


def client(root, roles=(ROLE,), executor=None):
    app = create_app()
    app.state.analysis_service = AnalysisService(PublishedReader(LocalStore(root)), executor or DuckDbQueryExecutor())
    app.state.authenticate = lambda _: frozenset(roles)
    return TestClient(app, headers={"Authorization": "Bearer test"})


def run(root, **overrides):
    return client(root).post(URL, json=REQ | overrides)


def test_ts01_history_and_status(gold):
    response = run(gold)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data.pop("published_at")
    assert data == EXPECTED


def test_ts02_ts03_boundaries_and_currency(spark, tmp_path):
    src = json.loads(SOURCE)
    src["orders"][0]["created_at"] = "2026-10-31T23:00:00Z"
    src["orders"].extend(
        [
            src["orders"][0] | {"order_id": "before", "created_at": "2026-10-31T22:59:59.999999Z"},
            src["orders"][0] | {"order_id": "eur", "lines": [{"product_version_id": "E", "quantity": 3}]},
        ]
    )
    src["versions"].append({"product_version_id": "E", "unit_price": "0.07", "brand": "A", "currency": "EUR"})
    publish(spark, Batch.model_validate(src), tmp_path, "S1")
    assert run(tmp_path).json()["total"] == "330.00"
    assert run(tmp_path, currency="EUR").json()["total"] == "0.21"
    assert run(tmp_path, start_date="2026-12-01", end_date_exclusive="2027-01-01").json()["total"] == "500.00"


@pytest.mark.parametrize("duplicate", [False, True])
def test_ts04_failed_publication(spark, gold, duplicate):
    batch = Batch.model_validate_json(SOURCE)
    if duplicate:
        batch.versions.append(batch.versions[0])
    else:
        batch.versions.pop(0)
    with pytest.raises(ValueError):
        publish(spark, batch, gold, "S2")
    assert run(gold).json()["snapshot_id"] == "S1"


def test_ts05_denial(tmp_path):
    spy = Mock()
    assert client(tmp_path, (), spy).post(URL, json=REQ).status_code == 403
    spy.execute.assert_not_called()
    assert TestClient(create_app()).post(URL, json=REQ).status_code == 401


def test_ts06_empty(gold):
    response = run(gold, currency="EUR")
    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert response.json()["total"] == "0.00"


def test_ts07_unavailable(tmp_path, gold):
    assert run(tmp_path).status_code == 503
    (tmp_path / "current.json").write_bytes((gold / "current.json").read_bytes())
    folder = tmp_path / "snapshots/S1"
    folder.mkdir(parents=True)
    (folder / "items.parquet").write_bytes(b"bad")
    assert run(tmp_path).status_code == 503


@pytest.mark.parametrize(
    "changes",
    [{"start_date": "2026-12-01"}, {"group_by": ["city"]}, {"currency": "ALL"}, {"metric": "profit"}, {"extra": True}],
)
def test_ts09_invalid(tmp_path, changes):
    spy = Mock()
    assert client(tmp_path, executor=spy).post(URL, json=REQ | changes).status_code == 422
    spy.execute.assert_not_called()


@pytest.mark.parametrize(("roles", "error"), [(frozenset(), AccessDenied), (frozenset({ROLE}), InvalidAnalysis)])
def test_service_guards_before_io(roles, error):
    reader, executor = Mock(), Mock()
    day = date(2026, 11, 1)
    with pytest.raises(error):
        AnalysisService(reader, executor).run_analysis(
            AnalysisInput("ordered_item_value", ("brand",), "PLN", day, day), roles
        )
    reader.get_published.assert_not_called()
    executor.execute.assert_not_called()
