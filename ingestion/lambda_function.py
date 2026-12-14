
import os
import re
import json
import boto3
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from botocore.exceptions import ClientError

from data_generator import (
    generate_backfill,
    generate_incremental,
    INCREMENTAL_START
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

BUCKET = os.environ["S3_BUCKET"]
PREFIX = os.environ["RAW_PREFIX"]


def upload_records(entity, records, batch_id, ingestion_date):
    key = (
        f"{PREFIX}/{entity}/"
        f"ingestion_date={ingestion_date}/"
        f"{batch_id}.jsonl"
    )

    body = "\n".join(
        json.dumps(record, ensure_ascii=False)
        for record in records
    ) + "\n"

    try:
        s3.put_object(
            Bucket=BUCKET,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/x-ndjson",
            IfNoneMatch="*"
        )

        status = "uploaded"

    except ClientError as error:
        code = error.response[
            "ResponseMetadata"
        ]["HTTPStatusCode"]

        if code == 412:
            status = "already_exists"
        else:
            raise

    logger.info(
        "Entity=%s | Records=%s | Status=%s | Key=%s",
        entity,
        len(records),
        status,
        key
    )

    return {
        "entity": entity,
        "records": len(records),
        "status": status,
        "key": key
    }


def backfill_handler(event, context):

    mode = event["mode"]
    batch_id = event["batch_id"]
    start_date = event["start_date"]
    days = event["days"]
    num_orders = event["num_orders"]
    batch_time = datetime.fromisoformat(event["batch_time"])

    if mode != "backfill":
        raise ValueError("Only backfill mode is supported")

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", batch_id):
        raise ValueError("Invalid batch_id")

    if not 1 <= days <= 365:
        raise ValueError("Invalid number of days")

    if not 1 <= num_orders <= 50000:
        raise ValueError("Invalid number of orders")

    if batch_time.tzinfo is None:
        raise ValueError("batch_time must include a timezone")

    batch_time = batch_time.astimezone(timezone.utc)

    historical_end = datetime.fromisoformat(
        start_date
    ).replace(
        tzinfo=ZoneInfo("Asia/Jerusalem")
    ) + timedelta(days=days, hours=2)

    if batch_time < historical_end:
        raise ValueError(
            "Batch time is too early for completed deliveries"
        )

    if batch_time > datetime.now(timezone.utc):
        raise ValueError("Batch time cannot be in the future")

    ingested_at = batch_time.isoformat().replace("+00:00", "Z")
    ingestion_date = batch_time.date().isoformat()

    logger.info(
        "Starting backfill | Batch=%s | Days=%s | Orders=%s",
        batch_id,
        days,
        num_orders
    )

    datasets = generate_backfill(
        batch_id=batch_id,
        start_date=start_date,
        days=days,
        num_orders=num_orders,
        ingested_at=ingested_at
    )

    results = []

    for entity, records in datasets.items():
        result = upload_records(
            entity,
            records,
            batch_id,
            ingestion_date
        )

        results.append(result)

    total_records = sum(
        result["records"] for result in results
    )

    return {
        "status": "success",
        "mode": mode,
        "batch_id": batch_id,
        "total_records": total_records,
        "results": results
    }



def incremental_handler(event, context):

    batch_time = datetime.fromisoformat(
        event["batch_time"].replace("Z", "+00:00")
    )

    if batch_time.tzinfo is None:
        raise ValueError("batch_time must include a timezone")

    batch_time = batch_time.astimezone(timezone.utc)

    if batch_time.minute or batch_time.second or batch_time.microsecond:
        raise ValueError(
            "Incremental batch time must be an exact UTC hour"
        )

    if batch_time <= INCREMENTAL_START:
        raise ValueError(
            "Batch time must be after incremental start"
        )

    if batch_time > datetime.now(timezone.utc):
        raise ValueError("Batch time cannot be in the future")

    batch_id = batch_time.strftime("inc_%Y%m%dT%H%M%SZ")
    ingestion_date = batch_time.date().isoformat()

    logger.info(
        "Starting incremental batch | Batch=%s",
        batch_id
    )

    datasets, statistics = generate_incremental(
        batch_time
    )

    results = []

    for entity, records in datasets.items():

        if not records:
            continue

        result = upload_records(
            entity,
            records,
            batch_id,
            ingestion_date
        )

        results.append(result)

    logger.info(
        "Incremental statistics: %s",
        json.dumps(statistics)
    )

    return {
        "status": "success",
        "mode": "incremental",
        "batch_id": batch_id,
        "statistics": statistics,
        "results": results
    }


def lambda_handler(event, context):

    mode = event.get("mode")

    if mode == "backfill":
        return backfill_handler(event, context)

    if mode == "incremental":
        return incremental_handler(event, context)

    raise ValueError(f"Unsupported mode: {mode}")
