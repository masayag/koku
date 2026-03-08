import unittest

from masu.external.thanos_bridge.queries import ALL_COST_QUERIES
from masu.external.thanos_bridge.queries import COST_QUERY_GROUPS
from masu.external.thanos_bridge.queries import GPU_CAPACITY_QUERIES
from masu.external.thanos_bridge.queries import GPU_UTILIZATION_QUERIES
from masu.external.thanos_bridge.queries import NAMESPACE_QUERIES
from masu.external.thanos_bridge.queries import NODE_QUERIES
from masu.external.thanos_bridge.queries import POD_QUERIES
from masu.external.thanos_bridge.queries import QueryDefinition
from masu.external.thanos_bridge.queries import ValueConfig
from masu.external.thanos_bridge.queries import VM_QUERIES
from masu.external.thanos_bridge.queries import VOLUME_QUERIES


class TestQueryDefinitions(unittest.TestCase):
    def test_all_cost_queries_count(self):
        expected_count = (
            len(NODE_QUERIES)
            + len(VOLUME_QUERIES)
            + len(POD_QUERIES)
            + len(VM_QUERIES)
            + len(NAMESPACE_QUERIES)
            + len(GPU_CAPACITY_QUERIES)
            + len(GPU_UTILIZATION_QUERIES)
        )
        self.assertEqual(len(ALL_COST_QUERIES), expected_count)
        self.assertEqual(len(ALL_COST_QUERIES), 33)

    def test_cost_query_groups_contains_all_groups(self):
        expected_groups = {"node", "volume", "pod", "vm", "namespace", "gpu_capacity", "gpu_utilization"}
        self.assertEqual(set(COST_QUERY_GROUPS.keys()), expected_groups)

    def test_node_queries_count(self):
        self.assertEqual(len(NODE_QUERIES), 6)

    def test_volume_queries_count(self):
        self.assertEqual(len(VOLUME_QUERIES), 6)

    def test_pod_queries_count(self):
        self.assertEqual(len(POD_QUERIES), 7)

    def test_vm_queries_count(self):
        self.assertEqual(len(VM_QUERIES), 11)

    def test_namespace_queries_count(self):
        self.assertEqual(len(NAMESPACE_QUERIES), 1)

    def test_gpu_capacity_queries_count(self):
        self.assertEqual(len(GPU_CAPACITY_QUERIES), 1)

    def test_gpu_utilization_queries_count(self):
        self.assertEqual(len(GPU_UTILIZATION_QUERIES), 1)

    def test_all_queries_have_unique_names(self):
        names = [q.name for q in ALL_COST_QUERIES]
        self.assertEqual(len(names), len(set(names)))

    def test_all_queries_have_nonempty_promql(self):
        for query in ALL_COST_QUERIES:
            self.assertTrue(len(query.promql) > 0, f"Query '{query.name}' has empty promql")

    def test_all_queries_are_query_definition_instances(self):
        for query in ALL_COST_QUERIES:
            self.assertIsInstance(query, QueryDefinition)

    def test_node_allocatable_cpu_query(self):
        query = NODE_QUERIES[0]
        self.assertEqual(query.name, "node-allocatable-cpu-cores")
        self.assertIn("kube_node_status_allocatable", query.promql)
        self.assertIn("resource='cpu'", query.promql)
        self.assertEqual(query.metric_key["node"], "node")
        self.assertEqual(query.metric_key["provider_id"], "provider_id")
        self.assertEqual(query.value_config.method, "max")
        self.assertEqual(query.value_config.transformed_name, "node-allocatable-cpu-core-seconds")

    def test_pod_usage_cpu_query(self):
        pod_usage_cpu = next(q for q in POD_QUERIES if q.name == "pod-usage-cpu-cores")
        self.assertIn("container_cpu_usage_seconds_total", pod_usage_cpu.promql)
        self.assertIn("rate(", pod_usage_cpu.promql)
        self.assertEqual(pod_usage_cpu.value_config.method, "sum")
        self.assertEqual(pod_usage_cpu.value_config.transformed_name, "pod-usage-cpu-core-seconds")
        self.assertIn("pod", pod_usage_cpu.row_key)
        self.assertIn("namespace", pod_usage_cpu.row_key)

    def test_pod_labels_query_has_no_value_config(self):
        pod_labels = next(q for q in POD_QUERIES if q.name == "pod-labels")
        self.assertIsNone(pod_labels.value_config)
        self.assertIn("pod_labels", pod_labels.metric_key_regex)

    def test_volume_capacity_query(self):
        pvc_cap = next(q for q in VOLUME_QUERIES if q.name == "persistentvolumeclaim-capacity-bytes")
        self.assertIn("kube_persistentvolume_capacity_bytes", pvc_cap.promql)
        self.assertEqual(pvc_cap.value_config.method, "max")
        self.assertIn("persistentvolume", pvc_cap.row_key)

    def test_vm_cpu_limit_query(self):
        vm_cpu = next(q for q in VM_QUERIES if q.name == "vm_cpu_limit_cores")
        self.assertIn("kubevirt_vm_resource_limits", vm_cpu.promql)
        self.assertEqual(vm_cpu.value_config.method, "max")
        self.assertEqual(vm_cpu.value_config.transformed_name, "vm_cpu_limit_core_seconds")

    def test_namespace_labels_query(self):
        ns_labels = NAMESPACE_QUERIES[0]
        self.assertEqual(ns_labels.name, "namespace-labels")
        self.assertIn("kube_namespace_labels", ns_labels.promql)
        self.assertIn("namespace_labels", ns_labels.metric_key_regex)
        self.assertIn("namespace", ns_labels.row_key)

    def test_gpu_utilization_query(self):
        gpu_util = GPU_UTILIZATION_QUERIES[0]
        self.assertEqual(gpu_util.name, "nvidia-gpu-utilization")
        self.assertIn("DCGM_FI_PROF_GR_ENGINE_ACTIVE", gpu_util.promql)
        self.assertEqual(gpu_util.value_config.method, "sum")
        self.assertIn("Hostname", gpu_util.row_key)

    def test_value_config_frozen(self):
        vc = ValueConfig(val_name="test", method="sum", transformed_name="test_seconds")
        with self.assertRaises(AttributeError):
            vc.method = "max"

    def test_query_definition_frozen(self):
        qd = QueryDefinition(name="test", promql="up")
        with self.assertRaises(AttributeError):
            qd.name = "changed"
