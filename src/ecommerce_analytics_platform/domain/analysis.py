from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

METRIC = "ordered_item_value"
ROLE = "Analytics.Read"
ZONE = ZoneInfo("Europe/Warsaw")


class InvalidAnalysis(ValueError):
    pass


class AccessDenied(Exception):
    pass


@dataclass(frozen=True)
class AnalysisInput:
    metric: str
    group_by: tuple[str, ...]
    currency: str
    start_date: date
    end_date_exclusive: date


@dataclass(frozen=True)
class LogicalPlan:
    start: datetime
    end: datetime
    currency: str
    statuses: tuple[str, str] = ("Created", "Paid")
    revision: str = "v1"


def resolve(request: AnalysisInput) -> LogicalPlan:
    if request.metric != METRIC or request.group_by != ("brand",) or request.currency not in {"PLN", "EUR"}:
        raise InvalidAnalysis("Unsupported metric, grouping or currency")
    if request.start_date >= request.end_date_exclusive:
        raise InvalidAnalysis("Start must precede the exclusive end")
    try:
        start, end = (
            datetime.combine(day, time.min, ZONE).astimezone(UTC)
            for day in (request.start_date, request.end_date_exclusive)
        )
    except OverflowError as exc:
        raise InvalidAnalysis("Date outside supported range") from exc
    return LogicalPlan(start, end, request.currency)


@dataclass(frozen=True)
class BrandValue:
    brand: str
    value: Decimal
