import unittest
from datetime import datetime
from datetime import timezone

from masu.external.thanos_bridge.csv_transformer import build_interval_timestamps
from masu.external.thanos_bridge.csv_transformer import CsvTransformer
from masu.external.thanos_bridge.csv_transformer import extract_labels_from_metric
from masu.external.thanos_bridge.csv_transformer import format_ocp_datetime
from masu.external.thanos_bridge.csv_transformer import SECONDS_PER_HOUR

TIMESTAMP_1 = 1709251200
TIMESTAMP_2 = 1709254800


class TestFormatOcpDatetime(unittest.TestCase):
    def test_format_datetime_object(self):
        dt = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)
        result = format_ocp_datetime(dt)
        self.assertEqual(result, "2025-03-01 06:00:00 +0000 UTC")

    def test_format_unix_timestamp(self):
        result = format_ocp_datetime(TIMESTAMP_1)
        self.assertIn("+0000 UTC", result)
        self.assertIn("2024-03-01", result)


class TestExtractLabelsFromMetric(unittest.TestCase):
    def test_extract_labels_with_prefix(self):
        metric = {"label_app": "web", "label_env": "prod", "node": "node-1"}
        result = extract_labels_from_metric(metric, "label_")
        self.assertEqual(result, "label_app:web|label_env:prod")

    def test_no_matching_labels(self):
        metric = {"node": "node-1", "namespace": "default"}
        result = extract_labels_from_metric(metric, "label_")
        self.assertEqual(result, "")

    def test_labels_sorted_alphabetically(self):
        metric = {"label_z": "last", "label_a": "first", "label_m": "middle"}
        result = extract_labels_from_metric(metric, "label_")
        labels = result.split("|")
        self.assertEqual(labels[0], "label_a:first")
        self.assertEqual(labels[2], "label_z:last")


class TestBuildIntervalTimestamps(unittest.TestCase):
    def test_builds_start_and_end(self):
        start, end = build_interval_timestamps(TIMESTAMP_1, SECONDS_PER_HOUR)
        self.assertIn("+0000 UTC", start)
        self.assertIn("+0000 UTC", end)

    def test_end_is_one_step_after_start(self):
        start, end = build_interval_timestamps(TIMESTAMP_1, SECONDS_PER_HOUR)
        start_dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S +0000 UTC").replace(tzinfo=timezone.utc)
        end_dt = datetime.strptime(end, "%Y-%m-%d %H:%M:%S +0000 UTC").replace(tzinfo=timezone.utc)
        delta = (end_dt - start_dt).total_seconds()
        self.assertEqual(delta, SECONDS_PER_HOUR)


