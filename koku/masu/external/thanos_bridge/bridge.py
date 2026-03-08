import logging
import os
import re
import shutil
from datetime import datetime
from datetime import timedelta
from datetime import timezone

from masu.external.thanos_bridge.cluster_mapper import get_active_ocp_clusters
from masu.external.thanos_bridge.csv_transformer import CsvTransformer
from masu.external.thanos_bridge.manifest_builder import build_manifest
from masu.external.thanos_bridge.packager import package_reports
from masu.external.thanos_bridge.publisher import upload_and_publish
from masu.external.thanos_bridge.queries import COST_QUERY_GROUPS
from masu.external.thanos_bridge.thanos_client import ThanosClient
from masu.external.thanos_bridge.thanos_client import ThanosClientError

LOG = logging.getLogger(__name__)

_PROMQL_SKIP_WORDS = frozenset({
    "abs", "absent", "absent_over_time", "avg", "avg_over_time",
    "bool", "bottomk", "by",
    "ceil", "changes", "clamp", "clamp_max", "clamp_min",
    "count", "count_over_time", "count_values",
    "day_of_month", "day_of_week", "day_of_year", "days_in_month",
    "delta", "deriv",
    "exp",
    "floor",
    "group", "group_left", "group_right",
    "histogram_quantile", "holt_winters", "hour",
    "idelta", "ignoring", "increase", "irate",
    "label_join", "label_replace", "last_over_time", "ln", "log10", "log2",
    "max", "max_over_time", "min", "min_over_time", "minute", "month",
    "offset", "on", "or", "and", "unless",
    "predict_linear", "present_over_time",
    "quantile", "quantile_over_time",
    "rate", "resets", "round",
    "scalar", "sgn", "sort", "sort_desc", "sqrt",
    "stddev", "stddev_over_time", "stdvar", "stdvar_over_time",
    "sum", "sum_over_time",
    "time", "timestamp", "topk",
    "vector",
    "without",
    "year",
})

_LABEL_CONTEXT_KEYWORDS = frozenset({
    "by", "on", "group_left", "group_right", "without", "ignoring",
})


class ThanosBridgeError(Exception):
    pass


