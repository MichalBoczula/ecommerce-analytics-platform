import json
from pathlib import Path

from ecommerce_analytics_platform.api.app import create_app
from ecommerce_analytics_platform.infrastructure.gold import COLUMNS, Manifest

for name, data in {
    "openapi": create_app().openapi(),
    "manifest.schema": Manifest.model_json_schema(),
    "gold.columns": COLUMNS,
}.items():
    Path(f"contracts/order-value/v1/{name}.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