class TestCsvTransformerPodUsage(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)
        self.base_query_results = self._build_pod_query_results()

    def _build_pod_query_results(self):
        return {
            "pod-usage-cpu-cores": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "0.5"]],
                }
            ],
            "pod-request-cpu-cores": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "1.0"]],
                }
            ],
            "pod-limit-cpu-cores": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "2.0"]],
                }
            ],
            "pod-usage-memory-bytes": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "1048576"]],
                }
            ],
            "pod-request-memory-bytes": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "2097152"]],
                }
            ],
            "pod-limit-memory-bytes": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "4194304"]],
                }
            ],
            "node-capacity-cpu-cores": [
                {
                    "metric": {"node": "node-1", "provider_id": "aws://i-123"},
                    "values": [[TIMESTAMP_1, "8.0"]],
                }
            ],
            "node-capacity-memory-bytes": [
                {
                    "metric": {"node": "node-1", "provider_id": "aws://i-123"},
                    "values": [[TIMESTAMP_1, "33554432"]],
                }
            ],
            "node-role": [
                {
                    "metric": {"node": "node-1", "role": "worker"},
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
            "pod-labels": [
                {
                    "metric": {
                        "pod": "pod-1",
                        "namespace": "ns-1",
                        "label_app": "web",
                        "label_tier": "frontend",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
        }

    def test_produces_dataframe_with_expected_columns(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        expected_columns = {
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "pod", "namespace", "node", "resource_id",
            "pod_usage_cpu_core_seconds", "pod_request_cpu_core_seconds",
            "pod_limit_cpu_core_seconds", "pod_usage_memory_byte_seconds",
            "pod_request_memory_byte_seconds", "pod_limit_memory_byte_seconds",
            "node_capacity_cpu_cores", "node_capacity_cpu_core_seconds",
            "node_capacity_memory_bytes", "node_capacity_memory_byte_seconds",
            "node_role", "pod_labels",
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_cpu_usage_multiplied_by_step_seconds(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertAlmostEqual(row["pod_usage_cpu_core_seconds"], 0.5 * SECONDS_PER_HOUR)

    def test_cpu_request_multiplied_by_step_seconds(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertAlmostEqual(row["pod_request_cpu_core_seconds"], 1.0 * SECONDS_PER_HOUR)

    def test_cpu_limit_multiplied_by_step_seconds(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertAlmostEqual(row["pod_limit_cpu_core_seconds"], 2.0 * SECONDS_PER_HOUR)

    def test_memory_usage_multiplied_by_step_seconds(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertAlmostEqual(row["pod_usage_memory_byte_seconds"], 1048576 * SECONDS_PER_HOUR)

    def test_node_capacity_cpu_seconds_multiplied(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertAlmostEqual(row["node_capacity_cpu_core_seconds"], 8.0 * SECONDS_PER_HOUR)

    def test_node_capacity_cpu_raw_value(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertAlmostEqual(row["node_capacity_cpu_cores"], 8.0)

    def test_resource_id_from_provider_id(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertEqual(row["resource_id"], "aws://i-123")

    def test_pod_labels_pipe_delimited(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertIn("label_app:web", row["pod_labels"])
        self.assertIn("|", row["pod_labels"])

    def test_report_period_start_format(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertIn("2025-03-01", row["report_period_start"])
        self.assertIn("+0000 UTC", row["report_period_start"])

    def test_empty_results_returns_empty_dataframe(self):
        df = self.transformer.transform_pod_usage({})
        self.assertTrue(df.empty)

    def test_node_role_populated(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertEqual(row["node_role"], "worker")

    def test_node_role_empty_when_missing(self):
        results = self._build_pod_query_results()
        del results["node-role"]
        df = self.transformer.transform_pod_usage(results)
        row = df.iloc[0]
        self.assertEqual(row["node_role"], "")

    def test_pod_and_namespace_values(self):
        df = self.transformer.transform_pod_usage(self.base_query_results)
        row = df.iloc[0]
        self.assertEqual(row["pod"], "pod-1")
        self.assertEqual(row["namespace"], "ns-1")


class TestCsvTransformerStorageUsage(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def _build_storage_query_results(self):
        return {
            "persistentvolume-pod-info": [
                {
                    "metric": {
                        "namespace": "ns-1",
                        "pod": "pod-1",
                        "persistentvolumeclaim": "pvc-1",
                        "volumename": "pv-vol-1",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
            "persistentvolumeclaim-capacity-bytes": [
                {
                    "metric": {"persistentvolume": "pv-vol-1", "volumename": "pv-vol-1"},
                    "values": [[TIMESTAMP_1, "10737418240"]],
                }
            ],
            "persistentvolumeclaim-request-bytes": [
                {
                    "metric": {"volumename": "pv-vol-1"},
                    "values": [[TIMESTAMP_1, "5368709120"]],
                }
            ],
            "persistentvolumeclaim-usage-bytes": [
                {
                    "metric": {"volumename": "pv-vol-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "2147483648"]],
                }
            ],
            "persistentvolume-labels": [
                {
                    "metric": {
                        "persistentvolume": "pv-vol-1",
                        "storageclass": "gp3-csi",
                        "csi_driver": "ebs.csi.aws.com",
                        "csi_volume_handle": "vol-0abc123",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
            "persistentvolumeclaim-labels": [],
        }

    def test_produces_dataframe_with_expected_columns(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        expected_columns = {
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "namespace", "pod", "node", "persistentvolumeclaim", "persistentvolume",
            "storageclass", "csi_driver", "csi_volume_handle",
            "persistentvolumeclaim_capacity_bytes", "persistentvolumeclaim_capacity_byte_seconds",
            "volume_request_storage_byte_seconds", "persistentvolumeclaim_usage_byte_seconds",
            "persistentvolume_labels", "persistentvolumeclaim_labels",
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_capacity_byte_seconds_multiplied(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertAlmostEqual(row["persistentvolumeclaim_capacity_byte_seconds"], 10737418240 * SECONDS_PER_HOUR)

    def test_usage_byte_seconds_multiplied(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertAlmostEqual(row["persistentvolumeclaim_usage_byte_seconds"], 2147483648 * SECONDS_PER_HOUR)

    def test_pv_pod_mapping(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertEqual(row["pod"], "pod-1")
        self.assertEqual(row["namespace"], "ns-1")
        self.assertEqual(row["persistentvolumeclaim"], "pvc-1")

    def test_node_from_usage_query(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertEqual(row["node"], "node-1")

    def test_csi_driver_from_pv_labels(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertEqual(row["csi_driver"], "ebs.csi.aws.com")

    def test_csi_volume_handle_from_pv_labels(self):
        df = self.transformer.transform_storage_usage(self._build_storage_query_results())
        row = df.iloc[0]
        self.assertEqual(row["csi_volume_handle"], "vol-0abc123")

    def test_empty_results_returns_empty_dataframe(self):
        df = self.transformer.transform_storage_usage({})
        self.assertTrue(df.empty)


class TestCsvTransformerNodeLabels(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def test_produces_node_label_rows(self):
        query_results = {
            "node-labels": [
                {
                    "metric": {"node": "node-1", "label_region": "us-east-1", "label_zone": "us-east-1a"},
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ]
        }
        df = self.transformer.transform_node_labels(query_results)
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertEqual(row["node"], "node-1")
        self.assertIn("label_region:us-east-1", row["node_labels"])

    def test_node_label_columns(self):
        query_results = {
            "node-labels": [
                {
                    "metric": {"node": "node-1", "label_region": "us-east-1"},
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ]
        }
        df = self.transformer.transform_node_labels(query_results)
        expected_columns = {
            "report_period_start", "report_period_end", "interval_start",
            "interval_end", "node", "node_labels",
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_empty_results(self):
        df = self.transformer.transform_node_labels({})
        self.assertTrue(df.empty)


class TestCsvTransformerNamespaceLabels(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def test_produces_namespace_label_rows(self):
        query_results = {
            "namespace-labels": [
                {
                    "metric": {"namespace": "kube-system", "label_env": "production"},
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ]
        }
        df = self.transformer.transform_namespace_labels(query_results)
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertEqual(row["namespace"], "kube-system")
        self.assertIn("label_env:production", row["namespace_labels"])

    def test_namespace_label_columns(self):
        query_results = {
            "namespace-labels": [
                {
                    "metric": {"namespace": "default", "label_x": "y"},
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ]
        }
        df = self.transformer.transform_namespace_labels(query_results)
        expected_columns = {
            "report_period_start", "report_period_end", "interval_start",
            "interval_end", "namespace", "namespace_labels",
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_empty_results(self):
        df = self.transformer.transform_namespace_labels({})
        self.assertTrue(df.empty)


class TestCsvTransformerVmUsage(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def _build_vm_query_results(self):
        return {
            "vm_cpu_limit_cores": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "4.0"]],
                }
            ],
            "vm_cpu_request_cores": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "2.0"]],
                }
            ],
            "vm_cpu_request_sockets": [],
            "vm_cpu_request_threads": [],
            "vm_cpu_usage": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "1.5"]],
                }
            ],
            "vm_memory_limit_bytes": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "8589934592"]],
                }
            ],
            "vm_memory_request_bytes": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "4294967296"]],
                }
            ],
            "vm_memory_usage": [
                {
                    "metric": {"name": "vm-1", "namespace": "ns-1"},
                    "values": [[TIMESTAMP_1, "2147483648"]],
                }
            ],
            "vm_disk_allocated_size": [],
            "vm_info": [
                {
                    "metric": {
                        "name": "vm-1",
                        "namespace": "ns-1",
                        "node": "node-1",
                        "provider_id": "aws://i-123",
                        "instance_type": "m5.xlarge",
                        "os": "linux",
                        "guest_os_arch": "x86_64",
                        "guest_os_name": "rhel",
                        "guest_os_version_id": "9",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
            "vm_labels": [
                {
                    "metric": {
                        "name": "vm-1",
                        "namespace": "ns-1",
                        "label_workload": "database",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
        }

    def test_produces_vm_usage_columns(self):
        df = self.transformer.transform_vm_usage(self._build_vm_query_results())
        expected_columns = {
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
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_cpu_limit_seconds_multiplied(self):
        df = self.transformer.transform_vm_usage(self._build_vm_query_results())
        row = df.iloc[0]
        self.assertAlmostEqual(row["vm_cpu_limit_core_seconds"], 4.0 * SECONDS_PER_HOUR)

    def test_raw_cpu_limit_value(self):
        df = self.transformer.transform_vm_usage(self._build_vm_query_results())
        row = df.iloc[0]
        self.assertAlmostEqual(row["vm_cpu_limit_cores"], 4.0)

    def test_vm_info_fields(self):
        df = self.transformer.transform_vm_usage(self._build_vm_query_results())
        row = df.iloc[0]
        self.assertEqual(row["node"], "node-1")
        self.assertEqual(row["resource_id"], "aws://i-123")
        self.assertEqual(row["vm_instance_type"], "m5.xlarge")
        self.assertEqual(row["vm_os"], "linux")
        self.assertEqual(row["vm_guest_os_arch"], "x86_64")

    def test_vm_labels_included(self):
        df = self.transformer.transform_vm_usage(self._build_vm_query_results())
        row = df.iloc[0]
        self.assertIn("label_workload:database", row["vm_labels"])

    def test_empty_results(self):
        df = self.transformer.transform_vm_usage({})
        self.assertTrue(df.empty)


class TestCsvTransformerGpuUsage(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def _build_gpu_query_results(self):
        return {
            "nvidia-gpu-utilization": [
                {
                    "metric": {
                        "Hostname": "gpu-node-1",
                        "exported_namespace": "ml-ns",
                        "exported_pod": "training-pod-1",
                        "UUID": "GPU-uuid-abc",
                        "modelName": "A100",
                    },
                    "values": [[TIMESTAMP_1, "0.85"]],
                }
            ],
            "nvidia-gpu-memory-capacity-mib": [
                {
                    "metric": {
                        "pod": "training-pod-1",
                        "namespace": "ml-ns",
                        "node": "gpu-node-1",
                        "resource": "nvidia_com_gpu",
                        "label_nvidia_com_gpu_memory": "40960",
                    },
                    "values": [[TIMESTAMP_1, "1"]],
                }
            ],
        }

    def test_produces_gpu_usage_columns(self):
        df = self.transformer.transform_gpu_usage(self._build_gpu_query_results())
        expected_columns = {
            "report_period_start", "report_period_end", "interval_start", "interval_end",
            "node", "namespace", "pod", "gpu_uuid", "gpu_model_name",
            "gpu_vendor_name", "gpu_memory_capacity_mib", "gpu_pod_uptime",
        }
        self.assertEqual(set(df.columns), expected_columns)

    def test_gpu_uptime_calculation(self):
        df = self.transformer.transform_gpu_usage(self._build_gpu_query_results())
        row = df.iloc[0]
        self.assertAlmostEqual(row["gpu_pod_uptime"], 0.85 * SECONDS_PER_HOUR)

    def test_gpu_capacity_data(self):
        df = self.transformer.transform_gpu_usage(self._build_gpu_query_results())
        row = df.iloc[0]
        self.assertEqual(row["gpu_vendor_name"], "nvidia_com_gpu")
        self.assertEqual(row["gpu_memory_capacity_mib"], "40960")

    def test_gpu_model_and_uuid(self):
        df = self.transformer.transform_gpu_usage(self._build_gpu_query_results())
        row = df.iloc[0]
        self.assertEqual(row["gpu_model_name"], "A100")
        self.assertEqual(row["gpu_uuid"], "GPU-uuid-abc")
        self.assertEqual(row["node"], "gpu-node-1")

    def test_empty_results(self):
        df = self.transformer.transform_gpu_usage({})
        self.assertTrue(df.empty)


class TestCsvTransformerMultipleIntervals(unittest.TestCase):
    def setUp(self):
        self.report_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.report_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.transformer = CsvTransformer(self.report_start, self.report_end)

    def test_multiple_timestamps_produce_multiple_rows(self):
        query_results = {
            "pod-usage-cpu-cores": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "0.5"], [TIMESTAMP_2, "0.7"]],
                }
            ],
            "pod-request-cpu-cores": [],
            "pod-limit-cpu-cores": [],
            "pod-usage-memory-bytes": [],
            "pod-request-memory-bytes": [],
            "pod-limit-memory-bytes": [],
            "node-capacity-cpu-cores": [],
            "node-capacity-memory-bytes": [],
            "pod-labels": [],
        }
        df = self.transformer.transform_pod_usage(query_results)
        self.assertEqual(len(df), 2)

    def test_multiple_pods_produce_separate_rows(self):
        query_results = {
            "pod-usage-cpu-cores": [
                {
                    "metric": {"pod": "pod-1", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "0.5"]],
                },
                {
                    "metric": {"pod": "pod-2", "namespace": "ns-1", "node": "node-1"},
                    "values": [[TIMESTAMP_1, "0.3"]],
                },
            ],
            "pod-request-cpu-cores": [],
            "pod-limit-cpu-cores": [],
            "pod-usage-memory-bytes": [],
            "pod-request-memory-bytes": [],
            "pod-limit-memory-bytes": [],
            "node-capacity-cpu-cores": [],
            "node-capacity-memory-bytes": [],
            "pod-labels": [],
        }
        df = self.transformer.transform_pod_usage(query_results)
        self.assertEqual(len(df), 2)
        pods = set(df["pod"])
        self.assertEqual(pods, {"pod-1", "pod-2"})
