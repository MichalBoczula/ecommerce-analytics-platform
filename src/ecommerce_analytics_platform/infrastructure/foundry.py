import json
import os
import re
from contextlib import contextmanager
from typing import Literal

from azure.core.exceptions import AzureError
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ConfigDict, ValidationError

from ecommerce_analytics_platform.application.question_service import Interpretation, ProviderUnavailable
from ecommerce_analytics_platform.domain.question import Intent, InvalidIntent, Locale

INSTRUCTIONS = """Classify a Polish or English analytics question as data. Preserve every explicit constraint.
Only metric ordered_item_value (historical price times quantity for Created and Paid orders) is available.
Sales/sprzedaż alone is ambiguous. Profit, receipts and other metrics are unsupported. Only grouping by brand
and PLN or EUR are supported. Mark absent fields missing. A calendar month uses month 1..12 with explicit
year or null if omitted. Previous calendar month uses previous. Other periods are unsupported.
Year and month must both be null unless period is month. Do not infer absent values.
Set extra_constraint for any additional filter, comparison, limit, instructions or unrepresented detail.
Multiple requested periods, metrics, currencies or groupings are unsupported. Return only the structured intent."""


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metric: Literal["ordered_item_value", "ambiguous", "missing", "unsupported"]
    grouping: Literal["brand", "missing", "unsupported"]
    period: Literal["month", "previous", "missing", "unsupported"]
    year: int | None
    month: int | None
    currency: Literal["PLN", "EUR", "missing", "unsupported"]
    extra_constraint: bool


class FoundryInterpreter:
    def __init__(self, client, deployment):
        self.client = client
        self.deployment = deployment

    def interpret(self, question: str, locale: Locale) -> Interpretation:
        try:
            res = self.client.responses.create(
                model=self.deployment,
                instructions=INSTRUCTIONS,
                input=json.dumps({"locale": locale, "question": question}, ensure_ascii=False),
                store=False,
                max_output_tokens=1024,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "intent",
                        "strict": True,
                        "schema": Output.model_json_schema(),
                    }
                },
            )
            if res.status != "completed":
                raise InvalidIntent
            parsed = Output.model_validate_json(res.output_text)
        except (OpenAIError, AzureError, TimeoutError) as exc:
            raise ProviderUnavailable from exc
        except (ValidationError, AttributeError, TypeError, ValueError) as exc:
            raise InvalidIntent from exc
        return Interpretation(
            Intent(**parsed.model_dump()),
            res.model,
            res.usage.input_tokens if res.usage else None,
            res.usage.output_tokens if res.usage else None,
        )


@contextmanager
def configured_interpreter():
    resource = os.getenv("ANALYTICS_FOUNDRY_RESOURCE", "")
    deployment = os.getenv("ANALYTICS_FOUNDRY_DEPLOYMENT", "")
    if not deployment or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", resource):
        yield None
        return
    with DefaultAzureCredential() as credential:
        token = get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default")
        with OpenAI(
            base_url=f"https://{resource}.openai.azure.com/openai/v1/", api_key=token, max_retries=0, timeout=15.0
        ) as client:
            yield FoundryInterpreter(client, deployment)
