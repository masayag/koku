#
# Copyright 2021 Red Hat Inc.
# SPDX-License-Identifier: Apache-2.0
#
"""Masu Processor."""
import logging
from uuid import UUID

from django.conf import settings
from rest_framework.serializers import ValidationError

from api.common import log_json
from koku.feature_flags import fallback_development_true
from koku.feature_flags import UNLEASH_CLIENT
from koku.unleash_flag_names import COST_BREAKDOWN_RTU_UNLEASH_FLAG
from koku.unleash_flag_names import COST_MODEL_WRITE_FREEZE_FLAG
from koku.unleash_flag_names import DISABLE_CLOUD_SOURCE_PROCESSING_FLAG
from koku.unleash_flag_names import DISABLE_INGRESS_RATE_LIMIT_FLAG
from koku.unleash_flag_names import DISABLE_OCP_ON_CLOUD_SUMMARY_FLAG
from koku.unleash_flag_names import DISABLE_PRICE_LIST_UNLEASH_FLAG
from koku.unleash_flag_names import DISABLE_SOURCE_FLAG
from koku.unleash_flag_names import DISABLE_SUMMARY_PROCESSING_FLAG
from koku.unleash_flag_names import ENABLE_DATA_VALIDATION_FLAG
from koku.unleash_flag_names import ENABLE_PURGE_TRINO_FILES_FLAG
from koku.unleash_flag_names import FEATURE_4403_EC2_COMPUTE_PROCESSING_FLAG
from koku.unleash_flag_names import GCP_UNATTRIBUTED_STORAGE_UNLEASH_FLAG
from koku.unleash_flag_names import INGRESS_RBAC_GRACE_PERIOD_ENABLED_FLAG
from koku.unleash_flag_names import IS_TAG_PROCESSING_DISABLED_FLAG
from koku.unleash_flag_names import LARGE_CUSTOMER_FLAG
from koku.unleash_flag_names import LARGE_CUSTOMER_RATE_LIMIT_FLAG
from koku.unleash_flag_names import OCP_GPU_COST_MODEL_UNLEASH_FLAG
from koku.unleash_flag_names import OVERRIDE_CUSTOMER_GROUP_BY_LIMIT_FLAG
from koku.unleash_flag_names import PENALTY_CUSTOMER_FLAG
from koku.unleash_flag_names import TAG_QUERY_RATE_LIMIT_FLAG
from masu.external import GZIP_COMPRESSED
from masu.external import UNCOMPRESSED

LOG = logging.getLogger(__name__)

ALLOWED_COMPRESSIONS = (UNCOMPRESSED, GZIP_COMPRESSED)


def is_feature_flag_enabled_by_schema(schema, feature_flag, dev_fallback=False):  # pragma: no cover
    """Generic method for checking if a feature flag is enabled."""
    context = {"schema": schema}
    if dev_fallback:
        return UNLEASH_CLIENT.is_enabled(feature_flag, context, fallback_development_true)
    else:
        return UNLEASH_CLIENT.is_enabled(feature_flag, context)


def is_purge_trino_files_enabled(schema):  # pragma: no cover
    """Helper to determine if schema is enabled for deleting trino files."""
    context = {"schema": schema}
    LOG.debug(f"is_purge_trino_files_enabled context: {context}")
    return UNLEASH_CLIENT.is_enabled(ENABLE_PURGE_TRINO_FILES_FLAG, context)


def is_cloud_source_processing_disabled(schema):  # pragma: no cover
    """Disable processing for a cloud source."""
    context = {"schema": schema}
    res = UNLEASH_CLIENT.is_enabled(DISABLE_CLOUD_SOURCE_PROCESSING_FLAG, context)
    if res:
        LOG.info(log_json(msg="processing disabled", context=context))

    return res


