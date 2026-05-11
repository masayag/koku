#
# Copyright 2021 Red Hat Inc.
# SPDX-License-Identifier: Apache-2.0
#
"""Central Unleash feature flag name constants (cost-management.backend.*)."""

# Historical names — imported by other apps via masu.processor
GCP_UNATTRIBUTED_STORAGE_UNLEASH_FLAG = "cost-management.backend.unattributed_storage_gcp"
OCP_GPU_COST_MODEL_UNLEASH_FLAG = "cost-management.backend.ocp_gpu_cost_model"
TAG_QUERY_RATE_LIMIT_FLAG = "cost-management.backend.rate-limit-tag-queries"
DISABLE_PRICE_LIST_UNLEASH_FLAG = "cost-management.backend.disable_price_list"
COST_MODEL_WRITE_FREEZE_FLAG = "cost-management.backend.disable-cost-model-writes"
COST_BREAKDOWN_RTU_UNLEASH_FLAG = "cost-management.backend.cost_breakdown_rates_to_usage"

ENABLE_PURGE_TRINO_FILES_FLAG = "cost-management.backend.enable-purge-turnpike"
DISABLE_CLOUD_SOURCE_PROCESSING_FLAG = "cost-management.backend.disable-cloud-source-processing"
DISABLE_SUMMARY_PROCESSING_FLAG = "cost-management.backend.disable-summary-processing"
DISABLE_OCP_ON_CLOUD_SUMMARY_FLAG = "cost-management.backend.disable-ocp-on-cloud-summary"

LARGE_CUSTOMER_FLAG = "cost-management.backend.large-customer"
PENALTY_CUSTOMER_FLAG = "cost-management.backend.penalty-customer"
LARGE_CUSTOMER_RATE_LIMIT_FLAG = "cost-management.backend.large-customer.rate-limit"
ENABLE_DATA_VALIDATION_FLAG = "cost-management.backend.enable_data_validation"
DISABLE_SOURCE_FLAG = "cost-management.backend.disable-source"
DISABLE_INGRESS_RATE_LIMIT_FLAG = "cost-management.backend.disable-ingress-rate-limit"
OVERRIDE_CUSTOMER_GROUP_BY_LIMIT_FLAG = "cost-management.backend.override_customer_group_by_limit"

FEATURE_4403_EC2_COMPUTE_PROCESSING_FLAG = "cost-management.backend.feature-4403-enable-ec2-compute-processing"
IS_TAG_PROCESSING_DISABLED_FLAG = "cost-management.backend.is_tag_processing_disabled"
INGRESS_RBAC_GRACE_PERIOD_ENABLED_FLAG = "cost-management.backend.ingress-rbac-grace-period-enabled"

HCS_DATA_PROCESSOR_FLAG = "cost-management.backend.hcs-data-processor"
SUBS_DATA_EXTRACTION_FLAG = "cost-management.backend.subs-data-extraction"
SUBS_DATA_MESSAGING_FLAG = "cost-management.backend.subs-data-messaging"
