from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Protocol

from ecommerce_analytics_platform.domain.analysis import ROLE, ZONE, AccessDenied, InvalidAnalysis
from ecommerce_analytics_platform.domain.settlement import SettlementFilters, SettlementResult


@dataclass(frozen=True)
class SettlementSnapshot:
    snapshot_id: str
    published_at: datetime
    first: datetime
    last: datetime
    count: int
    data: bytes


class Reader(Protocol):
    def get_published(self) -> SettlementSnapshot: ...


class Executor(Protocol):
    def summarize(
        self, snapshot: SettlementSnapshot, filters: SettlementFilters, start: datetime, end: datetime
    ) -> SettlementResult: ...


@dataclass
class SettlementService:
    reader: Reader
    executor: Executor

    def run(self, filters: SettlementFilters, roles: frozenset[str]) -> SettlementResult:
        if ROLE not in roles:
            raise AccessDenied
        if filters.start_date >= filters.end_date_exclusive:
            raise InvalidAnalysis("Start must precede the exclusive end")
        try:
            start, end = (
                datetime.combine(day, time.min, ZONE).astimezone(UTC)
                for day in (filters.start_date, filters.end_date_exclusive)
            )
        except OverflowError as exc:
            raise InvalidAnalysis("Date outside supported range") from exc
        return self.executor.summarize(self.reader.get_published(), filters, start, end)
