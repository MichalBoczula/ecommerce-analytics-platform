from fastapi.testclient import TestClient

from ecommerce_analytics_platform.api.app import create_app


def test_liveness_without_external_services() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_liveness_has_stable_operation_id() -> None:
    schema = create_app().openapi()
    assert schema["paths"]["/health/live"]["get"]["operationId"] == "getLiveness"
