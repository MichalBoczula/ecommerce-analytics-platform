from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from ecommerce_analytics_platform.api.analyses import caller_roles
from ecommerce_analytics_platform.application.analysis_service import SnapshotUnavailable
from ecommerce_analytics_platform.domain.analysis import AccessDenied, InvalidAnalysis
from ecommerce_analytics_platform.domain.settlement import SettlementFilters, SettlementResult

router = APIRouter()


@router.post(
    "/api/v1/order-cohort-settlements",
    operation_id="runOrderCohortSettlement",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access denied"},
        503: {"description": "Published dataset unavailable"},
    },
)
def run_settlement(
    body: SettlementFilters, request: Request, roles: Annotated[frozenset[str], Depends(caller_roles)]
) -> SettlementResult:
    try:
        return request.app.state.settlement_service.run(body, roles)
    except AccessDenied as exc:
        raise HTTPException(403, "Metric access denied") from exc
    except InvalidAnalysis as exc:
        raise HTTPException(422, str(exc)) from exc
    except SnapshotUnavailable as exc:
        raise HTTPException(503, "Published dataset unavailable") from exc
