from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ecommerce_analytics_platform.api.analyses import AnalysisRequest, caller_roles
from ecommerce_analytics_platform.application.question_service import ProviderUnavailable
from ecommerce_analytics_platform.domain.analysis import AccessDenied
from ecommerce_analytics_platform.domain.question import (
    Clarify,
    FieldName,
    InvalidIntent,
    Locale,
    Proposal,
    Ready,
    Reason,
)

router = APIRouter()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuestionRequest(Strict):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    locale: Locale


class ReadyResponse(Strict):
    status: Literal["ready"]
    metric_revision: Literal["v1"]
    candidate: AnalysisRequest


class ClarificationResponse(Strict):
    status: Literal["clarification_required"]
    fields: list[FieldName] = Field(min_length=1)
    message: str


class UnsupportedResponse(Strict):
    status: Literal["unsupported"]
    reason: Reason
    message: str


Response = Annotated[ReadyResponse | ClarificationResponse | UnsupportedResponse, Field(discriminator="status")]

PROMPTS = {
    "metric": ("Czy chodzi o wartość zamówionych pozycji?", "Do you mean ordered item value?"),
    "group_by": ("Czy chcesz pogrupować wynik według marki?", "Do you want to group by brand?"),
    "period": ("Podaj miesiąc i rok lub wpisz „poprzedni miesiąc”.", "Specify a month and year or the previous month."),
    "currency": ("W jakiej walucie pokazać wynik, PLN czy EUR?", "Which currency should we use, PLN or EUR?"),
}
LIMITS = {
    "metric_unavailable": (
        "Dostępna jest wartość zamówionych pozycji. Brak metryk zysku i wpływów.",
        "Ordered item value is available. Profit and receipts are unsupported.",
    ),
    "grouping_unavailable": ("Dostępne jest grupowanie według marki.", "Only grouping by brand is supported."),
    "period_unavailable": ("Wybierz jeden miesiąc kalendarzowy.", "Choose one calendar month."),
    "currency_unavailable": ("Wybierz jedną walutę, PLN lub EUR.", "Choose a single currency, PLN or EUR."),
    "constraint_unavailable": (
        "Nie można uwzględnić wszystkich warunków pytania.",
        "Some requested constraints cannot be applied.",
    ),
}


def to_response(proposal: Proposal, locale: Locale) -> Response:
    index = int(locale == "en-GB")
    if isinstance(proposal, Ready):
        return ReadyResponse(
            status="ready",
            metric_revision=proposal.revision,
            candidate=AnalysisRequest.model_validate(proposal.candidate, from_attributes=True),
        )
    if isinstance(proposal, Clarify):
        return ClarificationResponse(
            status="clarification_required",
            fields=list(proposal.fields),
            message=" ".join(PROMPTS[x][index] for x in proposal.fields),
        )
    return UnsupportedResponse(status="unsupported", reason=proposal.reason, message=LIMITS[proposal.reason][index])


@router.post(
    "/api/v1/analysis-proposals",
    operation_id="interpretQuestion",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access denied"},
        502: {"description": "Invalid provider output"},
        503: {"description": "Interpreter unavailable"},
    },
)
def interpret_question(
    body: QuestionRequest, request: Request, roles: Annotated[frozenset[str], Depends(caller_roles)]
) -> Response:
    try:
        result = request.app.state.question_service.interpret_question(body.question, body.locale, roles)
        return to_response(result, body.locale)
    except AccessDenied as exc:
        raise HTTPException(403, "Metric access denied") from exc
    except InvalidIntent as exc:
        raise HTTPException(502, "Invalid provider output") from exc
    except ProviderUnavailable as exc:
        raise HTTPException(503, "Interpreter unavailable") from exc
