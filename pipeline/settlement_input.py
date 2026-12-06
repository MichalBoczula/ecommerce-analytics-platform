from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from ecommerce_analytics_platform.domain.settlement import Contract, Currency, Exports

Minor = Annotated[int, Field(ge=0, le=2**63 - 1, strict=True)]
Status = Literal["created", "pending", "succeeded", "failed", "canceled"]


class Line(Contract):
    version_id: UUID
    quantity: int = Field(strict=True, gt=0, le=2**31 - 1)


class Order(Contract):
    order_id: UUID
    status: Literal["Created", "Paid", "Cancelled"]
    created_at: AwareDatetime
    lines: list[Line] = Field(min_length=1)


class Version(Contract):
    version_id: UUID
    price_minor: Minor
    currency: Currency


class Payment(Contract):
    payment_id: UUID
    order_id: UUID
    status: Status
    amount_minor: Minor = Field(gt=0)
    currency: Currency


class Invoice(Contract):
    invoice_id: UUID
    order_id: UUID
    status: Literal["Completed", "Generating", "Failed"] = "Completed"


class Attempt(Contract):
    payment_id: UUID
    status: Status


def index(rows, key):
    mapping = {getattr(row, key): row for row in rows}
    if len(mapping) != len(rows):
        raise ValueError(f"Duplicate {key}")
    return mapping


class Batch(Contract):
    exports: Exports
    orders: list[Order]
    versions: list[Version]
    payments: list[Payment]
    invoices: list[Invoice]
    history: list[Attempt] = Field(default_factory=list)

    @model_validator(mode="after")
    def check(self):
        for source, window in self.exports:
            if window.row_count != len(getattr(self, source)):
                raise ValueError(f"Truncated {source}")
        orders = index(self.orders, "order_id")
        versions = index(self.versions, "version_id")
        index(self.payments, "payment_id")
        payments = index(self.payments, "order_id")
        index(self.invoices, "invoice_id")
        invoices = index(self.invoices, "order_id")
        if (payments.keys() | invoices.keys()) - orders.keys():
            raise ValueError("Orphan document")
        for order in orders.values():
            try:
                currencies = {versions[x.version_id].currency for x in order.lines}
            except KeyError as exc:
                raise ValueError("Missing historical version") from exc
            if order.order_id in payments:
                currencies.add(payments[order.order_id].currency)
            if len(currencies) != 1:
                raise ValueError("Currency mismatch")
        return self
