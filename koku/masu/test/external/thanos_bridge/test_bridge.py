import unittest
from datetime import datetime
from datetime import timezone
from pathlib import Path
from unittest.mock import MagicMock
from unittest.mock import Mock
from unittest.mock import patch

import pandas as pd

from masu.external.thanos_bridge.bridge import _execute_all_queries
from masu.external.thanos_bridge.bridge import _inject_cluster_id
from masu.external.thanos_bridge.bridge import _process_cluster
from masu.external.thanos_bridge.bridge import run_bridge
from masu.external.thanos_bridge.cluster_mapper import ClusterInfo
from masu.external.thanos_bridge.thanos_client import ThanosClientError


def _make_cluster(cluster_id="cluster-1", org_id="org-1"):
    return ClusterInfo(
        cluster_id=cluster_id,
        org_id=org_id,
        provider_uuid="provider-uuid-1",
        source_id=1,
        schema_name="acct123",
    )


class TestRunBridge(unittest.TestCase):
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_skips_when_no_thanos_url(self, mock_clusters):
        run_bridge(thanos_url="")
        mock_clusters.assert_not_called()

    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_skips_when_no_clusters(self, mock_clusters):
        mock_clusters.return_value = []
        run_bridge(thanos_url="http://thanos:9090")
        mock_clusters.assert_called_once()

    @patch("masu.external.thanos_bridge.bridge.ThanosClient")
    @patch("masu.external.thanos_bridge.bridge._process_cluster")
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_processes_each_cluster(self, mock_clusters, mock_process, mock_client_cls):
        mock_clusters.return_value = [_make_cluster("c1"), _make_cluster("c2")]
        mock_client_cls.return_value = MagicMock()

        run_bridge(thanos_url="http://thanos:9090")

        self.assertEqual(mock_process.call_count, 2)

    @patch("masu.external.thanos_bridge.bridge.ThanosClient")
    @patch("masu.external.thanos_bridge.bridge._process_cluster")
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_continues_on_cluster_failure(self, mock_clusters, mock_process, mock_client_cls):
        mock_clusters.return_value = [_make_cluster("c1"), _make_cluster("c2")]
        mock_client_cls.return_value = MagicMock()
        mock_process.side_effect = [Exception("fail"), None]

        run_bridge(thanos_url="http://thanos:9090")

        self.assertEqual(mock_process.call_count, 2)

    @patch("masu.external.thanos_bridge.bridge.ThanosClient")
    @patch("masu.external.thanos_bridge.bridge._process_cluster")
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_client_closed_after_run(self, mock_clusters, mock_process, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_clusters.return_value = [_make_cluster()]

        run_bridge(thanos_url="http://thanos:9090")

        mock_client.close.assert_called_once()

    @patch("masu.external.thanos_bridge.bridge.ThanosClient")
    @patch("masu.external.thanos_bridge.bridge._process_cluster")
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_client_closed_even_on_failure(self, mock_clusters, mock_process, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_clusters.return_value = [_make_cluster()]
        mock_process.side_effect = Exception("fail")

        run_bridge(thanos_url="http://thanos:9090")

        mock_client.close.assert_called_once()

    @patch.dict("os.environ", {"THANOS_QUERY_URL": "http://thanos-from-env:9090"})
    @patch("masu.external.thanos_bridge.bridge.ThanosClient")
    @patch("masu.external.thanos_bridge.bridge._process_cluster")
    @patch("masu.external.thanos_bridge.bridge.get_active_ocp_clusters")
    def test_reads_thanos_url_from_env(self, mock_clusters, mock_process, mock_client_cls):
        mock_clusters.return_value = [_make_cluster()]
        mock_client_cls.return_value = MagicMock()

        run_bridge()

        mock_client_cls.assert_called_once()
        call_kwargs = mock_client_cls.call_args[1]
        self.assertEqual(call_kwargs["base_url"], "http://thanos-from-env:9090")


class TestProcessCluster(unittest.TestCase):
    @patch("masu.external.thanos_bridge.bridge.shutil.rmtree")
    @patch("masu.external.thanos_bridge.bridge.upload_and_publish")
    @patch("masu.external.thanos_bridge.bridge.package_reports")
    @patch("masu.external.thanos_bridge.bridge.build_manifest")
    @patch("masu.external.thanos_bridge.bridge.CsvTransformer")
    @patch("masu.external.thanos_bridge.bridge._execute_all_queries")
    def test_processes_cluster_end_to_end(
        self, mock_queries, mock_transformer_cls, mock_manifest,
        mock_package, mock_publish, mock_rmtree,
    ):
        mock_queries.return_value = {"query-1": []}
        transformer = MagicMock()
        transformer.transform_pod_usage.return_value = pd.DataFrame({"col": [1]})
        transformer.transform_storage_usage.return_value = pd.DataFrame()
        transformer.transform_node_labels.return_value = pd.DataFrame()
        transformer.transform_namespace_labels.return_value = pd.DataFrame()
        transformer.transform_vm_usage.return_value = pd.DataFrame()
        transformer.transform_gpu_usage.return_value = pd.DataFrame()
        mock_transformer_cls.return_value = transformer
        mock_manifest.return_value = {"uuid": "test-uuid", "files": []}
        mock_package.return_value = (Path("/tmp/test.tar.gz"), Path("/tmp/test_dir"))
        mock_publish.return_value = "req-123"

        cluster = _make_cluster()
        window_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        window_end = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)
        period_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        period_end = datetime(2025, 4, 1, 0, 0, 0, tzinfo=timezone.utc)

        _process_cluster(
            client=MagicMock(),
            cluster=cluster,
            window_start=window_start,
            window_end=window_end,
            report_period_start=period_start,
            report_period_end=period_end,
        )

        mock_package.assert_called_once()
        mock_publish.assert_called_once()
        mock_rmtree.assert_called_once()

    @patch("masu.external.thanos_bridge.bridge._execute_all_queries")
    @patch("masu.external.thanos_bridge.bridge.CsvTransformer")
    def test_skips_when_all_dataframes_empty(self, mock_transformer_cls, mock_queries):
        mock_queries.return_value = {}
        transformer = MagicMock()
        transformer.transform_pod_usage.return_value = pd.DataFrame()
        transformer.transform_storage_usage.return_value = pd.DataFrame()
        transformer.transform_node_labels.return_value = pd.DataFrame()
        transformer.transform_namespace_labels.return_value = pd.DataFrame()
        transformer.transform_vm_usage.return_value = pd.DataFrame()
        transformer.transform_gpu_usage.return_value = pd.DataFrame()
        mock_transformer_cls.return_value = transformer

        cluster = _make_cluster()
        window_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        window_end = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)

        _process_cluster(
            client=MagicMock(),
            cluster=cluster,
            window_start=window_start,
            window_end=window_end,
            report_period_start=window_start,
            report_period_end=window_end,
        )

    @patch("masu.external.thanos_bridge.bridge.shutil.rmtree")
    @patch("masu.external.thanos_bridge.bridge.upload_and_publish")
    @patch("masu.external.thanos_bridge.bridge.package_reports")
    @patch("masu.external.thanos_bridge.bridge.build_manifest")
    @patch("masu.external.thanos_bridge.bridge.CsvTransformer")
    @patch("masu.external.thanos_bridge.bridge._execute_all_queries")
    def test_temp_dir_cleaned_on_publish_failure(
        self, mock_queries, mock_transformer_cls, mock_manifest,
        mock_package, mock_publish, mock_rmtree,
    ):
        mock_queries.return_value = {}
        transformer = MagicMock()
        transformer.transform_pod_usage.return_value = pd.DataFrame({"col": [1]})
        transformer.transform_storage_usage.return_value = pd.DataFrame()
        transformer.transform_node_labels.return_value = pd.DataFrame()
        transformer.transform_namespace_labels.return_value = pd.DataFrame()
        transformer.transform_vm_usage.return_value = pd.DataFrame()
        transformer.transform_gpu_usage.return_value = pd.DataFrame()
        mock_transformer_cls.return_value = transformer
        mock_manifest.return_value = {"uuid": "test-uuid", "files": []}
        mock_package.return_value = (Path("/tmp/test.tar.gz"), Path("/tmp/test_dir"))
        mock_publish.side_effect = Exception("publish failed")

        cluster = _make_cluster()
        window_start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        window_end = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)

        with self.assertRaises(Exception):
            _process_cluster(
                client=MagicMock(),
                cluster=cluster,
                window_start=window_start,
                window_end=window_end,
                report_period_start=window_start,
                report_period_end=window_end,
            )

        mock_rmtree.assert_called_once()


