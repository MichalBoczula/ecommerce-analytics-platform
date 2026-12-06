"""Single-host synthetic publisher. The lock spans comparison and pointer replacement."""

import argparse
import hashlib
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from ecommerce_analytics_platform.infrastructure.gold import MAX_BYTES
from ecommerce_analytics_platform.infrastructure.settlement import PREFIX, Manifest, validated
from pipeline.publish import session
from pipeline.settlement_input import Batch

FIXTURES = Path("contracts/order-settlement/v1")


def transform(spark, b):
    spark = spark.newSession()
    spark.conf.set("spark.sql.ansi.enabled", "true")
    spark.conf.set("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
    frame = spark.createDataFrame
    lines = frame(
        [(str(o.order_id), o.created_at, o.status, str(x.version_id), x.quantity) for o in b.orders for x in o.lines],
        "order_id string,created_at timestamp,status string,version_id string,quantity int",
    )
    versions = frame(
        [(str(v.version_id), v.price_minor, v.currency) for v in b.versions],
        "version_id string,price_minor long,currency string",
    )
    payments = frame(
        [(str(p.order_id), p.status, p.amount_minor) for p in b.payments],
        "order_id string,payment_status string,amount_minor long",
    )
    invoices = frame([(str(i.order_id), i.status.lower()) for i in b.invoices], "order_id string,invoice string")
    from pyspark.sql.functions import expr

    orders = (
        lines.join(versions, "version_id")
        .groupBy("order_id", "created_at", "status", "currency")
        .agg(expr("sum(cast(price_minor as decimal(38,0))*quantity)").alias("total"))
    )
    return (
        orders.join(payments, "order_id", "left")
        .join(invoices, "order_id", "left")
        .fillna({"invoice": "missing"})
        .withColumn("confirmed", expr("coalesce(payment_status='succeeded',false)"))
        .selectExpr(
            "order_id",
            "created_at",
            "status",
            "currency",
            "payment_status",
            "amount_minor",
            "invoice",
            "status='Created' AND confirmed AS created_with_confirmation",
            "status='Paid' AND NOT confirmed AS paid_without_confirmation",
            "status='Cancelled' AND confirmed AS cancelled_with_confirmation",
            "status!='Cancelled' AND NOT confirmed AND invoice='completed' AS invoice_without_confirmation",
            "status!='Cancelled' AND coalesce(amount_minor!=total,false) AS amount_mismatch",
        )
    )


def current(pointer):
    try:
        return pointer.read_bytes()
    except FileNotFoundError:
        return None


def publish(spark, raw: bytes, root: Path, snapshot_id: str, *, clock=None):
    import fcntl

    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", snapshot_id):
        raise ValueError("Invalid snapshot ID")
    b = Batch.model_validate_json(raw)
    source_hash = hashlib.sha256(b.model_dump_json(exclude_unset=True).encode()).hexdigest()
    root = root.resolve() / PREFIX
    dest = root / "snapshots" / snapshot_id
    dest.parent.mkdir(parents=True, exist_ok=True)
    pointer = root / "current.json"
    before = current(pointer)
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        candidate = stage / "candidate"
        candidate.mkdir()
        if not dest.exists():
            output = stage / "spark"
            transform(spark, b).coalesce(1).write.parquet(str(output))
            (part,) = output.glob("part-*.parquet")
            if part.stat().st_size > MAX_BYTES:
                raise ValueError("Snapshot exceeds size limit")
            data = part.read_bytes()
            m = Manifest(
                schema_version="order-settlement.v1",
                snapshot_id=snapshot_id,
                published_at=clock or datetime.now(UTC),
                exports=b.exports,
                source_sha256=source_hash,
                sha256=hashlib.sha256(data).hexdigest(),
                row_count=len(b.orders),
            )
            part.rename(candidate / "orders.parquet")
            (candidate / "manifest.json").write_text(m.model_dump_json())
        with (root / ".publish.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            directory = dest if dest.exists() else candidate
            blob = (directory / "manifest.json").read_bytes()
            manifest = Manifest.model_validate_json(blob)
            if manifest.source_sha256 != source_hash or manifest.snapshot_id != snapshot_id:
                raise ValueError("Conflicting snapshot ID")
            with validated(manifest.pin((directory / "orders.parquet").read_bytes())):
                pass
            now = current(pointer)
            if now == blob:
                return
            if before != now:
                raise ValueError("Concurrent publication")
            if now:
                prior = Manifest.model_validate_json(now)
                if any(w.end < getattr(prior.exports, name).end for name, w in manifest.exports):
                    raise ValueError("Stale observation window")
                if manifest.published_at <= prior.published_at:
                    raise ValueError("Stale publication")
            if directory == candidate:
                candidate.rename(dest)
            pending = stage / "pointer"
            pending.write_bytes(blob)
            os.replace(pending, pointer)


def publish_fixture(spark, root, fixture="C2"):
    clock = datetime(2026, 12, {"C1": 1, "C2": 3}[fixture], 9, tzinfo=UTC)
    publish(spark, (FIXTURES / f"{fixture}.json").read_bytes(), root, fixture, clock=clock)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path(".gold"))
    p.add_argument("--fixture", choices=["C1", "C2"], default="C2")
    args = p.parse_args()
    spark = session()
    try:
        publish_fixture(spark, args.root, args.fixture)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
