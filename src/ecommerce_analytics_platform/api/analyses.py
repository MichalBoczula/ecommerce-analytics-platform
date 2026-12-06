from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from ecommerce_analytics_platform.application.analysis_service import SnapshotUnavailable
from ecommerce_analytics_platform.domain.analysis import AccessDenied, AnalysisInput, InvalidAnalysis

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


def caller_roles(
    request: Request, token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> frozenset[str]:
    authenticate = request.app.state.authenticate
    roles = authenticate(token.credentials) if token and authenticate else None
    if roles is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return roles


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: Literal["ordered_item_value"]
    group_by: list[Literal["brand"]] = Field(min_length=1, max_length=1)
    currency: Literal["PLN", "EUR"]
    start_date: date
    end_date_exclusive: date


MoneyText = Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]{2}$")]


class Row(BaseModel):
    brand: str
    value: MoneyText


class AnalysisResponse(AnalysisRequest):
    snapshot_id: str
    published_at: datetime
    metric_revision: str
    rows: list[Row]
    total: MoneyText


@router.post(
    "/api/v1/analyses",
    operation_id="runAnalysis",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access denied"},
        422: {"description": "Invalid analysis"},
        503: {"description": "Published dataset unavailable"},
    },
)
def run_analysis(
    body: AnalysisRequest, request: Request, roles: Annotated[frozenset[str], Depends(caller_roles)]
) -> AnalysisResponse:
    query = AnalysisInput(body.metric, tuple(body.group_by), body.currency, body.start_date, body.end_date_exclusive)
    try:
        result = request.app.state.analysis_service.run_analysis(query, roles)
    except InvalidAnalysis as exc:
        raise HTTPException(422, str(exc)) from exc
    except AccessDenied as exc:
        raise HTTPException(403, "Metric access denied") from exc
    except SnapshotUnavailable as exc:
        raise HTTPException(503, "Published dataset unavailable") from exc
    return AnalysisResponse(
        **body.model_dump(),
        snapshot_id=result.snapshot_id,
        published_at=result.published_at,
        metric_revision=result.metric_revision,
        rows=[Row(brand=r.brand, value=format(r.value, ".2f")) for r in result.rows],
        total=format(result.total, ".2f"),
    )
