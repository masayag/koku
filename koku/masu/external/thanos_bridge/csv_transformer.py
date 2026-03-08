import logging
import re
from datetime import datetime
from datetime import timezone

import pandas as pd

LOG = logging.getLogger(__name__)

OCP_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S +0000 UTC"
LABEL_PREFIX_PATTERN = re.compile(r"^label_(.+)$")
SECONDS_PER_HOUR = 3600


def format_ocp_datetime(dt):
    if isinstance(dt, (int, float)):
        dt = datetime.fromtimestamp(dt, tz=timezone.utc)
    return dt.strftime(OCP_DATETIME_FORMAT)


def extract_labels_from_metric(metric_labels, prefix_pattern="label_"):
    label_pairs = []
    for key, value in sorted(metric_labels.items()):
        if key.startswith(prefix_pattern):
            label_pairs.append(f"{key}:{value}")
    return "|".join(label_pairs)


def build_interval_timestamps(timestamp, step_seconds=SECONDS_PER_HOUR):
    interval_start = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    interval_end = datetime.fromtimestamp(timestamp + step_seconds, tz=timezone.utc)
    return format_ocp_datetime(interval_start), format_ocp_datetime(interval_end)


class CsvTransformer:
    def __init__(self, report_period_start, report_period_end, step_seconds=SECONDS_PER_HOUR):
        self._report_period_start = format_ocp_datetime(report_period_start)
        self._report_period_end = format_ocp_datetime(report_period_end)
        self._step_seconds = step_seconds

    def transform_pod_usage(self, query_results_by_name):
        rows = []
        node_data = self._collect_node_data(query_results_by_name)
        node_roles = self._collect_node_roles(query_results_by_name)
        pod_label_data = self._collect_label_data(
            query_results_by_name.get("pod-labels", []), "label_"
        )

        pod_value_queries = [
            ("pod-usage-cpu-cores", "pod_usage_cpu_core_seconds"),
            ("pod-request-cpu-cores", "pod_request_cpu_core_seconds"),
            ("pod-limit-cpu-cores", "pod_limit_cpu_core_seconds"),
            ("pod-usage-memory-bytes", "pod_usage_memory_byte_seconds"),
            ("pod-request-memory-bytes", "pod_request_memory_byte_seconds"),
            ("pod-limit-memory-bytes", "pod_limit_memory_byte_seconds"),
        ]

        pod_intervals = self._build_keyed_interval_values(
            query_results_by_name, pod_value_queries, key_labels=["pod", "namespace"]
        )

        for (pod, namespace), intervals in pod_intervals.items():
            for timestamp, values in sorted(intervals.items()):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                node = values.get("node", "")
                node_key = node
                node_caps = node_data.get(node_key, {}).get(timestamp, {})
                resource_id = node_caps.get("provider_id", "")
                pod_labels = pod_label_data.get((pod, namespace), "")

                row = {
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "pod": pod,
                    "namespace": namespace,
                    "node": node,
                    "resource_id": resource_id,
                    "pod_usage_cpu_core_seconds": values.get("pod_usage_cpu_core_seconds", ""),
                    "pod_request_cpu_core_seconds": values.get("pod_request_cpu_core_seconds", ""),
                    "pod_limit_cpu_core_seconds": values.get("pod_limit_cpu_core_seconds", ""),
                    "pod_usage_memory_byte_seconds": values.get("pod_usage_memory_byte_seconds", ""),
                    "pod_request_memory_byte_seconds": values.get("pod_request_memory_byte_seconds", ""),
                    "pod_limit_memory_byte_seconds": values.get("pod_limit_memory_byte_seconds", ""),
                    "node_capacity_cpu_cores": node_caps.get("node_capacity_cpu_cores", ""),
                    "node_capacity_cpu_core_seconds": node_caps.get("node_capacity_cpu_core_seconds", ""),
                    "node_capacity_memory_bytes": node_caps.get("node_capacity_memory_bytes", ""),
                    "node_capacity_memory_byte_seconds": node_caps.get("node_capacity_memory_byte_seconds", ""),
                    "node_role": node_roles.get(node, ""),
                    "pod_labels": pod_labels,
                }
                rows.append(row)

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._pod_usage_columns()))

    def transform_storage_usage(self, query_results_by_name):
        rows = []
        pv_pod_info = self._build_pv_pod_mapping(query_results_by_name.get("persistentvolume-pod-info", []))
        pv_metadata = self._collect_pv_metadata(query_results_by_name.get("persistentvolume-labels", []))
        pv_label_data = self._collect_label_data(
            query_results_by_name.get("persistentvolume-labels", []), "label_"
        )
        pvc_label_data = self._collect_label_data(
            query_results_by_name.get("persistentvolumeclaim-labels", []), "label_"
        )

        volume_value_queries = [
            ("persistentvolumeclaim-capacity-bytes", "persistentvolumeclaim_capacity_byte_seconds"),
            ("persistentvolumeclaim-request-bytes", "volume_request_storage_byte_seconds"),
            ("persistentvolumeclaim-usage-bytes", "persistentvolumeclaim_usage_byte_seconds"),
        ]

        volume_intervals = self._build_keyed_interval_values(
            query_results_by_name, volume_value_queries, key_labels=["volumename"]
        )

        for (volumename,), intervals in volume_intervals.items():
            for timestamp, values in sorted(intervals.items()):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                pv_info = pv_pod_info.get(volumename, {})
                cap_bytes = values.get("persistentvolumeclaim_capacity_bytes", "")

                pv_meta = pv_metadata.get(volumename, {})

                row = {
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "namespace": pv_info.get("namespace", ""),
                    "pod": pv_info.get("pod", ""),
                    "node": values.get("node", ""),
                    "persistentvolumeclaim": pv_info.get("persistentvolumeclaim", ""),
                    "persistentvolume": volumename,
                    "storageclass": values.get("storageclass", ""),
                    "csi_driver": pv_meta.get("csi_driver", ""),
                    "csi_volume_handle": pv_meta.get("csi_volume_handle", ""),
                    "persistentvolumeclaim_capacity_bytes": cap_bytes,
                    "persistentvolumeclaim_capacity_byte_seconds": values.get("persistentvolumeclaim_capacity_byte_seconds", ""),
                    "volume_request_storage_byte_seconds": values.get("volume_request_storage_byte_seconds", ""),
                    "persistentvolumeclaim_usage_byte_seconds": values.get("persistentvolumeclaim_usage_byte_seconds", ""),
                    "persistentvolume_labels": pv_label_data.get((volumename,), ""),
                    "persistentvolumeclaim_labels": pvc_label_data.get((volumename,), ""),
                }
                rows.append(row)

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._storage_columns()))

    def transform_node_labels(self, query_results_by_name):
        rows = []
        label_results = query_results_by_name.get("node-labels", [])
        for series in label_results:
            metric = series.get("metric", {})
            node = metric.get("node", "")
            labels = extract_labels_from_metric(metric, "label_")
            for timestamp, _ in series.get("values", []):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                rows.append({
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "node": node,
                    "node_labels": labels,
                })

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._node_label_columns()))

    def transform_namespace_labels(self, query_results_by_name):
        rows = []
        label_results = query_results_by_name.get("namespace-labels", [])
        for series in label_results:
            metric = series.get("metric", {})
            namespace = metric.get("namespace", "")
            labels = extract_labels_from_metric(metric, "label_")
            for timestamp, _ in series.get("values", []):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                rows.append({
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "namespace": namespace,
                    "namespace_labels": labels,
                })

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._namespace_label_columns()))

    def transform_vm_usage(self, query_results_by_name):
        rows = []
        vm_info_data = self._collect_vm_info(query_results_by_name.get("vm_info", []))
        vm_label_data = self._collect_label_data(
            query_results_by_name.get("vm_labels", []), "label_"
        )

        vm_value_queries = [
            ("vm_cpu_limit_cores", "vm_cpu_limit_core_seconds"),
            ("vm_cpu_request_cores", "vm_cpu_request_core_seconds"),
            ("vm_cpu_request_sockets", "vm_cpu_request_socket_seconds"),
            ("vm_cpu_request_threads", "vm_cpu_request_thread_seconds"),
            ("vm_cpu_usage", "vm_cpu_usage_total_seconds"),
            ("vm_memory_limit_bytes", "vm_memory_limit_byte_seconds"),
            ("vm_memory_request_bytes", "vm_memory_request_byte_seconds"),
            ("vm_memory_usage", "vm_memory_usage_byte_seconds"),
            ("vm_disk_allocated_size", "vm_disk_allocated_size_byte_seconds"),
        ]

        vm_intervals = self._build_keyed_interval_values(
            query_results_by_name, vm_value_queries, key_labels=["name", "namespace"]
        )

        for (vm_name, namespace), intervals in vm_intervals.items():
            for timestamp, values in sorted(intervals.items()):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                info = vm_info_data.get((vm_name, namespace), {})
                vm_labels = vm_label_data.get((vm_name, namespace), "")

                raw_cpu_limit = self._get_raw_value(query_results_by_name, "vm_cpu_limit_cores", ["name", "namespace"], (vm_name, namespace), timestamp)
                raw_cpu_request = self._get_raw_value(query_results_by_name, "vm_cpu_request_cores", ["name", "namespace"], (vm_name, namespace), timestamp)
                raw_cpu_sockets = self._get_raw_value(query_results_by_name, "vm_cpu_request_sockets", ["name", "namespace"], (vm_name, namespace), timestamp)
                raw_cpu_threads = self._get_raw_value(query_results_by_name, "vm_cpu_request_threads", ["name", "namespace"], (vm_name, namespace), timestamp)
                raw_mem_limit = self._get_raw_value(query_results_by_name, "vm_memory_limit_bytes", ["name", "namespace"], (vm_name, namespace), timestamp)
                raw_mem_request = self._get_raw_value(query_results_by_name, "vm_memory_request_bytes", ["name", "namespace"], (vm_name, namespace), timestamp)

                row = {
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "node": info.get("node", ""),
                    "namespace": namespace,
                    "vm_name": vm_name,
                    "resource_id": info.get("provider_id", ""),
                    "vm_instance_type": info.get("instance_type", ""),
                    "vm_os": info.get("os", ""),
                    "vm_guest_os_arch": info.get("guest_os_arch", ""),
                    "vm_guest_os_name": info.get("guest_os_name", ""),
                    "vm_guest_os_version": info.get("guest_os_version_id", ""),
                    "vm_uptime_total_seconds": values.get("vm_uptime_total_seconds", ""),
                    "vm_cpu_limit_cores": raw_cpu_limit,
                    "vm_cpu_limit_core_seconds": values.get("vm_cpu_limit_core_seconds", ""),
                    "vm_cpu_request_cores": raw_cpu_request,
                    "vm_cpu_request_core_seconds": values.get("vm_cpu_request_core_seconds", ""),
                    "vm_cpu_request_sockets": raw_cpu_sockets,
                    "vm_cpu_request_socket_seconds": values.get("vm_cpu_request_socket_seconds", ""),
                    "vm_cpu_request_threads": raw_cpu_threads,
                    "vm_cpu_request_thread_seconds": values.get("vm_cpu_request_thread_seconds", ""),
                    "vm_cpu_usage_total_seconds": values.get("vm_cpu_usage_total_seconds", ""),
                    "vm_memory_limit_bytes": raw_mem_limit,
                    "vm_memory_limit_byte_seconds": values.get("vm_memory_limit_byte_seconds", ""),
                    "vm_memory_request_bytes": raw_mem_request,
                    "vm_memory_request_byte_seconds": values.get("vm_memory_request_byte_seconds", ""),
                    "vm_memory_usage_byte_seconds": values.get("vm_memory_usage_byte_seconds", ""),
                    "vm_device": values.get("device", ""),
                    "vm_volume_mode": values.get("volume_mode", ""),
                    "vm_persistentvolumeclaim_name": values.get("persistentvolumeclaim", ""),
                    "vm_disk_allocated_size_byte_seconds": values.get("vm_disk_allocated_size_byte_seconds", ""),
                    "vm_labels": vm_labels,
                }
                rows.append(row)

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._vm_usage_columns()))

    def transform_gpu_usage(self, query_results_by_name):
        rows = []
        capacity_data = self._build_gpu_capacity_data(query_results_by_name.get("nvidia-gpu-memory-capacity-mib", []))
        util_results = query_results_by_name.get("nvidia-gpu-utilization", [])

        for series in util_results:
            metric = series.get("metric", {})
            node = metric.get("Hostname", "")
            namespace = metric.get("exported_namespace", "")
            pod = metric.get("exported_pod", "")
            gpu_uuid = metric.get("UUID", "")
            model_name = metric.get("modelName", "")
            cap_info = capacity_data.get((pod, namespace, node), {})

            for timestamp, value in series.get("values", []):
                interval_start, interval_end = build_interval_timestamps(timestamp, self._step_seconds)
                uptime = float(value) * self._step_seconds

                rows.append({
                    "report_period_start": self._report_period_start,
                    "report_period_end": self._report_period_end,
                    "interval_start": interval_start,
                    "interval_end": interval_end,
                    "node": node,
                    "namespace": namespace,
                    "pod": pod,
                    "gpu_uuid": gpu_uuid,
                    "gpu_model_name": model_name,
                    "gpu_vendor_name": cap_info.get("vendor_name", ""),
                    "gpu_memory_capacity_mib": cap_info.get("gpu_memory_capacity_mib", ""),
                    "gpu_pod_uptime": uptime,
                })

        return pd.DataFrame(rows) if rows else pd.DataFrame(columns=sorted(self._gpu_usage_columns()))

    def _collect_node_roles(self, query_results_by_name):
        node_roles = {}
        for series in query_results_by_name.get("node-role", []):
            metric = series.get("metric", {})
            node = metric.get("node", "")
            role = metric.get("role", "")
            if node and role:
                node_roles[node] = role
        return node_roles

    def _collect_pv_metadata(self, results):
        pv_meta = {}
        for series in results:
            metric = series.get("metric", {})
            pv = metric.get("persistentvolume", "")
            volumename = pv
            if not volumename:
                continue
            pv_meta[volumename] = {
                "csi_driver": metric.get("csi_driver", ""),
                "csi_volume_handle": metric.get("csi_volume_handle", ""),
                "storageclass": metric.get("storageclass", ""),
            }
        return pv_meta

    def _collect_node_data(self, query_results_by_name):
        node_data = {}
        node_queries = [
            ("node-capacity-cpu-cores", "node_capacity_cpu_cores", "node_capacity_cpu_core_seconds", "max"),
            ("node-capacity-memory-bytes", "node_capacity_memory_bytes", "node_capacity_memory_byte_seconds", "max"),
        ]
        for query_name, raw_col, seconds_col, _ in node_queries:
            for series in query_results_by_name.get(query_name, []):
                metric = series.get("metric", {})
                node = metric.get("node", "")
                provider_id = metric.get("provider_id", "")
                if node not in node_data:
                    node_data[node] = {}
                for timestamp, value in series.get("values", []):
                    ts = int(float(timestamp))
                    if ts not in node_data[node]:
                        node_data[node][ts] = {"provider_id": provider_id}
                    node_data[node][ts][raw_col] = float(value)
                    node_data[node][ts][seconds_col] = float(value) * self._step_seconds
        return node_data

    def _collect_label_data(self, results, prefix):
        label_map = {}
        for series in results:
            metric = series.get("metric", {})
            labels = extract_labels_from_metric(metric, prefix)
            row_key_labels = [
                v for k, v in sorted(metric.items())
                if k in ("node", "namespace", "pod", "name", "persistentvolume", "volumename")
            ]
            key = tuple(row_key_labels) if row_key_labels else ("",)
            label_map[key] = labels
        return label_map

    def _collect_vm_info(self, results):
        vm_info = {}
        for series in results:
            metric = series.get("metric", {})
            vm_name = metric.get("name", "")
            namespace = metric.get("namespace", "")
            vm_info[(vm_name, namespace)] = {
                "node": metric.get("node", ""),
                "provider_id": metric.get("provider_id", ""),
                "instance_type": metric.get("instance_type", ""),
                "os": metric.get("os", ""),
                "guest_os_arch": metric.get("guest_os_arch", ""),
                "guest_os_name": metric.get("guest_os_name", ""),
                "guest_os_version_id": metric.get("guest_os_version_id", ""),
            }
        return vm_info

    def _build_pv_pod_mapping(self, results):
        pv_map = {}
        for series in results:
            metric = series.get("metric", {})
            volumename = metric.get("volumename", "")
            pv_map[volumename] = {
                "namespace": metric.get("namespace", ""),
                "pod": metric.get("pod", ""),
                "persistentvolumeclaim": metric.get("persistentvolumeclaim", ""),
            }
        return pv_map

    def _build_gpu_capacity_data(self, results):
        cap_data = {}
        for series in results:
            metric = series.get("metric", {})
            pod = metric.get("pod", "")
            namespace = metric.get("namespace", "")
            node = metric.get("node", "")
            cap_data[(pod, namespace, node)] = {
                "vendor_name": metric.get("resource", ""),
                "gpu_memory_capacity_mib": metric.get("label_nvidia_com_gpu_memory", ""),
            }
        return cap_data

    def _build_keyed_interval_values(self, query_results_by_name, query_col_pairs, key_labels):
        keyed_intervals = {}
        for query_name, col_name in query_col_pairs:
            for series in query_results_by_name.get(query_name, []):
                metric = series.get("metric", {})
                key = tuple(metric.get(label, "") for label in key_labels)
                if key not in keyed_intervals:
                    keyed_intervals[key] = {}
                for timestamp, value in series.get("values", []):
                    ts = int(float(timestamp))
                    if ts not in keyed_intervals[key]:
                        keyed_intervals[key][ts] = {}
                    node = metric.get("node", "")
                    if node:
                        keyed_intervals[key][ts]["node"] = node
                    for extra_label in ["storageclass", "device", "volume_mode", "persistentvolumeclaim"]:
                        if extra_label in metric:
                            keyed_intervals[key][ts][extra_label] = metric[extra_label]
                    keyed_intervals[key][ts][col_name] = float(value) * self._step_seconds
        return keyed_intervals

    def _get_raw_value(self, query_results_by_name, query_name, key_labels, key, timestamp):
        for series in query_results_by_name.get(query_name, []):
            metric = series.get("metric", {})
            series_key = tuple(metric.get(label, "") for label in key_labels)
            if series_key == key:
                for ts, value in series.get("values", []):
                    if int(float(ts)) == timestamp:
                        return float(value)
        return ""

    def _pod_usage_columns(self):
        return [
            "report_period_start", "report_period_end", "pod", "namespace", "node",
            "resource_id", "interval_start", "interval_end",
            "pod_usage_cpu_core_seconds", "pod_request_cpu_core_seconds",
            "pod_limit_cpu_core_seconds", "pod_usage_memory_byte_seconds",
            "pod_request_memory_byte_seconds", "pod_limit_memory_byte_seconds",
            "node_capacity_cpu_cores", "node_capacity_cpu_core_seconds",
            "node_capacity_memory_bytes", "node_capacity_memory_byte_seconds",
            "node_role", "pod_labels",
        ]

    def _storage_columns(self):
        return [
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "namespace", "pod", "node", "persistentvolumeclaim", "persistentvolume",
            "storageclass", "csi_driver", "csi_volume_handle",
            "persistentvolumeclaim_capacity_bytes", "persistentvolumeclaim_capacity_byte_seconds",
            "volume_request_storage_byte_seconds", "persistentvolumeclaim_usage_byte_seconds",
            "persistentvolume_labels", "persistentvolumeclaim_labels",
        ]

    def _node_label_columns(self):
        return [
            "report_period_start", "report_period_end", "node", "interval_start",
            "interval_end", "node_labels",
        ]

    def _namespace_label_columns(self):
        return [
            "report_period_start", "report_period_end", "interval_start",
            "interval_end", "namespace", "namespace_labels",
        ]

    def _vm_usage_columns(self):
        return [
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "node", "namespace", "vm_name", "resource_id", "vm_instance_type", "vm_os",
            "vm_guest_os_arch", "vm_guest_os_name", "vm_guest_os_version",
            "vm_uptime_total_seconds", "vm_cpu_limit_cores", "vm_cpu_limit_core_seconds",
            "vm_cpu_request_cores", "vm_cpu_request_core_seconds",
            "vm_cpu_request_sockets", "vm_cpu_request_socket_seconds",
            "vm_cpu_request_threads", "vm_cpu_request_thread_seconds",
            "vm_cpu_usage_total_seconds", "vm_memory_limit_bytes",
            "vm_memory_limit_byte_seconds", "vm_memory_request_bytes",
            "vm_memory_request_byte_seconds", "vm_memory_usage_byte_seconds",
            "vm_device", "vm_volume_mode", "vm_persistentvolumeclaim_name",
            "vm_disk_allocated_size_byte_seconds", "vm_labels",
        ]

    def _gpu_usage_columns(self):
        return [
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "node", "namespace", "pod", "gpu_uuid", "gpu_model_name",
            "gpu_vendor_name", "gpu_memory_capacity_mib", "gpu_pod_uptime",
        ]
