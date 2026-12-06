from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from ecommerce_analytics_platform.domain.analysis import METRIC, ZONE, AnalysisInput, resolve

type FieldName = Literal["metric", "group_by", "period", "currency"]
type Reason = Literal[
    "metric_unavailable", "grouping_unavailable", "period_unavailable", "currency_unavailable", "constraint_unavailable"
]
type Locale = Literal["pl-PL", "en-GB"]


@dataclass(frozen=True)
class Intent:
    metric: Literal["ordered_item_value", "ambiguous", "missing", "unsupported"]
    grouping: Literal["brand", "missing", "unsupported"]
    period: Literal["month", "previous", "missing", "unsupported"]
    year: int | None
    month: int | None
    currency: Literal["PLN", "EUR", "missing", "unsupported"]
    extra_constraint: bool


@dataclass(frozen=True)
class Ready:
    candidate: AnalysisInput
    revision: str


@dataclass(frozen=True)
class Clarify:
    fields: tuple[FieldName, ...]


@dataclass(frozen=True)
class Unsupported:
    reason: Reason


class InvalidIntent(ValueError):
    pass


type Proposal = Ready | Clarify | Unsupported


def propose(intent: Intent, now: datetime) -> Proposal:
    if now.utcoffset() is None:
        raise ValueError("Clock must be timezone aware")
    if intent.period == "month":
        if type(intent.month) is not int or not 1 <= intent.month <= 12:
            raise InvalidIntent
        if intent.year is not None and (type(intent.year) is not int or not 1 <= intent.year <= 9999):
            raise InvalidIntent
    elif intent.month is not None or intent.year is not None:
        raise InvalidIntent
    for value, reason in (
        (intent.metric, "metric_unavailable"),
        (intent.grouping, "grouping_unavailable"),
        (intent.period, "period_unavailable"),
        (intent.currency, "currency_unavailable"),
    ):
        if value == "unsupported":
            return Unsupported(reason)
    if intent.extra_constraint:
        return Unsupported("constraint_unavailable")
    fields = []
    if intent.metric in ("missing", "ambiguous"):
        fields.append("metric")
    if intent.grouping == "missing":
        fields.append("group_by")
    if intent.period == "missing" or (intent.period == "month" and intent.year is None):
        fields.append("period")
    if intent.currency == "missing":
        fields.append("currency")
    if fields:
        return Clarify(tuple(fields))
    if intent.metric != METRIC or intent.grouping != "brand" or intent.currency not in ("PLN", "EUR"):
        raise InvalidIntent
    try:
        if intent.period == "previous":
            end = now.astimezone(ZONE).date().replace(day=1)
            start = (end - timedelta(days=1)).replace(day=1)
        elif intent.period == "month":
            start = date(intent.year, intent.month, 1)
            end = (start + timedelta(days=32)).replace(day=1)
        else:
            raise InvalidIntent
        candidate = AnalysisInput(METRIC, ("brand",), intent.currency, start, end)
        plan = resolve(candidate)
    except (ValueError, OverflowError):
        return Unsupported("period_unavailable")
    return Ready(candidate, plan.revision)