def run_bridge(
    thanos_url=None,
    time_window_hours=None,
    query_timeout=None,
):
    thanos_url = thanos_url or os.environ.get("THANOS_QUERY_URL", "")
    time_window_hours = time_window_hours or int(os.environ.get("THANOS_BRIDGE_TIME_WINDOW_HOURS", "6"))
    query_timeout = query_timeout or int(os.environ.get("THANOS_BRIDGE_QUERY_TIMEOUT", "120"))

    if not thanos_url:
        LOG.error("THANOS_QUERY_URL is not configured, skipping Thanos Bridge run")
        return

    clusters = get_active_ocp_clusters()
    if not clusters:
        LOG.info("No active OCP clusters found, skipping Thanos Bridge run")
        return

    now = datetime.now(tz=timezone.utc)
    window_end = now.replace(minute=0, second=0, microsecond=0)
    window_start = window_end - timedelta(hours=time_window_hours)

    report_period_start = window_start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month = (report_period_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    report_period_end = next_month

    client = ThanosClient(base_url=thanos_url, timeout=query_timeout)
    processed = 0
    failed = 0

    try:
        for cluster in clusters:
            try:
                _process_cluster(
                    client=client,
                    cluster=cluster,
                    window_start=window_start,
                    window_end=window_end,
                    report_period_start=report_period_start,
                    report_period_end=report_period_end,
                )
                processed += 1
            except Exception as err:
                failed += 1
                LOG.error(
                    f"Thanos Bridge failed for cluster {cluster.cluster_id}",
                    exc_info=err,
                )
    finally:
        client.close()

    LOG.info(
        f"Thanos Bridge run complete: {processed} clusters processed, {failed} failed"
    )


def _process_cluster(client, cluster, window_start, window_end, report_period_start, report_period_end):
    LOG.info(f"Processing cluster {cluster.cluster_id} ({window_start} to {window_end})")

    query_results = _execute_all_queries(client, cluster.cluster_id, window_start, window_end)

    transformer = CsvTransformer(
        report_period_start=report_period_start,
        report_period_end=report_period_end,
    )

    dataframes = {
        "pod_usage": transformer.transform_pod_usage(query_results),
        "storage_usage": transformer.transform_storage_usage(query_results),
        "node_labels": transformer.transform_node_labels(query_results),
        "namespace_labels": transformer.transform_namespace_labels(query_results),
        "vm_usage": transformer.transform_vm_usage(query_results),
        "gpu_usage": transformer.transform_gpu_usage(query_results),
    }

    non_empty = {k: v for k, v in dataframes.items() if v is not None and not v.empty}
    if not non_empty:
        LOG.warning(f"No data returned from Thanos for cluster {cluster.cluster_id}")
        return

    csv_filenames = [f"{k}.csv" for k in non_empty]
    manifest_dict = build_manifest(
        cluster_id=cluster.cluster_id,
        window_start=window_start,
        window_end=window_end,
        csv_filenames=csv_filenames,
    )

    tarball_path, temp_dir = package_reports(manifest_dict, non_empty, cluster.cluster_id)

    try:
        request_id = upload_and_publish(tarball_path, cluster.cluster_id, cluster.org_id)
        LOG.info(
            f"Thanos Bridge published data for cluster {cluster.cluster_id}, "
            f"request_id={request_id}, reports={list(non_empty.keys())}"
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _execute_all_queries(client, cluster_id, window_start, window_end):
    all_results = {}

    for group_name, queries in COST_QUERY_GROUPS.items():
        for query_def in queries:
            promql = _inject_cluster_id(query_def.promql, cluster_id)
            try:
                results = client.query_range(
                    promql=promql,
                    start=window_start,
                    end=window_end,
                )
                all_results[query_def.name] = results
            except ThanosClientError as err:
                LOG.warning(
                    f"Query '{query_def.name}' failed for cluster {cluster_id}: {err}"
                )
                all_results[query_def.name] = []

    return all_results


def _inject_cluster_id(promql, cluster_id):
    if not cluster_id:
        return promql

    label = f'clusterID="{cluster_id}"'
    result = []
    i = 0
    n = len(promql)
    paren_context = []
    pending_keyword = None
    brace_depth = 0
    bracket_depth = 0

    while i < n:
        ch = promql[i]

        if brace_depth > 0:
            if ch == "}":
                brace_depth -= 1
            elif ch == "{":
                brace_depth += 1
            result.append(ch)
            i += 1
            continue

        if bracket_depth > 0:
            if ch == "]":
                bracket_depth -= 1
            elif ch == "[":
                bracket_depth += 1
            result.append(ch)
            i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            result.append(ch)
            i += 1
            while i < n and promql[i] != quote:
                result.append(promql[i])
                i += 1
            if i < n:
                result.append(promql[i])
                i += 1
            continue

        if ch == " ":
            result.append(ch)
            i += 1
            continue

        if ch.isalpha() or ch in ("_", ":"):
            j = i
            while j < n and (promql[j].isalnum() or promql[j] in ("_", ":")):
                j += 1
            word = promql[i:j]

            k = j
            while k < n and promql[k] == " ":
                k += 1
            next_ch = promql[k] if k < n else ""

            if word in _PROMQL_SKIP_WORDS:
                result.append(word)
                if next_ch == "(":
                    pending_keyword = word
                else:
                    pending_keyword = None
                i = j
                continue

            in_label_ctx = paren_context and paren_context[-1] in _LABEL_CONTEXT_KEYWORDS

            if in_label_ctx:
                result.append(word)
                i = j
                continue

            if next_ch == "(":
                result.append(word)
                pending_keyword = ""
                i = j
                continue

            if next_ch == "{":
                result.append(word)
                result.append(promql[j:k])
                result.append("{")
                result.append(label)
                result.append(",")
                brace_depth = 1
                i = k + 1
                continue

            result.append(word)
            result.append("{")
            result.append(label)
            result.append("}")
            i = j
            continue

        if ch == "(":
            ctx = pending_keyword if pending_keyword is not None else ""
            paren_context.append(ctx)
            pending_keyword = None
            result.append(ch)
            i += 1
            continue

        if ch == ")":
            if paren_context:
                paren_context.pop()
            result.append(ch)
            i += 1
            continue

        if ch == "{":
            brace_depth += 1
            result.append(ch)
            i += 1
            continue

        if ch == "[":
            bracket_depth += 1
            result.append(ch)
            i += 1
            continue

        pending_keyword = None
        result.append(ch)
        i += 1

    return "".join(result)
