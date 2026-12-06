import os
from pathlib import Path
from typing import Literal

from azure.identity import ManagedIdentityCredential
from azure.storage.blob import ContainerClient
from fastapi import FastAPI
from pydantic import BaseModel

from ecommerce_analytics_platform.api.analyses import router
from ecommerce_analytics_platform.application.analysis_service import AnalysisService
from ecommerce_analytics_platform.infrastructure.gold import (
    AzureStore,
    DuckDbQueryExecutor,
    LocalStore,
    PublishedReader,
)
from ecommerce_analytics_platform.infrastructure.identity import EntraVerifier


class HealthResponse(BaseModel):
    status: Literal["ok"]


def create_app() -> FastAPI:
    app = FastAPI(title="E-commerce Analytics Platform", version="0.1.0")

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
    app.include_router(router)
    return app