class TestExecuteAllQueries(unittest.TestCase):
    @patch("masu.external.thanos_bridge.bridge.COST_QUERY_GROUPS", {
        "test_group": [
            Mock(name="query-1", promql="up{}", spec=["name", "promql"]),
        ]
    })
    def test_returns_results_by_query_name(self):
        mock_client = MagicMock()
        mock_client.query_range.return_value = [{"metric": {}, "values": []}]

        results = _execute_all_queries(
            mock_client, "cluster-1",
            datetime(2025, 3, 1, tzinfo=timezone.utc),
            datetime(2025, 3, 1, 6, tzinfo=timezone.utc),
        )

        self.assertIn("query-1", results)
        self.assertEqual(len(results["query-1"]), 1)

    @patch("masu.external.thanos_bridge.bridge.COST_QUERY_GROUPS", {
        "test_group": [
            Mock(name="failing-query", promql="bad{}", spec=["name", "promql"]),
        ]
    })
    def test_returns_empty_list_on_query_failure(self):
        mock_client = MagicMock()
        mock_client.query_range.side_effect = ThanosClientError("timeout")

        results = _execute_all_queries(
            mock_client, "cluster-1",
            datetime(2025, 3, 1, tzinfo=timezone.utc),
            datetime(2025, 3, 1, 6, tzinfo=timezone.utc),
        )

        self.assertIn("failing-query", results)
        self.assertEqual(results["failing-query"], [])


class TestInjectClusterId(unittest.TestCase):
    def test_injects_into_bare_metric(self):
        result = _inject_cluster_id("up", "cluster-1")
        self.assertEqual(result, 'up{clusterID="cluster-1"}')

    def test_injects_into_existing_selector(self):
        result = _inject_cluster_id('up{job="test"}', "cluster-1")
        self.assertEqual(result, 'up{clusterID="cluster-1",job="test"}')

    def test_no_injection_when_empty_cluster_id(self):
        result = _inject_cluster_id('up{job="test"}', "")
        self.assertEqual(result, 'up{job="test"}')

    def test_skips_promql_functions(self):
        result = _inject_cluster_id("sum(rate(metric[5m]))", "cluster-1")
        self.assertIn('clusterID="cluster-1"', result)
        self.assertNotIn('sum{', result)
        self.assertNotIn('rate{', result)

    def test_skips_label_names_in_by_clause(self):
        result = _inject_cluster_id("sum by (namespace) (metric)", "cluster-1")
        self.assertNotIn('namespace{', result)
        self.assertIn('metric{clusterID="cluster-1"}', result)

    def test_handles_aggregation_with_existing_selector(self):
        result = _inject_cluster_id('sum(metric{ns="default"})', "cluster-1")
        self.assertIn('clusterID="cluster-1"', result)
