import json
import logging
import os
import uuid
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from django.conf import settings

from kafka_utils.utils import delivery_callback
from kafka_utils.utils import get_producer
from kafka_utils.utils import UPLOAD_TOPIC
from masu.util.aws.common import copy_data_to_s3_bucket

LOG = logging.getLogger(__name__)

PRESIGNED_URL_EXPIRATION = 3600


class PublishError(Exception):
    pass


def _get_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("S3_ENDPOINT", getattr(settings, "S3_ENDPOINT", "")),
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", ""),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
        region_name=os.environ.get("S3_REGION", "us-east-1"),
        config=BotoConfig(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
        verify=os.environ.get("AWS_CA_BUNDLE", True),
    )


def upload_to_s3(tarball_path, cluster_id, org_id):
    request_id = str(uuid.uuid4())
    s3_path = f"thanos_bridge/{org_id}/{cluster_id}"
    filename = Path(tarball_path).name

    with open(tarball_path, "rb") as file_data:
        copy_data_to_s3_bucket(
            request_id,
            s3_path,
            filename,
            file_data,
            metadata={"cluster_id": cluster_id, "org_id": org_id},
        )

    s3_key = f"{s3_path}/{filename}"
    bucket_name = os.environ.get("S3_BUCKET_NAME", getattr(settings, "S3_BUCKET_NAME", "koku-bucket"))

    s3_client = _get_s3_client()
    presigned_url = s3_client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket_name, "Key": s3_key},
        ExpiresIn=PRESIGNED_URL_EXPIRATION,
    )

    LOG.info(f"Uploaded tarball to S3: {s3_key} for cluster {cluster_id}")
    return request_id, presigned_url


def publish_to_kafka(request_id, org_id, s3_url):
    message = {
        "request_id": request_id,
        "b64_identity": "",
        "org_id": org_id,
        "url": s3_url,
        "timestamp": "",
    }

    producer = get_producer()
    headers = [("service", b"hccm")]

    try:
        producer.produce(
            UPLOAD_TOPIC,
            value=json.dumps(message).encode("utf-8"),
            headers=headers,
            callback=delivery_callback,
        )
        producer.flush(timeout=30)
    except Exception as err:
        LOG.error(f"Failed to publish Kafka message for request {request_id}", exc_info=err)
        raise PublishError(f"Kafka publish failed: {err}") from err

    LOG.info(f"Published Kafka message to {UPLOAD_TOPIC} for request {request_id}")


def upload_and_publish(tarball_path, cluster_id, org_id):
    request_id, s3_url = upload_to_s3(tarball_path, cluster_id, org_id)
    publish_to_kafka(request_id, org_id, s3_url)
    return request_id
