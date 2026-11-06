"""Bounded orchestration for preparing market history for scanners.

The source owns calendar, universe, provider and atomic persistence. The public
orchestrator never treats an empty provider response as evidence of suspension.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

AssetType = Literal["a_share", "exchange_etf"]
Operation = Literal["daily_update", "retry_missing", "bounded_history"]
ProblemCode = Literal[
    "universe_unavailable",
    "non_trading_day",
    "permission_denied",
    "schema_mismatch",
    "invalid_bar",
    "missing_factor",
    "truncated_response",
    "storage_failure",
    "coverage_unverified",
    "source_failure",
]


@dataclass(frozen=True)
class PrepareMarketHistory:
    asset_type: AssetType
    operation: Operation = "daily_update"
    target_date: date | None = None
    security_codes: tuple[str, ...] | None = None
    history_start_date: date | None = None


@dataclass(frozen=True)
class SecurityProblem:
    security_code: str | None
    code: ProblemCode


class MarketHistorySourceError(RuntimeError):
    """A safe source error; global errors stop the request."""

    def __init__(self, code: str, *, global_failure: bool = False):
        super().__init__(code)
        self.code = code
        self.global_failure = global_failure


@dataclass(frozen=True)
class MarketPreparationResult:
    status: Literal["success", "partial", "failed", "nothing_to_retry"]
    prepared_codes: tuple[str, ...]
    missing_target_codes: tuple[str, ...]
    errors: tuple[SecurityProblem, ...]
    coverage_complete: bool
    target_date: date
    start_date: date
    asset_type: AssetType
    scope: Literal["local_universe", "explicit_subset", "missing_subset"]
    data_source: str
    run_id: str
    confirmed_suspensions: tuple[tuple[str, str], ...] = ()


class MarketHistorySource(Protocol):
    def is_trading_day(self, day: date) -> bool: ...
    def selected_codes(self, asset_type: AssetType) -> tuple[str, ...]: ...
    def missing_codes(self, asset_type: AssetType, day: date) -> tuple[str, ...]: ...
    def coverage_verified(
        self, asset_type: AssetType, codes: tuple[str, ...], start: date, end: date
    ) -> bool: ...
    def fetch_and_save(
        self, asset_type: AssetType, code: str, start: date, end: date
    ) -> Literal["prepared", "missing_target"]: ...


def prepare_market_history(
    request: PrepareMarketHistory, source: MarketHistorySource
) -> MarketPreparationResult:
    """Run an explicitly scoped request using an injected, auditable source."""
    if request.asset_type not in ("a_share", "exchange_etf") or request.operation not in (
        "daily_update",
        "retry_missing",
        "bounded_history",
    ):
        raise ValueError("invalid_request")
    target = request.target_date or datetime.now(ZoneInfo("Asia/Shanghai")).date()
    if type(target) is not date:
        raise ValueError("invalid_request")
    start = request.history_start_date or target - timedelta(days=10)
    if type(start) is not date or start > target:
        raise ValueError("invalid_request")
    if request.operation == "bounded_history" and (
        not request.security_codes or request.history_start_date is None
    ):
        raise ValueError("invalid_request")
    if request.operation == "retry_missing" and request.security_codes is not None:
        raise ValueError("invalid_request")
    if request.security_codes is not None and (
        not request.security_codes
        or any(
            not isinstance(code, str) or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
            for code in request.security_codes
        )
    ):
        raise ValueError("invalid_request")
    scope = (
        "missing_subset"
        if request.operation == "retry_missing"
        else "explicit_subset"
        if request.security_codes is not None
        else "local_universe"
    )
    run_id = uuid4().hex

    def result(status, prepared=(), missing=(), errors=(), complete=False, confirmed=()):
        return MarketPreparationResult(
            status,
            prepared,
            missing,
            errors,
            complete,
            target,
            start,
            request.asset_type,
            scope,
            "tushare_compatible",
            run_id,
            confirmed,
        )

    try:
        if not source.is_trading_day(target):
            return result("failed", errors=(SecurityProblem(None, "non_trading_day"),))
        if request.operation == "retry_missing":
            codes = source.missing_codes(request.asset_type, target)
            if not codes:
                return result("nothing_to_retry")
        elif request.security_codes is not None:
            codes = request.security_codes
        else:
            dated_selection = getattr(source, "selected_codes_for_date", None)
            codes = (
                dated_selection(request.asset_type, target)
                if callable(dated_selection)
                else source.selected_codes(request.asset_type)
            )
            if not codes:
                return result("failed", errors=(SecurityProblem(None, "universe_unavailable"),))
    except MarketHistorySourceError as exc:
        code = (
            exc.code
            if exc.code in {"universe_unavailable", "storage_failure"}
            else "source_failure"
        )
        return result("failed", errors=(SecurityProblem(None, code),))
    codes = tuple(sorted(set(codes)))
    prepared, missing, errors, confirmed = [], [], [], []
    transactional = all(
        callable(getattr(source, name, None)) for name in ("start_run", "commit_run", "abort_run")
    )
    if transactional:
        source.start_run()
    for code in codes:
        try:
            outcome = source.fetch_and_save(request.asset_type, code, start, target)
            if outcome == "prepared":
                prepared.append(code)
            elif outcome == "missing_target":
                missing.append(code)
                lookup = getattr(source, "confirmed_suspension", None)
                if (
                    callable(lookup)
                    and lookup(request.asset_type, code, target) == "tushare_compatible:suspend_d"
                ):
                    confirmed.append((code, "tushare_compatible:suspend_d"))
            else:
                raise MarketHistorySourceError("schema_mismatch", global_failure=True)
        except MarketHistorySourceError as exc:
            # Only codes from the allowlist can cross this boundary.
            safe_codes = {
                "permission_denied",
                "schema_mismatch",
                "invalid_bar",
                "missing_factor",
                "truncated_response",
                "storage_failure",
                "source_failure",
                "universe_unavailable",
            }
            error_code = exc.code if exc.code in safe_codes else "source_failure"
            if exc.global_failure:
                if transactional:
                    source.abort_run()
                return result("failed", errors=(SecurityProblem(None, error_code),))
            errors.append(SecurityProblem(code, error_code))
        except Exception:
            if transactional:
                source.abort_run()
            raise
    try:
        verified = source.coverage_verified(request.asset_type, codes, start, target)
        if transactional:
            if callable(getattr(source, "stage_missing", None)):
                source.stage_missing(request.asset_type, target, codes, prepared)
            source.commit_run()
    except MarketHistorySourceError:
        if transactional:
            source.abort_run()
        return result("failed", errors=(SecurityProblem(None, "storage_failure"),))
    except Exception:
        if transactional:
            source.abort_run()
        raise
    if not verified:
        errors.append(SecurityProblem(None, "coverage_unverified"))
    complete = verified and not missing and not errors
    status = "success" if complete else "partial" if prepared else "failed"
    return result(
        status, tuple(prepared), tuple(missing), tuple(errors), complete, tuple(confirmed)
    )
