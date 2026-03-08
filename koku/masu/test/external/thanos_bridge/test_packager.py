import json
import shutil
import tarfile
import unittest

import pandas as pd

from masu.external.thanos_bridge.packager import package_reports


class TestPackager(unittest.TestCase):
    def setUp(self):
        self.manifest_dict = {
            "uuid": "test-uuid-12345",
            "cluster_id": "cluster-abc",
            "version": "",
            "date": "2025-03-01 06:00:00 +0000 UTC",
            "files": [],
            "start": "2025-03-01 00:00:00 +0000 UTC",
            "end": "2025-03-01 06:00:00 +0000 UTC",
            "certified": False,
            "daily_reports": True,
            "cr_status": {"source": {"source_type": "thanos_bridge"}},
        }
        self.cluster_id = "cluster-abc"
        self._temp_dirs = []

    def tearDown(self):
        for temp_dir in self._temp_dirs:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _track_temp_dir(self, temp_dir):
        self._temp_dirs.append(str(temp_dir))

    def test_package_creates_tarball(self):
        df = pd.DataFrame({"col_a": [1, 2], "col_b": [3, 4]})
        dataframes = {"pod_usage": df}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        self.assertTrue(tarball_path.exists())
        self.assertTrue(tarfile.is_tarfile(str(tarball_path)))

    def test_tarball_contains_manifest_and_csv(self):
        df = pd.DataFrame({"col_a": [1, 2], "col_b": [3, 4]})
        dataframes = {"pod_usage": df}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            member_names = tar.getnames()
        self.assertIn("manifest.json", member_names)
        csv_members = [m for m in member_names if m.endswith(".csv")]
        self.assertEqual(len(csv_members), 1)
        self.assertIn("test-uuid-12345_pod_usage.csv", csv_members[0])

    def test_manifest_files_updated_with_csv_filenames(self):
        df1 = pd.DataFrame({"col_a": [1]})
        df2 = pd.DataFrame({"col_b": [2]})
        dataframes = {"pod_usage": df1, "storage_usage": df2}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            manifest_file = tar.extractfile("manifest.json")
            manifest = json.loads(manifest_file.read())
        self.assertEqual(len(manifest["files"]), 2)
        self.assertTrue(any("pod_usage" in f for f in manifest["files"]))
        self.assertTrue(any("storage_usage" in f for f in manifest["files"]))

    def test_empty_dataframes_excluded(self):
        df_full = pd.DataFrame({"col_a": [1]})
        df_empty = pd.DataFrame()
        dataframes = {"pod_usage": df_full, "storage_usage": df_empty}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            member_names = tar.getnames()
        csv_members = [m for m in member_names if m.endswith(".csv")]
        self.assertEqual(len(csv_members), 1)
        self.assertIn("pod_usage", csv_members[0])

    def test_none_dataframes_excluded(self):
        df_full = pd.DataFrame({"col_a": [1]})
        dataframes = {"pod_usage": df_full, "storage_usage": None}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            member_names = tar.getnames()
        csv_members = [m for m in member_names if m.endswith(".csv")]
        self.assertEqual(len(csv_members), 1)

    def test_csv_content_matches_dataframe(self):
        df = pd.DataFrame({"pod": ["pod-1", "pod-2"], "namespace": ["ns-1", "ns-2"]})
        dataframes = {"pod_usage": df}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            csv_name = [m for m in tar.getnames() if m.endswith(".csv")][0]
            csv_file = tar.extractfile(csv_name)
            extracted_df = pd.read_csv(csv_file)
        self.assertEqual(list(extracted_df["pod"]), ["pod-1", "pod-2"])
        self.assertEqual(list(extracted_df["namespace"]), ["ns-1", "ns-2"])

    def test_tarball_filename_uses_manifest_uuid(self):
        df = pd.DataFrame({"col_a": [1]})
        dataframes = {"pod_usage": df}
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        self.assertEqual(tarball_path.name, "test-uuid-12345.tar.gz")

    def test_multiple_report_types(self):
        dataframes = {
            "pod_usage": pd.DataFrame({"a": [1]}),
            "storage_usage": pd.DataFrame({"b": [2]}),
            "node_labels": pd.DataFrame({"c": [3]}),
        }
        tarball_path, temp_dir = package_reports(self.manifest_dict, dataframes, self.cluster_id)
        self._track_temp_dir(temp_dir)
        with tarfile.open(tarball_path, "r:gz") as tar:
            csv_members = [m for m in tar.getnames() if m.endswith(".csv")]
        self.assertEqual(len(csv_members), 3)