def is_summary_processing_disabled(schema):  # pragma: no cover
    """Disable summary processing."""
    context = {"schema": schema}
    res = UNLEASH_CLIENT.is_enabled(DISABLE_SUMMARY_PROCESSING_FLAG, context)
    if res:
        LOG.info(log_json(msg="summary processing disabled", context=context))

    return res


def is_ocp_on_cloud_summary_disabled(schema):  # pragma: no cover
    """Disable OCP on Cloud summary."""
    context = {"schema": schema}
    res = UNLEASH_CLIENT.is_enabled(DISABLE_OCP_ON_CLOUD_SUMMARY_FLAG, context)
    if res:
        LOG.info(log_json(msg="OCP-on-Cloud summary processing disabled", context=context))

    return res


def is_cost_model_writes_disabled(schema):  # pragma: no cover
    """Disable cost model writes during migration."""
    context = {"schema": schema}
    res = UNLEASH_CLIENT.is_enabled(COST_MODEL_WRITE_FREEZE_FLAG, context)
    if res:
        LOG.info(log_json(msg="cost model writes disabled for migration", context=context))

    return res


def is_customer_large(schema):  # pragma: no cover
    """Flag the customer as large."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(LARGE_CUSTOMER_FLAG, context)


def is_customer_penalty(schema):  # pragma: no cover
    """Flag the customer as penalised."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(PENALTY_CUSTOMER_FLAG, context)


def is_rate_limit_customer_large(schema):  # pragma: no cover
    """Flag the customer as large and to be rate limited."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(LARGE_CUSTOMER_RATE_LIMIT_FLAG, context)


def is_validation_enabled(schema):  # pragma: no cover
    """Flag if customer is enabled to run validation."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(ENABLE_DATA_VALIDATION_FLAG, context)


def is_source_disabled(source_uuid):  # pragma: no cover
    """
    Disable source processing

    params:
        source_uuid: unique identifer of source or provider
    """
    if isinstance(source_uuid, UUID):
        source_uuid = str(source_uuid)
    context = {"source_uuid": source_uuid}
    res = UNLEASH_CLIENT.is_enabled(DISABLE_SOURCE_FLAG, context)
    if res:
        LOG.info(log_json(msg="processing disabled for source", context=context))
    return res


def is_ingress_rate_limiting_disabled():  # pragma: no cover
    """Disable ingress rate limiting"""
    res = UNLEASH_CLIENT.is_enabled(DISABLE_INGRESS_RATE_LIMIT_FLAG)
    if res:
        LOG.info(log_json(msg="ingress rate limiting disabled"))
    return res


def check_group_by_limit(schema, group_by_length):
    """
    Checks to see if the customer has exceeded the group by limit.

    Raises a ValidationError if they have exceeded or returns false
    """
    limit = 2  # default
    if group_by_length <= limit:
        return
    context = {"schema": schema}
    if UNLEASH_CLIENT.is_enabled(OVERRIDE_CUSTOMER_GROUP_BY_LIMIT_FLAG, context):
        limit = settings.MAX_GROUP_BY
        if group_by_length <= limit:
            return
    raise ValidationError({"group_by": (f"Cost Management supports a max of {limit} group_by options.")})


def is_feature_cost_4403_ec2_compute_cost_enabled(schema):  # pragma: no cover
    """Should EC2 individual VM compute cost be enabled."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(FEATURE_4403_EC2_COMPUTE_PROCESSING_FLAG, context, fallback_development_true)


def is_tag_processing_disabled(schema):  # pragma: no cover
    """Flag the customer as tag processing disabled."""
    context = {"schema": schema}
    return UNLEASH_CLIENT.is_enabled(IS_TAG_PROCESSING_DISABLED_FLAG, context)


def is_ingress_rbac_grace_period_enabled(schema):  # pragma: no cover
    """Flag to enable ingress report processing."""
    context = {"schema": schema}
    enabled = UNLEASH_CLIENT.is_enabled(INGRESS_RBAC_GRACE_PERIOD_ENABLED_FLAG, context)
    return enabled
