import json
import shutil
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from ecommerce_analytics_platform.api.app import create_app
from ecommerce_analytics_platform.application.analysis_service import SnapshotUnavailable
from ecommerce_analytics_platform.application.settlement_service import SettlementService
from ecommerce_analytics_platform.domain.analysis import ROLE
from ecommerce_analytics_platform.domain.settlement import SettlementFilters
from ecommerce_analytics_platform.infrastructure.gold import LocalStore
from ecommerce_analytics_platform.infrastructure.settlement import PREFIX, settlement_service
from pipeline.publish import session
from pipeline.settlement import FIXTURES, publish, publish_fixture

URL = "/api/v1/order-cohort-settlements"
REQ = json.loads((FIXTURES / "request.json").read_bytes())
EXPECTED = json.loads((FIXTURES / "expected.json").read_bytes())
ROLES = frozenset({ROLE})
CLOCK = datetime(2026, 12, 4, tzinfo=UTC)


def batch():
    return json.loads((FIXTURES / "C2.json").read_bytes())


def client(service, roles=ROLES):
    app = create_app()
    app.state.settlement_service = service
    app.state.authenticate = lambda _: roles
    return TestClient(app, headers={"Authorization": "Bearer synthetic"})


@pytest.fixture(scope="module")
def spark():
    s = session()
    yield s
    s.stop()


@pytest.fixture(scope="module")
def prior(spark, tmp_path_factory):
    root = tmp_path_factory.mktemp("prior")
    publish_fixture(spark, root, "C1")
    return root


def test_cohort(spark, prior, tmp_path, monkeypatch):
    shutil.copytree(prior, tmp_path, dirs_exist_ok=True)
    svc = settlement_service(LocalStore(tmp_path))
    pinned = svc.reader.get_published()
    api = client(svc)

    def fail(*_):
        raise OSError("interrupted")

    with monkeypatch.context() as m:
        m.setattr("pipeline.settlement.os.replace", fail)
        with pytest.raises(OSError, match="interrupted"):
            publish_fixture(spark, tmp_path)
    assert svc.reader.get_published() == pinned
    publish_fixture(spark, tmp_path)
    publish_fixture(spark, tmp_path)
    with pytest.raises(ValueError, match="Stale"):
        publish_fixture(spark, tmp_path, "C1")
    with pytest.raises(ValueError, match="Conflicting"):
        publish(spark, (FIXTURES / "C1.json").read_bytes(), tmp_path, "C2")
    old = SettlementService(Mock(get_published=lambda: pinned), svc.executor).run(SettlementFilters(**REQ), ROLES)
    assert (old.snapshot_id, old.cohort_order_count, old.confirmed_order_count, old.confirmed_amount) == (
        "C1",
        6,
        4,
        "320.00",
    )
    assert old.invoices.completed == old.invoices.outstanding == 2
    assert api.post(URL, json=REQ).json() == EXPECTED
    eur = api.post(URL, json=dict(REQ, currency="EUR")).json()
    assert (eur["cohort_order_count"], eur["confirmed_amount"]) == (1, "12.34")
    empty = api.post(URL, json=dict(REQ, start_date="2026-10-01", end_date_exclusive="2026-11-01")).json()
    assert empty["cohort_order_count"] == empty["confirmed_order_count"] == 0 and empty["confirmed_amount"] == "0.00"
    assert not any(empty["invoices"].values())
    (tmp_path / PREFIX / "snapshots/C2/orders.parquet").write_bytes(b"bad")
    assert api.post(URL, json=REQ).status_code == 503


