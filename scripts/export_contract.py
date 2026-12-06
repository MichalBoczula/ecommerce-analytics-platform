import json
from pathlib import Path

from ecommerce_analytics_platform.api.app import create_app
from ecommerce_analytics_platform.infrastructure import settlement
from ecommerce_analytics_platform.infrastructure.gold import COLUMNS, Manifest
from pipeline.settlement_input import Batch

for name, data in {
    "openapi": create_app().openapi(),
    "manifest.schema": Manifest.model_json_schema(),
    "gold.columns": COLUMNS,
}.items():
    Path(f"contracts/order-value/v1/{name}.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

for name, data in {
    "manifest.schema": settlement.Manifest.model_json_schema(),
    "source.schema": Batch.model_json_schema(),
    "gold.columns": settlement.COLUMNS,
}.items():
    Path(f"contracts/order-settlement/v1/{name}.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
