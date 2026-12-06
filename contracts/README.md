# Analytics contracts

[Order value v1](order-value/v1/) owns the generated OpenAPI, manifest schema, DuckDB column types, synthetic orders and independent request and expected result. Only publication time varies. Gold grain is (order_id, line_index) per full snapshot. Currency is PLN or EUR. Values use decimal strings with two fractional digits. Regenerate schemas with uv run --locked python -m scripts.export_contract. The general query DSL remains future work.