@pytest.mark.parametrize(
    ("collection", "field", "value"),
    [
        ("orders", "order_id", "bad"),
        ("orders", "lines", []),
        ("versions", "currency", "EUR"),
        ("versions", "version_id", "f" * 32),
        ("orders", "status", "Unknown"),
        ("invoices", "status", None),
        ("invoices", "status", "Unknown"),
        ("invoices", "order_id", "f" * 32),
        ("payments", "order_id", "f" * 32),
        ("payments", "status", "refunded"),
        ("payments", "currency", "EUR"),
        ("payments", "amount_minor", 0),
        ("payments", "amount_minor", True),
        ("payments", "amount_minor", 1.2),
        ("payments", "amount_minor", 2**63),
        ("orders", "order_id", "duplicate"),
        ("versions", "version_id", "duplicate"),
        ("payments", "order_id", "duplicate"),
        ("payments", "payment_id", "duplicate"),
        ("invoices", "order_id", "duplicate"),
        ("invoices", "invoice_id", "duplicate"),
        ("exports", "batch_id", "other"),
        ("exports", "complete", False),
        ("exports", "row_count", 0),
        ("exports", "start", "2026-12-05T10:00:00Z"),
        ("exports", "end", "invalid"),
        ("payments", "drop", None),
    ],
)
def test_rejected(prior, collection, field, value):
    b = batch()
    if field == "drop":
        del b[collection]
    else:
        row = b[collection]["payments" if collection == "exports" else 0]
        row[field] = b[collection][1][field] if value == "duplicate" else value
    with pytest.raises(ValueError):
        publish(None, json.dumps(b).encode(), prior, "invalid")
    assert settlement_service(LocalStore(prior)).reader.get_published().snapshot_id == "C1"


def report(spark, b, root):
    for k, w in b["exports"].items():
        w["row_count"] = len(b[k])
    publish(spark, json.dumps(b).encode(), root, "test", clock=CLOCK)
    return client(settlement_service(LocalStore(root)))


def test_reconciliation(spark, tmp_path):
    b = batch()
    p = b["payments"]
    b["orders"][0]["status"] = "Created"
    p[0]["order_id"] = p[0]["order_id"].replace("-", "")
    p[0]["amount_minor"] = p[1]["amount_minor"] = 2**63 - 1
    p[2]["status"] = "created"
    p[3]["status"] = "canceled"
    p[4]["status"] = "failed"
    p[6].update(status="succeeded", amount_minor=42)
    api = report(spark, b, tmp_path)
    r = api.post(URL, json=REQ).json()
    assert (r["cohort_order_count"], r["confirmed_order_count"], r["confirmed_amount"]) == (
        6,
        2,
        "184467440737095516.14",
    )
    assert r["invoices"]["completed"] == r["invoices"]["missing"] == 1
    assert {w["code"]: w["order_count"] for w in r["warnings"]} == dict(
        created_with_confirmation=1,
        paid_without_confirmation=3,
        cancelled_with_confirmation=1,
        invoice_without_confirmation=1,
        amount_mismatch=2,
    )
    assert not api.post(URL, json=dict(REQ, currency="EUR")).json()["warnings"]
    assert not api.post(URL, json=dict(REQ, start_date="2026-12-01", end_date_exclusive="2026-12-02")).json()[
        "warnings"
    ]


def test_complete_unpaid(spark, tmp_path):
    b = batch()
    b.update(payments=[], invoices=[])
    r = report(spark, b, tmp_path).post(URL, json=REQ).json()
    assert r["cohort_order_count"] == 6 and r["confirmed_order_count"] == 0 and r["confirmed_amount"] == "0.00"


def test_access_and_input():
    svc = SettlementService(Mock(), Mock())
    api = client(svc)
    assert api.post(URL, json=REQ, headers={"Authorization": ""}).status_code == 401
    assert client(svc, frozenset()).post(URL, json=REQ).status_code == 403
    for patch in [
        dict(start_date="2026-12-01"),
        dict(start_date="0001-01-01"),
        dict(start_date=0),
        dict(start_date="20261101"),
        dict(group_by="brand"),
        dict(currency="USD"),
    ]:
        assert api.post(URL, json=REQ | patch).status_code == 422
    svc.reader.get_published.assert_not_called()
    svc.executor.summarize.assert_not_called()
    svc.reader.get_published.side_effect = SnapshotUnavailable
    response = api.post(URL, json=REQ)
    assert response.status_code == 503 and set(response.json()) == {"detail"}
