import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch

from masu.external.thanos_bridge.publisher import publish_to_kafka
from masu.external.thanos_bridge.publisher import PublishError
from masu.external.thanos_bridge.publisher import upload_and_publish
from masu.external.thanos_bridge.publisher import upload_to_s3


class TestUploadToS3(unittest.TestCase):
    @patch("masu.external.thanos_bridge.publisher.settings")
    @patch("masu.external.thanos_bridge.publisher.copy_data_to_s3_bucket")
    def test_upload_returns_request_id_and_url(self, mock_copy, mock_settings):
        mock_settings.S3_ENDPOINT = "http://minio:9000"
        mock_settings.S3_BUCKET_NAME = "test-bucket"
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
            f.write(b"fake tarball content")
            tarball_path = f.name

        request_id, s3_url = upload_to_s3(tarball_path, "cluster-1", "org-42")

        self.assertTrue(len(request_id) > 0)
        self.assertIn("test-bucket", s3_url)
        self.assertIn("cluster-1", s3_url)
        self.assertIn("org-42", s3_url)
        mock_copy.assert_called_once()

    @patch("masu.external.thanos_bridge.publisher.settings")
    @patch("masu.external.thanos_bridge.publisher.copy_data_to_s3_bucket")
    def test_upload_s3_path_structure(self, mock_copy, mock_settings):
        mock_settings.S3_ENDPOINT = "http://minio:9000"
        mock_settings.S3_BUCKET_NAME = "bucket"
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
            f.write(b"content")
            tarball_path = f.name

        _, s3_url = upload_to_s3(tarball_path, "cluster-abc", "org-99")

        self.assertIn("thanos_bridge/org-99/cluster-abc", s3_url)

    @patch("masu.external.thanos_bridge.publisher.settings")
    @patch("masu.external.thanos_bridge.publisher.copy_data_to_s3_bucket")
    def test_upload_passes_metadata(self, mock_copy, mock_settings):
        mock_settings.S3_ENDPOINT = "http://minio:9000"
        mock_settings.S3_BUCKET_NAME = "bucket"
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
            f.write(b"content")
            tarball_path = f.name

        upload_to_s3(tarball_path, "cluster-abc", "org-99")

        call_kwargs = mock_copy.call_args
        metadata = call_kwargs.kwargs.get("metadata") or call_kwargs[1].get("metadata")
        self.assertEqual(metadata["cluster_id"], "cluster-abc")
        self.assertEqual(metadata["org_id"], "org-99")


class TestPublishToKafka(unittest.TestCase):
    @patch("masu.external.thanos_bridge.publisher.get_producer")
    def test_publish_produces_message(self, mock_get_producer):
        mock_producer = Mock()
        mock_get_producer.return_value = mock_producer

        publish_to_kafka("req-123", "org-42", "http://s3/path/file.tar.gz")

        mock_producer.produce.assert_called_once()
        call_kwargs = mock_producer.produce.call_args
        produced_value = json.loads(call_kwargs.kwargs.get("value") or call_kwargs[1].get("value"))
        self.assertEqual(produced_value["request_id"], "req-123")
        self.assertEqual(produced_value["org_id"], "org-42")
        self.assertEqual(produced_value["url"], "http://s3/path/file.tar.gz")
        mock_producer.flush.assert_called_once()

    @patch("masu.external.thanos_bridge.publisher.get_producer")
    def test_publish_includes_hccm_service_header(self, mock_get_producer):
        mock_producer = Mock()
        mock_get_producer.return_value = mock_producer

        publish_to_kafka("req-123", "org-42", "http://s3/path/file.tar.gz")

        call_kwargs = mock_producer.produce.call_args
        headers = call_kwargs.kwargs.get("headers") or call_kwargs[1].get("headers")
        self.assertIn(("service", b"hccm"), headers)

    @patch("masu.external.thanos_bridge.publisher.get_producer")
    def test_publish_raises_publish_error_on_failure(self, mock_get_producer):
        mock_producer = Mock()
        mock_producer.produce.side_effect = Exception("broker down")
        mock_get_producer.return_value = mock_producer

        with self.assertRaises(PublishError) as ctx:
            publish_to_kafka("req-123", "org-42", "http://s3/path/file.tar.gz")
        self.assertIn("broker down", str(ctx.exception))


class TestUploadAndPublish(unittest.TestCase):
    @patch("masu.external.thanos_bridge.publisher.publish_to_kafka")
    @patch("masu.external.thanos_bridge.publisher.upload_to_s3")
    def test_upload_and_publish_returns_request_id(self, mock_upload, mock_publish):
        mock_upload.return_value = ("req-abc", "http://s3/path/file.tar.gz")

        request_id = upload_and_publish("/tmp/file.tar.gz", "cluster-1", "org-42")

        self.assertEqual(request_id, "req-abc")
        mock_upload.assert_called_once_with("/tmp/file.tar.gz", "cluster-1", "org-42")
        mock_publish.assert_called_once_with("req-abc", "org-42", "http://s3/path/file.tar.gz")
