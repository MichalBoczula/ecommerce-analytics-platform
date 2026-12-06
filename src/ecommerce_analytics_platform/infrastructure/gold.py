import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, Protocol

import duckdb
from azure.core.exceptions import AzureError
from azure.storage.blob import ContainerClient
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ecommerce_analytics_platform.application.analysis_service import Snapshot, SnapshotUnavailable
from ecommerce_analytics_platform.domain.analysis import BrandValue, LogicalPlan

MAX_BYTES = 128 * 1024 * 1024
COLUMNS = {
    "order_id": "VARCHAR",
    "line_index": "INTEGER",
    "product_version_id": "VARCHAR",
    "created_at": "TIMESTAMP WITH TIME ZONE",
    "status": "VARCHAR",
    "brand": "VARCHAR",
    "quantity": "INTEGER",
    "unit_price": "DECIMAL(18,2)",
    "currency": "VARCHAR",
}


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["order-items.v1"]
    snapshot_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    published_at: AwareDatetime
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    row_count: int = Field(ge=0, strict=True)


class FileStore(Protocol):
    def read(self, key: str, limit: int) -> bytes: ...


class LocalStore:
    def __init__(self, root: Path):
        self.root = root

    def read(self, key: str, limit: int) -> bytes:
        with (self.root / key).open("rb") as stream:
            return stream.read(limit + 1)


class AzureStore:
    def __init__(self, container: ContainerClient):
        self.container = container

    def read(self, key: str, limit: int) -> bytes:
        return self.container.download_blob(key, offset=0, length=limit + 1).readall()


class PublishedReader:
    def __init__(self, store: FileStore):
        self.store = store

    def get_published(self) -> Snapshot:
        try:
            pointer = self.store.read("current.json", 4096)
            if len(pointer) > 4096:
                raise SnapshotUnavailable
            manifest = Manifest.model_validate_json(pointer)
            data = self.store.read(f"snapshots/{manifest.snapshot_id}/items.parquet", MAX_BYTES)
            if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != manifest.sha256:
                raise SnapshotUnavailable
            return Snapshot(manifest.snapshot_id, manifest.published_at, data, manifest.row_count)
        except (OSError, ValueError, AzureError) as exc:
            raise SnapshotUnavailable from exc


class DuckDbQueryExecutor:
    def execute(self, plan: LogicalPlan, snapshot: Snapshot) -> tuple[BrandValue, ...]:
        try:
            with TemporaryDirectory() as tmp, duckdb.connect(config={"threads": 1, "memory_limit": "256MB"}) as db:
                path = Path(tmp) / "items.parquet"
                path.write_bytes(snapshot.parquet)
                db.execute("CREATE TEMP TABLE items AS SELECT * FROM read_parquet(?)", [str(path)])
                db.execute("SET enable_external_access=false")
                columns = {row[0]: row[1] for row in db.execute("DESCRIBE items").fetchall()}
                if columns != COLUMNS or db.execute("SELECT count(*) FROM items").fetchone()[0] != snapshot.row_count:
                    raise SnapshotUnavailable
                rows = db.execute(
                    """SELECT brand,sum(unit_price::DECIMAL(38,2)*quantity) AS amount
                                   FROM items WHERE status IN (?,?) AND currency=? AND created_at>=? AND created_at<?
                                   GROUP BY brand ORDER BY amount DESC,brand ASC""",
                    [*plan.statuses, plan.currency, plan.start, plan.end],
                ).fetchall()
                return tuple(BrandValue(*row) for row in rows)
        except (duckdb.Error, OSError) as exc:
            raise SnapshotUnavailable from exc
