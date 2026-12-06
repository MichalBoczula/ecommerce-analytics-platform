import json
from datetime import datetime
from unittest.mock import Mock

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI

from ecommerce_analytics_platform.api.app import create_app
from ecommerce_analytics_platform.application.analysis_service import AnalysisService
from ecommerce_analytics_platform.application.question_service import QuestionService
from ecommerce_analytics_platform.domain.analysis import ROLE
from ecommerce_analytics_platform.infrastructure.demo_interpreter import DemoInterpreter
from ecommerce_analytics_platform.infrastructure.foundry import FoundryInterpreter
from scripts.evaluate_proposals import CORPUS, evaluate

DATA = json.loads(CORPUS.read_text(encoding="utf8"))
URL = "/api/v1/analysis-proposals"
BODY = {"question": DATA["cases"][0]["questions"]["pl-PL"], "locale": "pl-PL"}
AUTH = {"Authorization": "Bearer synthetic"}
INTENT = {
    "metric": "ordered_item_value",
    "grouping": "brand",
    "currency": "PLN",
    "period": "month",
    "year": 2026,
    "month": 11,
    "extra_constraint": False,
}


@pytest.fixture
def app():
    app = create_app()
    app.state.authenticate = lambda _: frozenset({ROLE})
    app.state.question_service = QuestionService(DemoInterpreter(), lambda: datetime.fromisoformat(DATA["clock"]))
    app.state.analysis_service = AnalysisService(Mock(), Mock())
    yield app
    app.state.analysis_service.reader.get_published.assert_not_called()
    app.state.analysis_service.executor.execute.assert_not_called()


def submit(app, body=BODY):
    return TestClient(app).post(URL, headers=AUTH, json=body)


@pytest.mark.parametrize("locale", ["pl-PL", "en-GB"])
@pytest.mark.parametrize("case", DATA["cases"], ids=lambda c: c["id"])
def test_ts01_ts03_ts04_contract(app, case, locale):
    response = submit(app, {"question": case["questions"][locale], "locale": locale})
    assert response.status_code == 200
    actual = response.json()
    if actual["status"] != "ready":
        assert actual.pop("message")
    assert actual == case["expected"]


@pytest.mark.parametrize(
    ("now", "start", "end"),
    [
        ("2026-12-31T23:00Z", "2026-12-01", "2027-01-01"),
        ("2026-12-31T22:59Z", "2026-11-01", "2026-12-01"),
        ("2024-02-29T23:00Z", "2024-02-01", "2024-03-01"),
    ],
)
def test_ts02_warsaw(app, now, start, end):
    app.state.question_service.clock = lambda: datetime.fromisoformat(now)
    candidate = submit(app, BODY | {"question": DATA["cases"][2]["questions"]["pl-PL"]}).json()["candidate"]
    assert (candidate["start_date"], candidate["end_date_exclusive"]) == (start, end)


@pytest.mark.parametrize(
    ("question", "reason"),
    [
        ("Compare order value by brand in USD", "currency_unavailable"),
        ("order value by brand November and December 2026 PLN", "period_unavailable"),
        ("order value by brand November 2026 PLN for paid only", "constraint_unavailable"),
    ],
)
def test_ts04_extra_filters(app, question, reason):
    assert submit(app, BODY | {"question": question}).json()["reason"] == reason


def test_ts07_auth_and_revocation(app):
    candidate = submit(app).json()["candidate"]
    provider = app.state.question_service.interpreter = Mock()
    assert TestClient(app).post(URL, json=BODY).status_code == 401
    app.state.authenticate = lambda _: frozenset()
    assert submit(app).status_code == 403
    assert TestClient(app).post("/api/v1/analyses", headers=AUTH, json=candidate).status_code == 403
    provider.interpret.assert_not_called()


@pytest.mark.parametrize("extra", [{"question": " "}, {"question": "a" * 1001}, {"locale": "en"}, {"extra": True}])
def test_invalid_request(app, extra):
    provider = app.state.question_service.interpreter = Mock()
    assert submit(app, BODY | extra).status_code == 422
    provider.interpret.assert_not_called()


@pytest.mark.parametrize(
    ("output", "status"),
    [
        (INTENT, 200),
        ("bad", 502),
        (INTENT | {"extra": 1}, 502),
        (INTENT | {"month": 0}, 502),
        (INTENT | {"period": "previous"}, 502),
        (INTENT | {"year": "2026"}, 502),
        (None, 503),
    ],
)
def test_ts08_ts09_foundry_wire(app, output, status):
    calls = []

    def transport(request):
        calls.append(json.loads(request.content))
        if output is None:
            raise httpx2.ReadTimeout("timeout")
        return httpx2.Response(
            200,
            json={
                "id": "test",
                "status": "completed",
                "model": "test-model",
                "object": "response",
                "created_at": 1,
                "output": [
                    {
                        "type": "message",
                        "id": "msg",
                        "status": "completed",
                        "role": "assistant",
                        "content": [
                            {
                                "type": "output_text",
                                "text": json.dumps(output) if isinstance(output, dict) else output,
                                "annotations": [],
                            }
                        ],
                    }
                ],
                "usage": {"input_tokens": 10, "output_tokens": 8, "total_tokens": 18},
            },
        )

    records = []
    with OpenAI(
        api_key="synthetic", http_client=httpx2.Client(transport=httpx2.MockTransport(transport)), max_retries=0
    ) as client:
        app.state.question_service = QuestionService(FoundryInterpreter(client, "pilot"), observe=records.append)
        response = submit(app)
    assert response.status_code == status
    assert len(calls) == 1 and calls[0]["store"] is False and not calls[0].get("tools")
    assert calls[0]["text"]["format"]["strict"]
    assert BODY["question"] not in str(records)
    if status == 200:
        assert records[0]["input_tokens"] == 10
        assert response.json() == DATA["cases"][0]["expected"]


def test_ts09_disabled(app):
    app.state.question_service = QuestionService(None)
    assert submit(app).status_code == 503


def test_ts12_eval_and_gate():
    report = evaluate(DemoInterpreter())
    assert all(row["passed"] and row["exact"] == 10 for row in report["locales"].values())

    class Wrong(DemoInterpreter):
        def interpret(self, question, locale):
            if question == DATA["cases"][6]["questions"][locale]:
                question = DATA["cases"][0]["questions"][locale]
            return super().interpret(question, locale)

    result = evaluate(Wrong(), live=True)
    assert all(not row["passed"] and row["exact"] == 9 for row in result["locales"].values())
