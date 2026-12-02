"""Run C05 TuShare membership sync for an explicit finite industry scope."""

import argparse
from dataclasses import asdict
from datetime import date
import json
import re
import sys
import time

from morning_conference.sector_rotation.industry_meta import (
    IndustrySyncCommand,
    sync_sw_industry_members,
)


class _Progress:
    def __init__(self, total, stream):
        self.total, self.stream = total, stream
        self.done, self.closed, self.disabled = 0, False, False
        self.last = time.monotonic()
        self.bar = None
        try:
            tty = stream.isatty()
        except Exception:
            tty = False
            self.disabled = True
        if tty:
            try:
                from tqdm import tqdm

                self.bar = tqdm(
                    total=total, desc="C05 行业源收集", file=stream, unit="industry"
                )
            except Exception:
                self.disabled = True
        elif not self.disabled:
            self._write("started")

    def _write(self, state):
        try:
            self.stream.write(
                f"c05_progress state={state} done={self.done} total={self.total}\n"
            )
            self.stream.flush()
        except Exception:
            self.disabled = True

    def advance(self, _industry_code):
        if self.closed:
            return
        self.done += 1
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
            self._write("source_collected" if self.done == self.total else "incomplete")


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of-date", required=True)
    parser.add_argument("--industry-code", action="append", required=True)
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        target = date.fromisoformat(args.as_of_date)
    except ValueError:
        raise SystemExit("as_of_date_invalid") from None
    codes = tuple(args.industry_code)
    if (
        target.isoformat() != args.as_of_date
        or len(codes) != len(set(codes))
        or any(re.fullmatch(r"\d{6}\.SI", code) is None for code in codes)
    ):
        raise SystemExit("industry_scope_invalid")
    progress = _Progress(len(codes), sys.stderr)
    try:
        result = sync_sw_industry_members(
            IndustrySyncCommand(target, codes, "tushare"),
            on_industry_collected=progress.advance,
        )
    except KeyboardInterrupt:
        progress.close()
        raise
    except Exception:
        progress.close()
        print(json.dumps({"status": "failed", "reason": "industry_sync_failed"}))
        return 1
    progress.close(success=True)
    print(json.dumps(asdict(result), ensure_ascii=False, default=str, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
