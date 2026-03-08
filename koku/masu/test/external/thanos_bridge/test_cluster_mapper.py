import unittest
from unittest.mock import MagicMock
from unittest.mock import patch

from masu.external.thanos_bridge.cluster_mapper import ClusterInfo
from masu.external.thanos_bridge.cluster_mapper import get_active_ocp_clusters


class TestClusterInfo(unittest.TestCase):
    def test_stores_all_attributes(self):
        info = ClusterInfo(
            cluster_id="cluster-uuid-1",
            org_id="org-42",
            provider_uuid="prov-uuid",
            source_id=123,
            schema_name="acct456",
        )
        self.assertEqual(info.cluster_id, "cluster-uuid-1")
        self.assertEqual(info.org_id, "org-42")
        self.assertEqual(info.provider_uuid, "prov-uuid")
        self.assertEqual(info.source_id, 123)
        self.assertEqual(info.schema_name, "acct456")


class TestGetActiveOcpClusters(unittest.TestCase):
    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_returns_cluster_info_for_valid_sources(self, mock_sources_model):
        mock_provider = MagicMock()
        mock_provider.authentication.credentials = {"cluster_id": "cluster-uuid-1"}
        mock_provider.uuid = "prov-uuid"
        mock_provider.account = {"schema_name": "acct123"}

        mock_source = MagicMock()
        mock_source.provider = mock_provider
        mock_source.org_id = "org-42"
        mock_source.source_id = 1

        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter([mock_source])
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].cluster_id, "cluster-uuid-1")
        self.assertEqual(clusters[0].org_id, "org-42")
        self.assertEqual(clusters[0].provider_uuid, "prov-uuid")

    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_skips_source_without_provider(self, mock_sources_model):
        mock_source = MagicMock()
        mock_source.provider = None

        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter([mock_source])
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 0)

    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_skips_source_without_authentication(self, mock_sources_model):
        mock_provider = MagicMock()
        mock_provider.authentication = None

        mock_source = MagicMock()
        mock_source.provider = mock_provider

        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter([mock_source])
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 0)

    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_skips_source_with_empty_cluster_id(self, mock_sources_model):
        mock_provider = MagicMock()
        mock_provider.authentication.credentials = {"cluster_id": ""}
        mock_provider.uuid = "prov-uuid"
        mock_provider.account = {"schema_name": "acct123"}

        mock_source = MagicMock()
        mock_source.provider = mock_provider
        mock_source.org_id = "org-1"
        mock_source.source_id = 1

        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter([mock_source])
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 0)

    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_returns_empty_list_when_no_sources(self, mock_sources_model):
        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter([])
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 0)

    @patch("masu.external.thanos_bridge.cluster_mapper.Sources")
    def test_multiple_valid_sources(self, mock_sources_model):
        sources = []
        for i in range(3):
            mock_provider = MagicMock()
            mock_provider.authentication.credentials = {"cluster_id": f"cluster-{i}"}
            mock_provider.uuid = f"prov-{i}"
            mock_provider.account = {"schema_name": f"acct{i}"}

            mock_source = MagicMock()
            mock_source.provider = mock_provider
            mock_source.org_id = f"org-{i}"
            mock_source.source_id = i
            sources.append(mock_source)

        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.exclude.return_value = queryset
        queryset.__iter__ = lambda self: iter(sources)
        mock_sources_model.objects.select_related.return_value = queryset

        clusters = get_active_ocp_clusters()

        self.assertEqual(len(clusters), 3)
        cluster_ids = {c.cluster_id for c in clusters}
        self.assertEqual(cluster_ids, {"cluster-0", "cluster-1", "cluster-2"})
