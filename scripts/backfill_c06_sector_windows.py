"""Explicit preview/execute entry point for the bounded C06-M01 window."""

import argparse
from datetime import date
import json
import sys
import time

from morning_conference.sector_rotation.sector_market_data import (
    SectorWindowBackfillCommand,
    backfill_sector_windows,
)


class _Progress:
    def __init__(self, total, stream):
        self.total = total
        self.stream = stream
        self.done = 0
        self.available = 0
        self.unavailable = 0
        self.closed = False
        self.started = time.monotonic()
        self.last = self.started
        self.bar = None
        self.disabled = False
        try:
            tty = stream.isatty()
        except Exception:
            tty = False
            self.disabled = True
        if tty:
            try:
                from tqdm import tqdm

                self.bar = tqdm(total=total, desc="C06 行业日", file=stream, unit="key")
            except Exception:
                self.disabled = True
        elif not self.disabled:
            self._write("started")

    def _write(self, state):
        try:
            self.stream.write(
                f"c06_progress state={state} done={self.done} total={self.total} "
                f"available={self.available} unavailable={self.unavailable}\n"
            )
            self.stream.flush()
        except Exception:
            self.disabled = True

    def advance(self, _level, _code, _day, state):
        if self.closed:
            return
        self.done += 1
        if state == "available":
            self.available += 1
        else:
            self.unavailable += 1
        try:
            if self.bar is not None:
                self.bar.update(1)
            elif not self.disabled and (
                self.done % 100 == 0 or time.monotonic() - self.last >= 60
            ):
                self._write("running")
                self.last = time.monotonic()
        except Exception:
            self.disabled = True

    def close(self, success=False):
        if self.closed:
            return
        self.closed = True
        if self.bar is not None:
            try:
                self.bar.close()
            except Exception:
                pass
        elif success and not self.disabled:
            self._write("finished" if self.done == self.total else "incomplete")


def _parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-date", default="2026-11-19")
    parser.add_argument("--execute", action="store_true")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        target_date = date.fromisoformat(args.target_date)
    except ValueError:
        raise SystemExit("target_date_invalid") from None
    progress = None
    try:
        command = SectorWindowBackfillCommand(
            target_date=target_date, execute=args.execute
        )
        if args.execute:
            # The execution context freezes this denominator before collection.
            # The production catalog is 31 + 134 industries over 61 dates.
            progress = _Progress(10065, sys.stderr)
        if progress is None:
            result = backfill_sector_windows(command)
        else:
            result = backfill_sector_windows(command, on_work_item=progress.advance)
    except BaseException:
        if progress is not None:
            progress.close()
        raise
    if progress is not None:
        progress.close(success=True)
    payload = {
        "mode": result.mode,
        "target_date": result.context.trade_dates[-1].isoformat(),
        "window_start": result.context.trade_dates[0].isoformat(),
        "observations": len(result.context.trade_dates),
        "catalog_counts": result.context.catalog_counts,
        "audit_key_count": result.context.audit_key_count,
        "request_budget": result.context.request_budget,
        "bar_count": len(result.bars),
    }
    payload["gaps"] = {
        f"L{level}:{code}": reason
        for (level, code), reason in (result.gaps or {}).items()
    }
    payload["readiness"] = {
        str(level): {
            "status": audit.status,
            "eligible_industries": audit.eligible_industries,
            "coverage_ratio": audit.coverage_ratio,
            "reasons": audit.reasons,
        }
        for level, audit in (result.readiness or {}).items()
    }
    print(json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
