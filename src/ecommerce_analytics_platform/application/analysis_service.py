from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Protocol

from ecommerce_analytics_platform.domain.analysis import (
    ROLE,
    AccessDenied,
    AnalysisInput,
    BrandValue,
    LogicalPlan,
    resolve,
)


class SnapshotUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    snapshot_id: str
    published_at: datetime
    parquet: bytes
    row_count: int


class SnapshotReader(Protocol):
    def get_published(self) -> Snapshot: ...


class QueryExecutor(Protocol):
    def execute(self, plan: LogicalPlan, snapshot: Snapshot) -> tuple[BrandValue, ...]: ...


@dataclass(frozen=True)
class AnalysisResult:
    snapshot_id: str
    published_at: datetime
    metric_revision: str
    rows: tuple[BrandValue, ...]
    total: Decimal


@dataclass
class AnalysisService:
    reader: SnapshotReader
    executor: QueryExecutor

    def run_analysis(self, request: AnalysisInput, roles: frozenset[str]) -> AnalysisResult:
        if ROLE not in roles:
            raise AccessDenied
        plan = resolve(request)
        snapshot = self.reader.get_published()
        rows = self.executor.execute(plan, snapshot)
        with localcontext() as ctx:
            ctx.prec = 50
            total = sum((row.value for row in rows), Decimal("0.00"))
        return AnalysisResult(snapshot.snapshot_id, snapshot.published_at, plan.revision, rows, total)
