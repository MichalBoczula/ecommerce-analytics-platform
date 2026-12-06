from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

Currency = Literal["PLN", "EUR"]
Count = Annotated[int, Field(strict=True, ge=0)]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Code = Literal[
    "created_with_confirmation",
    "paid_without_confirmation",
    "cancelled_with_confirmation",
    "invoice_without_confirmation",
    "amount_mismatch",
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Window(Contract):
    batch_id: Key
    start: AwareDatetime
    end: AwareDatetime
    row_count: Count
    complete: bool = Field(strict=True)

    @model_validator(mode="after")
    def sealed(self):
        if not self.complete or self.start > self.end:
            raise ValueError("Unsealed export or reversed observation window")
        return self


class Exports(Contract):
    orders: Window
    versions: Window
    payments: Window
    invoices: Window

    @model_validator(mode="after")
    def consistent(self):
        if len({w.batch_id for _, w in self}) != 1:
            raise ValueError("Mixed batches")
        return self


class SettlementFilters(Contract):
    start_date: date
    end_date_exclusive: date
    currency: Currency

    @field_validator("start_date", "end_date_exclusive", mode="before")
    @classmethod
    def iso_date(cls, v):
        if type(v) is date or (isinstance(v, str) and date.fromisoformat(v).isoformat() == v):
            return v
        raise ValueError("Expected YYYY-MM-DD")


class InvoiceCounts(Contract):
    completed: Count
    outstanding: Count
    missing: Count
    generating: Count
    failed: Count


class ReconciliationWarning(Contract):
    code: Code
    order_count: Annotated[int, Field(gt=0)]


class SettlementResult(SettlementFilters):
    metric_revision: Literal["v1"]
    snapshot_id: Key
    published_at: AwareDatetime
    source_window_start: AwareDatetime
    source_window_end: AwareDatetime
    cohort_order_count: Count
    confirmed_order_count: Count
    confirmed_amount: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]{2}$")]
    invoices: InvoiceCounts
    warnings: list[ReconciliationWarning]

    @model_validator(mode="after")
    def reconcile(self):
        i = self.invoices
        if (
            self.confirmed_order_count > self.cohort_order_count
            or self.confirmed_order_count != i.completed + i.outstanding
            or i.outstanding != i.missing + i.generating + i.failed
        ):
            raise ValueError("Invalid invoice partition")
        return self
