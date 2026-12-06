import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from azure.identity import ManagedIdentityCredential
from azure.storage.blob import ContainerClient
from fastapi import FastAPI
from pydantic import BaseModel

from ecommerce_analytics_platform.api.analyses import router
from ecommerce_analytics_platform.api.proposals import router as proposals
from ecommerce_analytics_platform.api.settlements import router as settlements
from ecommerce_analytics_platform.application.analysis_service import AnalysisService
from ecommerce_analytics_platform.application.question_service import QuestionService
from ecommerce_analytics_platform.infrastructure.foundry import configured_interpreter
from ecommerce_analytics_platform.infrastructure.gold import (
    AzureStore,
    DuckDbQueryExecutor,
    LocalStore,
    PublishedReader,
)
from ecommerce_analytics_platform.infrastructure.identity import EntraVerifier
from ecommerce_analytics_platform.infrastructure.settlement import settlement_service


class HealthResponse(BaseModel):
    status: Literal["ok"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    with configured_interpreter() as interpreter:
        app.state.question_service = QuestionService(interpreter)
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="E-commerce Analytics Platform", version="0.1.0", lifespan=lifespan)

    @app.get("/health/live", operation_id="getLiveness", tags=["health"])
    def get_liveness() -> HealthResponse:
        return HealthResponse(status="ok")

    container = os.getenv("ANALYTICS_GOLD_CONTAINER_URL")
    store = (
        AzureStore(ContainerClient.from_container_url(container, credential=ManagedIdentityCredential()))
        if container
        else LocalStore(Path(os.getenv("ANALYTICS_GOLD_ROOT", ".gold")))
    )
    app.state.analysis_service = AnalysisService(PublishedReader(store), DuckDbQueryExecutor())
    tenant = os.getenv("ANALYTICS_TENANT_ID")
    audience = os.getenv("ANALYTICS_API_CLIENT_ID")
    app.state.authenticate = EntraVerifier(tenant, audience) if tenant and audience else None
    app.state.question_service = QuestionService(None)
    app.include_router(proposals)
    app.include_router(settlements)
    app.state.settlement_service = settlement_service(store)
    app.include_router(router)
    return app
