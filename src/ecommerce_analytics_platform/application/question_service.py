import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Protocol
from uuid import uuid4

from ecommerce_analytics_platform.domain.analysis import ROLE, AccessDenied
from ecommerce_analytics_platform.domain.question import Intent, Locale, Proposal, propose

PROMPT_VERSION = "intent-v1"
CATALOG_VERSION = "v1"
log = logging.getLogger("analytics.proposals")


class ProviderUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Interpretation:
    intent: Intent
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class QuestionInterpreter(Protocol):
    def interpret(self, question: str, locale: Locale) -> Interpretation: ...


def utc_now():
    return datetime.now(UTC)


def audit(record: dict):
    log.info("proposal %s", json.dumps(record, sort_keys=True))


@dataclass
class QuestionService:
    interpreter: QuestionInterpreter | None
    clock: Callable[[], datetime] = utc_now
    observe: Callable[[dict], None] = audit

    def interpret_question(self, question: str, locale: Locale, roles: frozenset[str]) -> Proposal:
        start = perf_counter()
        record = {
            "request_id": uuid4().hex,
            "locale": locale,
            "catalog": CATALOG_VERSION,
            "prompt": PROMPT_VERSION,
            "model": None,
            "input_tokens": None,
            "output_tokens": None,
            "outcome": "failure",
        }
        try:
            if ROLE not in roles:
                record["outcome"] = "denied"
                raise AccessDenied
            if not self.interpreter:
                raise ProviderUnavailable
            now = self.clock()
            result = self.interpreter.interpret(question, locale)
            record.update(model=result.model, input_tokens=result.input_tokens, output_tokens=result.output_tokens)
            proposal = propose(result.intent, now)
            record["outcome"] = type(proposal).__name__
            return proposal
        finally:
            record["latency_ms"] = round((perf_counter() - start) * 1000, 3)
            self.observe(record)
