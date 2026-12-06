"""Publish one small synthetic dataset. Run from the repository root."""

import argparse
import hashlib
import os
import re
import shutil
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from pyspark.sql import SparkSession

from ecommerce_analytics_platform.infrastructure.gold import MAX_BYTES, Manifest

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Line(BaseModel):
    product_version_id: Name
    quantity: int = Field(strict=True, gt=0, le=2147483647)


class Order(BaseModel):
    order_id: Name
    status: Literal["Created", "Paid", "Cancelled"]
    created_at: AwareDatetime
    lines: list[Line] = Field(min_length=1)


class Version(BaseModel):
    product_version_id: Name
    brand: Name
    unit_price: str = Field(pattern=r"^[0-9]{1,16}\.[0-9]{2}$")
    currency: Literal["PLN", "EUR"]


class Batch(BaseModel):
    orders: list[Order] = Field(min_length=1)
    versions: list[Version] = Field(min_length=1)


def session():
    return (
        SparkSession.builder.master("local[2]")
        .appName("order-items-v1")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )


def publish(spark, batch: Batch, root: Path, snapshot_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", snapshot_id):
        raise ValueError("Invalid snapshot id")
    if len({o.order_id for o in batch.orders}) != len(batch.orders):
        raise ValueError("Duplicate order")
    if len({v.product_version_id for v in batch.versions}) != len(batch.versions):
        raise ValueError("Duplicate version")
    orders = spark.createDataFrame(
        [
            (o.order_id, o.status, o.created_at, [(line.product_version_id, line.quantity) for line in o.lines])
            for o in batch.orders
        ],
        "order_id string,status string,created_at timestamp,"
        "lines array<struct<product_version_id:string,quantity:int>>",
    )
    versions = spark.createDataFrame(
        [(v.product_version_id, v.brand, Decimal(v.unit_price), v.currency) for v in batch.versions],
        "product_version_id string,brand string,unit_price decimal(18,2),currency string",
    )
    items = (
        orders.selectExpr("order_id", "status", "created_at", "posexplode(lines) as (line_index, line)")
        .selectExpr("order_id", "status", "created_at", "line_index", "line.*")
        .join(versions, "product_version_id", "inner")
    )
    count = sum(len(o.lines) for o in batch.orders)
    root = root.resolve()
    dest = root / "snapshots" / snapshot_id
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp)
        out = path / "export"
        items.coalesce(1).write.parquet(str(out))
        if spark.read.parquet(str(out)).count() != count:
            raise ValueError("Missing historical version")
        (file,) = out.glob("part-*.parquet")
        if file.stat().st_size > MAX_BYTES:
            raise ValueError("Snapshot too large")
        manifest = Manifest(
            schema_version="order-items.v1",
            snapshot_id=snapshot_id,
            published_at=datetime.now(UTC),
            row_count=count,
            sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        )
        pointer = path / "current.json"
        pointer.write_text(manifest.model_dump_json())
        dest.mkdir()
        shutil.move(file, dest / "items.parquet")
        shutil.copyfile(pointer, dest / "manifest.json")
        os.replace(pointer, root / "current.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("contracts/order-value/v1/source.json"))
    parser.add_argument("--root", type=Path, default=Path(".gold"))
    parser.add_argument("--snapshot-id", default=uuid4().hex)
    args = parser.parse_args()
    spark = session()
    try:
        publish(spark, Batch.model_validate_json(args.input.read_bytes()), args.root, args.snapshot_id)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
