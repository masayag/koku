import unittest
from datetime import datetime
from datetime import timezone

from masu.external.thanos_bridge.manifest_builder import build_manifest
from masu.external.thanos_bridge.manifest_builder import generate_manifest_uuid


class TestManifestBuilder(unittest.TestCase):
    def setUp(self):
        self.cluster_id = "test-cluster-uuid-12345"
        self.window_start = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)
        self.window_end = datetime(2025, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.csv_filenames = ["pod_usage.csv", "storage_usage.csv"]

    def test_generate_manifest_uuid_deterministic(self):
        uuid1 = generate_manifest_uuid(self.cluster_id, self.window_start)
        uuid2 = generate_manifest_uuid(self.cluster_id, self.window_start)
        self.assertEqual(uuid1, uuid2)

    def test_generate_manifest_uuid_differs_by_cluster(self):
        uuid1 = generate_manifest_uuid("cluster-a", self.window_start)
        uuid2 = generate_manifest_uuid("cluster-b", self.window_start)
        self.assertNotEqual(uuid1, uuid2)

    def test_generate_manifest_uuid_differs_by_window(self):
        uuid1 = generate_manifest_uuid(self.cluster_id, self.window_start)
        uuid2 = generate_manifest_uuid(self.cluster_id, self.window_end)
        self.assertNotEqual(uuid1, uuid2)

    def test_build_manifest_contains_required_keys(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        required_keys = {"uuid", "cluster_id", "version", "date", "files", "start", "end", "certified", "daily_reports", "cr_status"}
        self.assertTrue(required_keys.issubset(set(manifest.keys())))

    def test_build_manifest_cluster_id(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertEqual(manifest["cluster_id"], self.cluster_id)

    def test_build_manifest_uuid_matches_deterministic_generation(self):
        expected_uuid = str(generate_manifest_uuid(self.cluster_id, self.window_start))
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertEqual(manifest["uuid"], expected_uuid)

    def test_build_manifest_files_list(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertEqual(manifest["files"], self.csv_filenames)

    def test_build_manifest_certified_is_false(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertFalse(manifest["certified"])

    def test_build_manifest_daily_reports_is_true(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertTrue(manifest["daily_reports"])

    def test_build_manifest_cr_status_source_type(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertEqual(manifest["cr_status"]["source"]["source_type"], "thanos_bridge")

    def test_build_manifest_start_end_format(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertIn("+0000 UTC", manifest["start"])
        self.assertIn("+0000 UTC", manifest["end"])
        self.assertIn("2025-03-01", manifest["start"])
        self.assertIn("2025-03-01", manifest["end"])

    def test_build_manifest_date_format(self):
        manifest = build_manifest(
            cluster_id=self.cluster_id,
            window_start=self.window_start,
            window_end=self.window_end,
            csv_filenames=self.csv_filenames,
        )
        self.assertIn("+0000 UTC", manifest["date"])
