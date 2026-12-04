"""Conservative corporate-action signals; absence never proves an unchanged history."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import re
import time


def _action_signal(security_code, target_date, rows, *, limit, since_date=None):
    if not isinstance(rows, list) or limit <= 0 or len(rows) >= limit:
        raise ValueError("action_response_incomplete")
    effective_dates = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("ts_code") != security_code:
            raise ValueError("action_response_invalid")
        progress = row.get("div_proc")
        if progress in ("预案", "股东大会通过"):
            continue
        if progress != "实施":
            raise ValueError("action_progress_unknown")
        value = row.get("ex_date")
        if not isinstance(value, str) or not re.fullmatch(r"\d{8}", value):
            raise ValueError("action_date_invalid")
        try:
            ex_date = date.fromisoformat(value)
        except ValueError:
            raise ValueError("action_date_invalid") from None
        if ex_date <= target_date and (since_date is None or ex_date > since_date):
            effective_dates.add(ex_date)
    dates = tuple(sorted(effective_dates))
    return ("refresh" if dates else "unknown", dates)


def _daily_action_check(
    transport, code, asset_type, previous_date, target_date, *, factor_evidence=None
):
    from .market_universe import _reference_rows

    if asset_type not in ("a_share", "exchange_etf") or previous_date >= target_date:
        raise ValueError("action_scope_invalid")
    stock = asset_type == "a_share"
    events = _reference_rows(
        transport,
        "dividend" if stock else "fund_div",
        {"ts_code": code},
        ("ts_code", "ex_date", "div_proc"),
    )
    signal, dates = _action_signal(
        code, target_date, events, limit=2000, since_date=previous_date
    )
    if signal == "refresh":
        return "refresh", dates
    factors = _reference_rows(
        transport,
        "adj_factor" if stock else "fund_adj",
        {
            "ts_code": code,
            "start_date": previous_date.strftime("%Y%m%d"),
            "end_date": target_date.strftime("%Y%m%d"),
        },
        ("ts_code", "trade_date", "adj_factor"),
    )
    if len(factors) >= 2000:
        raise ValueError("factor_response_incomplete")
    values = {}
    for row in factors:
        if row["ts_code"] != code or row["trade_date"] in values:
            raise ValueError("factor_response_invalid")
        try:
            value = Decimal(str(row["adj_factor"]))
            if not value.is_finite() or value <= 0:
                raise ValueError("factor_response_invalid")
        except InvalidOperation:
            raise ValueError("factor_response_invalid") from None
        values[row["trade_date"]] = value
    old = values.get(previous_date.strftime("%Y%m%d"))
    new = values.get(target_date.strftime("%Y%m%d"))
    if old is None or new is None:
        raise ValueError("factor_response_incomplete")
    if factor_evidence is not None:
        factor_evidence.update(
            {date.fromisoformat(day): value for day, value in values.items()}
        )
    return ("refresh" if signal == "refresh" or old != new else "unchanged", dates)


def _batch_stock_action_signals(
    transport, codes, previous_dates, target_date, *, deadline=None
):
    """Prefetch current-window stock signals; missing evidence falls back per code."""
    from .market_universe import _reference_rows

    previous_dates = tuple(sorted(set(previous_dates)))
    if (
        not codes
        or not previous_dates
        or previous_dates[-1] >= target_date
        or (target_date - previous_dates[0]).days > 14
    ):
        return {}
    try:
        factors = {}
        for day in (*previous_dates, target_date):
            if deadline is not None and time.monotonic() >= deadline:
                return {}
            rows = _reference_rows(
                transport,
                "adj_factor",
                {"trade_date": day.strftime("%Y%m%d")},
                ("ts_code", "trade_date", "adj_factor"),
            )
            if len(rows) >= 10000:
                return {}
            values = {}
            for row in rows:
                code = row["ts_code"]
                if (
                    not isinstance(code, str)
                    or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
                    or row["trade_date"] != day.strftime("%Y%m%d")
                    or code in values
                ):
                    return {}
                value = Decimal(str(row["adj_factor"]))
                if not value.is_finite() or value <= 0:
                    return {}
                values[code] = value
            factors[day] = values
        events = {}
        day = previous_dates[0] + timedelta(days=1)
        while day <= target_date:
            if deadline is not None and time.monotonic() >= deadline:
                return {}
            rows = _reference_rows(
                transport,
                "dividend",
                {"ex_date": day.strftime("%Y%m%d")},
                ("ts_code", "ex_date", "div_proc"),
            )
            if len(rows) >= 2000:
                return {}
            for row in rows:
                code = row["ts_code"]
                if (
                    not isinstance(code, str)
                    or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
                    or row["ex_date"] != day.strftime("%Y%m%d")
                ):
                    return {}
                events.setdefault(code, []).append(row)
            day += timedelta(days=1)
    except (ValueError, TypeError, KeyError, RuntimeError, InvalidOperation):
        return {}
    signals = {}
    for code in codes:
        if not isinstance(code, str):
            continue
        for previous in previous_dates:
            old = factors[previous].get(code)
            new = factors[target_date].get(code)
            if old is None or new is None:
                continue
            try:
                event_signal, event_dates = _action_signal(
                    code,
                    target_date,
                    events.get(code, []),
                    limit=2000,
                    since_date=previous,
                )
            except ValueError:
                continue
            signals[(code, previous)] = (
                "refresh" if event_signal == "refresh" or old != new else "unchanged",
                event_dates,
            )
    return signals


def _batch_etf_action_signals(
    transport, codes, previous_dates, target_date, factors_by_day, *, deadline=None
):
    """Use complete dated fund events and validated daily factor pages."""
    from .market_universe import _reference_rows

    previous_dates = tuple(sorted(set(previous_dates)))
    if (
        not codes
        or not previous_dates
        or previous_dates[-1] >= target_date
        or (target_date - previous_dates[0]).days > 14
        or not factors_by_day
    ):
        return {}
    events = {}
    try:
        day = previous_dates[0] + timedelta(days=1)
        while day <= target_date:
            if deadline is not None and time.monotonic() >= deadline:
                return {}
            rows = _reference_rows(
                transport,
                "fund_div",
                {"ex_date": day.strftime("%Y%m%d")},
                ("ts_code", "ex_date", "div_proc"),
            )
            if len(rows) >= 2000:
                return {}
            for row in rows:
                code = row["ts_code"]
                if (
                    not isinstance(code, str)
                    or not re.fullmatch(r"\d{6}\.(SH|SZ|OF)", code)
                    or row["ex_date"] != day.strftime("%Y%m%d")
                ):
                    return {}
                events.setdefault(code, []).append(row)
            day += timedelta(days=1)
    except (ValueError, TypeError, KeyError, RuntimeError):
        return {}
    signals = {}
    for code in codes:
        for previous in previous_dates:
            try:
                old = Decimal(str(factors_by_day[previous][code]["adj_factor"]))
                new = Decimal(str(factors_by_day[target_date][code]["adj_factor"]))
                if not old.is_finite() or not new.is_finite() or old <= 0 or new <= 0:
                    continue
                event_signal, event_dates = _action_signal(
                    code,
                    target_date,
                    events.get(code, []),
                    limit=2000,
                    since_date=previous,
                )
            except (ValueError, TypeError, KeyError, InvalidOperation):
                continue
            signals[(code, previous)] = (
                "refresh" if event_signal == "refresh" or old != new else "unchanged",
                event_dates,
            )
    return signals
