import hashlib
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal, get_args

import duckdb
from azure.core.exceptions import AzureError
from pydantic import AwareDatetime, Field, model_validator

from ecommerce_analytics_platform.application.analysis_service import SnapshotUnavailable
from ecommerce_analytics_platform.application.settlement_service import SettlementService, SettlementSnapshot
from ecommerce_analytics_platform.domain.settlement import (
    Code,
    Contract,
    Count,
    Exports,
    Key,
    SettlementFilters,
    SettlementResult,
)
from ecommerce_analytics_platform.infrastructure.gold import MAX_BYTES, FileStore

PREFIX = "order-settlement/v1"
Hash = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CODES = get_args(Code)
COLUMNS = {
    "order_id": "VARCHAR",
    "created_at": "TIMESTAMP WITH TIME ZONE",
    "status": "VARCHAR",
    "currency": "VARCHAR",
    "payment_status": "VARCHAR",
    "amount_minor": "BIGINT",
    "invoice": "VARCHAR",
    **dict.fromkeys(CODES, "BOOLEAN"),
}


class Manifest(Contract):
    schema_version: Literal["order-settlement.v1"]
    snapshot_id: Key
    published_at: AwareDatetime
    exports: Exports
    row_count: Count
    sha256: Hash
    source_sha256: Hash

    @model_validator(mode="after")
    def verify(self):
        if self.row_count != self.exports.orders.row_count or any(w.end > self.published_at for _, w in self.exports):
            raise ValueError("Inconsistent manifest")
        return self

    def pin(self, data: bytes) -> SettlementSnapshot:
        if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != self.sha256:
            raise SnapshotUnavailable
        return SettlementSnapshot(
            self.snapshot_id,
            self.published_at,
            min(w.start for _, w in self.exports),
            max(w.end for _, w in self.exports),
            self.row_count,
            data,
        )


class SettlementReader:
    def __init__(self, store: FileStore):
        self.store = store

    def get_published(self) -> SettlementSnapshot:
        try:
            pointer = self.store.read(f"{PREFIX}/current.json", 8192)
            if len(pointer) > 8192:
                raise SnapshotUnavailable
            m = Manifest.model_validate_json(pointer)
            base = f"{PREFIX}/snapshots/{m.snapshot_id}"
            if self.store.read(f"{base}/manifest.json", 8192) != pointer:
                raise SnapshotUnavailable
            return m.pin(self.store.read(f"{base}/orders.parquet", MAX_BYTES))
        except (AzureError, OSError, ValueError) as exc:
            raise SnapshotUnavailable from exc


CHECK = """SELECT count(*), count(DISTINCT try_cast(order_id AS UUID)),
 count(*) FILTER (WHERE (
   isfinite(created_at) AND status IN ('Paid','Created','Cancelled') AND currency IN ('PLN','EUR')
   AND ((payment_status IS NULL AND amount_minor IS NULL) OR
        (payment_status IN ('created','pending','succeeded','failed','canceled') AND amount_minor>0))
   AND invoice IN ('completed','missing','generating','failed')
   AND created_with_confirmation=(status='Created' AND confirmed)
   AND paid_without_confirmation=(status='Paid' AND NOT confirmed)
   AND cancelled_with_confirmation=(status='Cancelled' AND confirmed)
   AND invoice_without_confirmation=(eligible AND NOT confirmed AND invoice='completed')
   AND amount_mismatch IS NOT NULL AND (NOT amount_mismatch OR (eligible AND payment_status IS NOT NULL))
 ) IS NOT TRUE) FROM cohort"""


@contextmanager
def validated(snapshot: SettlementSnapshot):
    try:
        with TemporaryDirectory() as tmp, duckdb.connect(config={"threads": 1, "memory_limit": "256MB"}) as db:
            path = Path(tmp) / "orders.parquet"
            path.write_bytes(snapshot.data)
            db.execute("CREATE TEMP TABLE orders AS SELECT * FROM read_parquet(?)", [str(path)])
            db.execute("SET enable_external_access=false")
            if {r[0]: r[1] for r in db.execute("DESCRIBE orders").fetchall()} != COLUMNS:
                raise SnapshotUnavailable
            db.execute("""CREATE TEMP VIEW cohort AS SELECT *, status!='Cancelled' AS eligible,
                coalesce(payment_status='succeeded',false) AS confirmed FROM orders""")
            if db.execute(CHECK).fetchone() != (snapshot.count, snapshot.count, 0):
                raise SnapshotUnavailable
            yield db
    except (duckdb.Error, OSError, ValueError) as exc:
        raise SnapshotUnavailable from exc


STATES = ("completed", "missing", "generating", "failed")
QUERY = (
    """SELECT count(*) FILTER (WHERE eligible), count(*) FILTER (WHERE eligible AND confirmed),
 coalesce(sum(amount_minor::DECIMAL(38,0)) FILTER (WHERE eligible AND confirmed),0), """
    + ", ".join(
        [f"count(*) FILTER (WHERE eligible AND confirmed AND invoice='{s}')" for s in STATES]
        + [f"count(*) FILTER (WHERE {code})" for code in CODES]
    )
    + " FROM cohort WHERE currency=? AND created_at>=? AND created_at<?"
)


class SettlementExecutor:
    def summarize(
        self, snapshot: SettlementSnapshot, filters: SettlementFilters, start: datetime, end: datetime
    ) -> SettlementResult:
        with validated(snapshot) as db:
            cohort, confirmed, minor, *counts = db.execute(QUERY, [filters.currency, start, end]).fetchone()
            major, cents = divmod(int(minor), 100)
            if int(minor) >= 10**38:
                raise SnapshotUnavailable
            return SettlementResult(
                **filters.model_dump(),
                metric_revision="v1",
                snapshot_id=snapshot.snapshot_id,
                published_at=snapshot.published_at,
                source_window_start=snapshot.first,
                source_window_end=snapshot.last,
                cohort_order_count=cohort,
                confirmed_order_count=confirmed,
                confirmed_amount=f"{major}.{cents:02d}",
                invoices=dict(zip(STATES, counts[:4], strict=True), outstanding=sum(counts[1:4])),
                warnings=[dict(code=c, order_count=n) for c, n in zip(CODES, counts[4:], strict=True) if n],
            )


def settlement_service(store: FileStore) -> SettlementService:
    return SettlementService(SettlementReader(store), SettlementExecutor())
