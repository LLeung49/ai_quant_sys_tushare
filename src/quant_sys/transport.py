"""Bounded, explicit HTTPS transport; errors and audit never contain credentials."""

import hashlib
import json
import math
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlsplit

import httpx

# Only parameters verified against the linked official pages in INGESTION_IMPLEMENTATION.
_DATE_PARAMS = frozenset(("ts_code", "trade_date", "start_date", "end_date"))
INTERFACE_PARAMS = {
    name: _DATE_PARAMS
    for name in ("daily", "daily_basic", "adj_factor", "fund_daily", "fund_adj", "sw_daily")
}
INTERFACE_PARAMS.update(
    {
        "trade_cal": frozenset(("exchange", "start_date", "end_date", "is_open")),
        "stock_basic": frozenset(("ts_code", "name", "market", "list_status", "exchange", "is_hs")),
        "fund_basic": frozenset(("ts_code", "market", "status")),
        "suspend_d": frozenset(("ts_code", "trade_date", "start_date", "end_date", "suspend_type")),
        "etf_basic": frozenset(
            ("ts_code", "index_code", "list_date", "list_status", "exchange", "mgr")
        ),
        "index_classify": frozenset(("index_code", "level", "parent_code", "src")),
        "index_member_all": frozenset(("l1_code", "l2_code", "l3_code", "ts_code", "is_new")),
    }
)


class TransportError(RuntimeError):
    """Safe stable error code."""


def validate_request(api_name, params, fields):
    if api_name not in INTERFACE_PARAMS:
        raise TransportError("unsupported_interface")
    if not isinstance(params, dict) or set(params) - INTERFACE_PARAMS[api_name]:
        raise TransportError("invalid_parameters")
    if any(
        not isinstance(v, str)
        or len(v) > 512
        or not re.fullmatch(r"[A-Za-z0-9_.,\-\u4e00-\u9fff]*", v)
        for v in params.values()
    ):
        raise TransportError("invalid_parameters")
    if not isinstance(fields, (tuple, list)) or any(
        not isinstance(f, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", f) for f in fields
    ):
        raise TransportError("invalid_fields")


class TushareTransport:
    def __init__(
        self,
        token,
        endpoint,
        *,
        timeout=30,
        max_retries=3,
        backend=None,
        sleep=time.sleep,
        max_response_bytes=8_000_000,
        max_requests=1000,
        total_timeout=300,
        clock=time.monotonic,
    ):
        try:
            url = urlsplit(endpoint)
            valid = (
                url.scheme == "https"
                and url.hostname
                and not url.username
                and not url.password
                and not url.query
                and not url.fragment
                and url.port in (None, 443)
            )
        except (ValueError, TypeError):
            valid = False
        if not valid or not isinstance(token, str) or not token.strip():
            raise TransportError("invalid_configuration")
        if (
            any(
                type(v) not in (int, float) or not math.isfinite(v) or v <= 0
                for v in (timeout, total_timeout)
            )
            or type(max_retries) is not int
            or not 0 <= max_retries <= 10
            or any(type(v) is not int or v <= 0 for v in (max_response_bytes, max_requests))
        ):
            raise TransportError("invalid_configuration")
        self._token, self._endpoint = token, endpoint
        self.source_id = hashlib.sha256(endpoint.encode()).hexdigest()
        self._retries, self._sleep, self._clock = max_retries, sleep, clock
        self._deadline = clock() + total_timeout
        self._timeout, self._bytes, self._max_requests = timeout, max_response_bytes, max_requests
        self.request_count = 0
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            transport=backend,
            headers={"Accept-Encoding": "identity"},
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self._client.close()

    def _remaining(self):
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise TransportError("deadline_exceeded")
        return remaining

    def request(self, api_name, params, fields):
        return self.request_envelope(api_name, params, fields)["data"]

    def request_envelope(self, api_name, params, fields):
        validate_request(api_name, params, fields)
        for attempt in range(self._retries + 1):
            remaining = self._remaining()
            if self.request_count >= self._max_requests:
                raise TransportError("request_budget_exhausted")
            self.request_count += 1
            retry_error = None
            try:
                with self._client.stream(
                    "POST",
                    self._endpoint,
                    json={
                        "api_name": api_name,
                        "token": self._token,
                        "params": dict(params),
                        "fields": ",".join(fields),
                    },
                    timeout=min(self._timeout, remaining),
                ) as response:
                    self._remaining()
                    if response.status_code == 429 or 500 <= response.status_code < 600:
                        retry_error = "retry_exhausted"
                    elif response.status_code != 200:
                        raise TransportError("http_rejected")
                    else:
                        # Reject compressed bodies: decoded bombs must not allocate before a cap.
                        if response.headers.get("content-encoding", "identity") != "identity":
                            raise TransportError("unsupported_encoding")
                        content = bytearray()
                        for chunk in response.iter_bytes(chunk_size=8192):
                            self._remaining()
                            if len(content) + len(chunk) > self._bytes:
                                raise TransportError("response_too_large")
                            content.extend(chunk)
            except httpx.TransportError:
                retry_error = "network_failure"
            if retry_error:
                if attempt == self._retries:
                    raise TransportError(retry_error) from None
                delay = min(2**attempt, 8)
                if delay >= self._remaining():
                    raise TransportError("deadline_exceeded") from None
                self._sleep(delay)
                continue
            try:
                body = json.loads(content, parse_float=Decimal)
            except (ValueError, UnicodeError):
                raise TransportError("invalid_response") from None
            if not isinstance(body, dict) or type(body.get("code")) is not int:
                raise TransportError("invalid_response")
            if body["code"] != 0:
                raise TransportError("provider_rejected")
            data = body.get("data")
            if not isinstance(data, dict):
                raise TransportError("invalid_response")
            # Reject an endpoint echoing the token anywhere in persisted data.
            if self._token in json.dumps(data, default=str):
                raise TransportError("sensitive_response")
            self._remaining()
            return {
                "data": data,
                "audit": {
                    "interface": api_name,
                    "source_id": self.source_id,
                    "response_hash": hashlib.sha256(content).hexdigest(),
                    "response_bytes": len(content),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "available_at": None,
                    "availability_basis": "unknown",
                    "attempts": attempt + 1,
                },
            }
