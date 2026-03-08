import unittest
from datetime import datetime
from datetime import timezone
from unittest.mock import Mock
from unittest.mock import patch

import requests

from masu.external.thanos_bridge.thanos_client import DEFAULT_STEP
from masu.external.thanos_bridge.thanos_client import ThanosClient
from masu.external.thanos_bridge.thanos_client import ThanosClientError


class TestThanosClient(unittest.TestCase):
    def setUp(self):
        self.base_url = "http://thanos.example.com:9090"
        self.client = ThanosClient(base_url=self.base_url, timeout=30)
        self.start = datetime(2025, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
        self.end = datetime(2025, 3, 1, 6, 0, 0, tzinfo=timezone.utc)
        self.promql = "up{job='test'}"

    def tearDown(self):
        self.client.close()

    def test_base_url_trailing_slash_stripped(self):
        client = ThanosClient(base_url="http://example.com/", timeout=10)
        self.assertEqual(client._base_url, "http://example.com")
        client.close()

    def test_bearer_token_set_in_headers(self):
        client = ThanosClient(base_url=self.base_url, token="my-token")
        self.assertEqual(client._session.headers["Authorization"], "Bearer my-token")
        client.close()

    def test_session_has_retry_adapter(self):
        self.assertIn("http://", self.client._session.adapters)
        self.assertIn("https://", self.client._session.adapters)

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_range_success(self, mock_session_cls):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [
                    {"metric": {"node": "node-1"}, "values": [[1709251200, "4.0"]]}
                ],
            },
        }
        mock_response.raise_for_status = Mock()
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        results = client.query_range(self.promql, self.start, self.end)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["metric"]["node"], "node-1")
        client.close()

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_range_thanos_error_status(self, mock_session_cls):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "error",
            "error": "bad_data",
        }
        mock_response.raise_for_status = Mock()
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        with self.assertRaises(ThanosClientError) as ctx:
            client.query_range(self.promql, self.start, self.end)
        self.assertIn("bad_data", str(ctx.exception))
        client.close()

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_range_http_error(self, mock_session_cls):
        mock_session = Mock()
        mock_session.get.side_effect = requests.exceptions.ConnectionError("connection refused")
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        with self.assertRaises(ThanosClientError):
            client.query_range(self.promql, self.start, self.end)
        client.close()

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_range_empty_result(self, mock_session_cls):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {"resultType": "matrix", "result": []},
        }
        mock_response.raise_for_status = Mock()
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        results = client.query_range(self.promql, self.start, self.end)
        self.assertEqual(results, [])
        client.close()

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_instant_success(self, mock_session_cls):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [{"metric": {"__name__": "up"}, "value": [1709251200, "1"]}],
            },
        }
        mock_response.raise_for_status = Mock()
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        results = client.query_instant(self.promql, time_point=self.start)
        self.assertEqual(len(results), 1)
        client.close()

    @patch("masu.external.thanos_bridge.thanos_client.requests.Session")
    def test_query_instant_without_time(self, mock_session_cls):
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "success",
            "data": {"resultType": "vector", "result": []},
        }
        mock_response.raise_for_status = Mock()
        mock_session = Mock()
        mock_session.get.return_value = mock_response
        mock_session_cls.return_value = mock_session

        client = ThanosClient(base_url=self.base_url)
        client.query_instant(self.promql)
        call_kwargs = mock_session.get.call_args
        params = call_kwargs[1].get("params", call_kwargs.kwargs.get("params", {}))
        self.assertNotIn("time", params)
        client.close()

    def test_format_timestamp_datetime(self):
        dt = datetime(2025, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
        result = self.client._format_timestamp(dt)
        self.assertIn("2025-03-01", result)

    def test_format_timestamp_string(self):
        result = self.client._format_timestamp("1709251200")
        self.assertEqual(result, "1709251200")

    def test_default_step_is_3600(self):
        self.assertEqual(DEFAULT_STEP, "3600")
