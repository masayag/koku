import logging
from datetime import datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LOG = logging.getLogger(__name__)

THANOS_QUERY_RANGE_PATH = "/api/v1/query_range"
THANOS_QUERY_PATH = "/api/v1/query"
DEFAULT_STEP = "3600"
DEFAULT_TIMEOUT = 120


class ThanosClientError(Exception):
    pass


class ThanosClient:
    def __init__(self, base_url, timeout=DEFAULT_TIMEOUT, verify_ssl=True, token=None):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session = self._build_session()
        self._session.verify = verify_ssl
        if token:
            self._session.headers["Authorization"] = f"Bearer {token}"

    def _build_session(self):
        session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session

    def query_range(self, promql, start, end, step=DEFAULT_STEP):
        url = f"{self._base_url}{THANOS_QUERY_RANGE_PATH}"
        params = {
            "query": promql,
            "start": self._format_timestamp(start),
            "end": self._format_timestamp(end),
            "step": step,
        }
        try:
            response = self._session.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
        except requests.exceptions.RequestException as err:
            LOG.error(f"Thanos query_range failed for query: {promql[:100]}...", exc_info=err)
            raise ThanosClientError(f"Thanos query failed: {err}") from err

        data = response.json()
        if data.get("status") != "success":
            error_msg = data.get("error", "unknown error")
            LOG.error(f"Thanos returned non-success status: {error_msg}")
            raise ThanosClientError(f"Thanos query error: {error_msg}")

        result_type = data.get("data", {}).get("resultType")
        if result_type != "matrix":
            LOG.warning(f"Expected matrix result type, got: {result_type}")

        return data.get("data", {}).get("result", [])

    def query_instant(self, promql, time_point=None):
        url = f"{self._base_url}{THANOS_QUERY_PATH}"
        params = {"query": promql}
        if time_point:
            params["time"] = self._format_timestamp(time_point)
        try:
            response = self._session.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
        except requests.exceptions.RequestException as err:
            LOG.error(f"Thanos instant query failed: {promql[:100]}...", exc_info=err)
            raise ThanosClientError(f"Thanos query failed: {err}") from err

        data = response.json()
        if data.get("status") != "success":
            error_msg = data.get("error", "unknown error")
            LOG.error(f"Thanos returned non-success status for instant query: {error_msg}")
            raise ThanosClientError(f"Thanos query error: {error_msg}")

        return data.get("data", {}).get("result", [])

    def _format_timestamp(self, dt):
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)

    def close(self):
        self._session.close()
