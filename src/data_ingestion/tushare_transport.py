"""Bounded HTTP access; secrets and upstream error bodies never leave this boundary."""

from decimal import Decimal
import fcntl
import json
import math
import os
import time
from pathlib import Path
from typing import Literal, Mapping
from urllib.parse import urlsplit

from dotenv import dotenv_values
import httpx


_RATE_LOCK_PATH = (
    Path(__file__).resolve().parents[2] / "data" / ".tushare_request_rate.lock"
)
_MIN_REQUEST_INTERVAL = 0.4
_MAX_STATE_HORIZON = 3600.0


def _read_rate_state(handle, now):
    handle.seek(0)
    saved = handle.read().strip()
    if not saved:
        return {"next_slot": 0.0, "cooldown_until": 0.0}
    try:
        if saved.startswith("{"):
            state = json.loads(saved)
            next_slot = float(state["next_slot"])
            cooldown_until = float(state["cooldown_until"])
        else:
            # Earlier checkouts persisted a single monotonic timestamp.
            next_slot = float(saved)
            cooldown_until = 0.0
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        raise RuntimeError("rate_state_invalid") from None
    if (
        not math.isfinite(next_slot)
        or not math.isfinite(cooldown_until)
        or next_slot > now + 2.0
        or cooldown_until > now + _MAX_STATE_HORIZON
        or next_slot < 0
        or cooldown_until < 0
    ):
        raise RuntimeError("rate_state_invalid")
    return {"next_slot": next_slot, "cooldown_until": cooldown_until}


def _write_rate_state(handle, state):
    handle.seek(0)
    handle.truncate()
    handle.write(json.dumps(state, separators=(",", ":")))
    handle.flush()


def _reserve_request_slot():
    """Serialize this checkout's calls below the shared 200/minute ceiling."""
    _RATE_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _RATE_LOCK_PATH.open("a+", encoding="ascii") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            now = time.monotonic()
            state = _read_rate_state(handle, now)
            wait_until = max(state["next_slot"], state["cooldown_until"])
            if wait_until > now:
                time.sleep(wait_until - now)
            state["next_slot"] = time.monotonic() + _MIN_REQUEST_INTERVAL
            _write_rate_state(handle, state)
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _record_shared_cooldown(seconds):
    _RATE_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _RATE_LOCK_PATH.open("a+", encoding="ascii") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            now = time.monotonic()
            state = _read_rate_state(handle, now)
            state["cooldown_until"] = max(state["cooldown_until"], now + seconds)
            _write_rate_state(handle, state)
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class TushareTransport:
    def __init__(self) -> None:
        self._request_attempt_count = 0
        self._request_retry_count = 0
        self._last_error_category = None

    def request(
        self,
        api_name: Literal[
            "daily",
            "stk_factor_pro",
            "fund_daily",
            "fund_adj",
            "stock_basic",
            "etf_basic",
            "trade_cal",
            "suspend_d",
            "dividend",
            "fund_div",
            "adj_factor",
            "index_classify",
            "index_member_all",
            "sw_daily",
        ],
        parameters: Mapping[str, str],
        fields: tuple[str, ...],
    ) -> Mapping[str, object]:
        if api_name not in {
            "daily",
            "stk_factor_pro",
            "fund_daily",
            "fund_adj",
            "stock_basic",
            "etf_basic",
            "trade_cal",
            "suspend_d",
            "dividend",
            "fund_div",
            "adj_factor",
            "index_classify",
            "index_member_all",
            "sw_daily",
        }:
            raise ValueError("unapproved_interface")
        settings = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
        token = os.environ.get("TUSHARE_TOKEN", settings.get("TUSHARE_TOKEN"))
        endpoint = os.environ.get("TUSHARE_API_URL", settings.get("TUSHARE_API_URL"))
        try:
            url = urlsplit(endpoint or "")
            if (
                not token
                or url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
            ):
                raise ValueError
        except (TypeError, ValueError):
            raise RuntimeError("provider_configuration_rejected") from None
        request_started = time.monotonic()
        for attempt in range(3):
            try:
                _reserve_request_slot()
                self._request_attempt_count += 1
                with httpx.Client(
                    timeout=30, follow_redirects=False, trust_env=False
                ) as client:
                    response = client.post(
                        endpoint,
                        json={
                            "api_name": api_name,
                            "token": token,
                            "params": dict(parameters),
                            "fields": ",".join(fields),
                        },
                    )
                if response.status_code == 429:
                    self._last_error_category = "rate_limited"
                    _record_shared_cooldown(60)
                    if attempt < 2:
                        if time.monotonic() - request_started >= 90:
                            break
                        self._request_retry_count += 1
                        time.sleep(60)
                    continue
                if response.status_code >= 500:
                    self._last_error_category = "upstream_unavailable"
                    if attempt < 2:
                        if time.monotonic() - request_started >= 90:
                            break
                        self._request_retry_count += 1
                        time.sleep(2 ** (attempt + 1))
                    continue
                if response.status_code != 200:
                    self._last_error_category = "http_error"
                    raise RuntimeError("provider_failed")
                body = json.loads(response.content, parse_float=Decimal)
                if isinstance(body, dict) and body.get("code") == 429:
                    self._last_error_category = "rate_limited"
                    _record_shared_cooldown(60)
                    if attempt < 2:
                        if time.monotonic() - request_started >= 90:
                            break
                        self._request_retry_count += 1
                        time.sleep(60)
                    continue
                if (
                    not isinstance(body, dict)
                    or body.get("code") != 0
                    or not isinstance(body.get("data"), dict)
                ):
                    self._last_error_category = "provider_error"
                    raise RuntimeError("provider_failed")
                data = body["data"]
                if not isinstance(data.get("fields"), list) or not isinstance(
                    data.get("items"), list
                ):
                    self._last_error_category = "response_schema_invalid"
                    raise RuntimeError("provider_failed")
                return data
            except httpx.TransportError:
                self._last_error_category = "transport_error"
                if attempt < 2:
                    if time.monotonic() - request_started >= 90:
                        break
                    self._request_retry_count += 1
                    time.sleep(2 ** (attempt + 1))
                continue
            except (ValueError, TypeError, RuntimeError):
                raise RuntimeError("provider_failed") from None
        raise RuntimeError("provider_failed") from None
