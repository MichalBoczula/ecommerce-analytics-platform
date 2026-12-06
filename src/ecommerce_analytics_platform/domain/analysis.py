from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

METRIC = "ordered_item_value"
ROLE = "Analytics.Read"
ZONE = ZoneInfo("Europe/Warsaw")


@dataclass(frozen=True)
class MetricDefinition:
    metric: str
    revision: str
    grouping: tuple[str, ...]
    currencies: tuple[str, ...]
    statuses: tuple[str, str]
    description: str


ORDER_VALUE = MetricDefinition(
    METRIC,
    "v1",
    ("brand",),
    ("PLN", "EUR"),
    ("Created", "Paid"),
    "Sum of quantity times historical unit price per order item",
)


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
    statuses: tuple[str, str] = ORDER_VALUE.statuses
    revision: str = ORDER_VALUE.revision


def resolve(request: AnalysisInput) -> LogicalPlan:
    if (
        request.metric != ORDER_VALUE.metric
        or request.group_by != ORDER_VALUE.grouping
        or request.currency not in ORDER_VALUE.currencies
    ):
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
