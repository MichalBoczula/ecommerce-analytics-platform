import argparse
import json
from contextlib import nullcontext
from datetime import datetime
from math import ceil
from pathlib import Path
from statistics import median

from ecommerce_analytics_platform.api.proposals import to_response
from ecommerce_analytics_platform.application.question_service import ProviderUnavailable, QuestionService
from ecommerce_analytics_platform.domain.analysis import ROLE
from ecommerce_analytics_platform.domain.question import InvalidIntent
from ecommerce_analytics_platform.infrastructure.demo_interpreter import DemoInterpreter
from ecommerce_analytics_platform.infrastructure.foundry import configured_interpreter

CORPUS = Path("contracts/proposals/v1/corpus.json")


def evaluate(provider, live=False):
    corpus = json.loads(CORPUS.read_text(encoding="utf8"))
    records = []
    service = QuestionService(provider, lambda: datetime.fromisoformat(corpus["clock"]), records.append)
    summary = {}
    for locale in ("pl-PL", "en-GB"):
        results = []
        for case in corpus["cases"]:
            try:
                outcome = service.interpret_question(case["questions"][locale], locale, frozenset({ROLE}))
                actual = to_response(outcome, locale).model_dump(mode="json", exclude={"message"})
            except (ProviderUnavailable, InvalidIntent):
                actual = {"status": "failure"}
            expected = case["expected"]
            results.append(
                dict(
                    records[-1],
                    case=case["id"],
                    exact=actual == expected,
                    status_match=actual["status"] == expected["status"],
                    false_ready=actual["status"] == "ready" and expected["status"] != "ready",
                    actual=actual,
                )
            )
        times = sorted(row["latency_ms"] for row in results)
        exact = sum(row["exact"] for row in results)
        passed = exact >= (9 if live else 10) and len(results) == 10 and not any(x["false_ready"] for x in results)
        summary[locale] = dict(
            exact=exact,
            outcomes=sum(x["status_match"] for x in results),
            passed=passed,
            p50_ms=median(times),
            p95_ms=times[ceil(len(times) * 0.95) - 1],
            cases=results,
        )
    return {"corpus": corpus["revision"], "mode": "azure" if live else "offline", "locales": summary}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live", action="store_true", help="Call configured Azure deployment for 20 synthetic questions"
    )
    args = parser.parse_args()
    with configured_interpreter() if args.live else nullcontext(DemoInterpreter()) as provider:
        if provider is None:
            parser.error("Azure deployment is not configured")
        report = evaluate(provider, args.live)
    print(json.dumps(report, indent=2))
    if not all(item["passed"] for item in report["locales"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
