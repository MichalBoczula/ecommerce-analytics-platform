"""Isolated synthetic demo server. No cloud configuration or external dataset."""

from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi import FastAPI

from ecommerce_analytics_platform.api.analyses import caller_roles, router
from ecommerce_analytics_platform.api.proposals import router as proposals
from ecommerce_analytics_platform.api.settlements import router as settlements
from ecommerce_analytics_platform.application.analysis_service import AnalysisService
from ecommerce_analytics_platform.application.question_service import QuestionService
from ecommerce_analytics_platform.domain.analysis import ROLE
from ecommerce_analytics_platform.infrastructure.demo_interpreter import DemoInterpreter
from ecommerce_analytics_platform.infrastructure.gold import DuckDbQueryExecutor, LocalStore, PublishedReader
from ecommerce_analytics_platform.infrastructure.settlement import settlement_service
from pipeline.publish import Batch, publish, session
from pipeline.settlement import publish_fixture


def main():
    with TemporaryDirectory() as tmp:
        spark = session()
        try:
            batch = Batch.model_validate_json(Path("contracts/order-value/v1/source.json").read_bytes())
            publish(spark, batch, Path(tmp), "S1")
            publish_fixture(spark, Path(tmp))
        finally:
            spark.stop()
        app = FastAPI()
        app.include_router(router)
        app.include_router(proposals)
        app.include_router(settlements)
        app.state.settlement_service = settlement_service(LocalStore(Path(tmp)))
        app.state.question_service = QuestionService(DemoInterpreter())
        app.state.analysis_service = AnalysisService(PublishedReader(LocalStore(Path(tmp))), DuckDbQueryExecutor())
        app.dependency_overrides[caller_roles] = lambda: frozenset({ROLE})
        uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
