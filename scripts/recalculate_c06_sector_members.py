"""Finite C06 member repair: refresh reference, preview, or explicitly execute."""

import argparse
from dataclasses import asdict
from datetime import date
import json

from morning_conference.sector_rotation.sector_market_data import (
    SectorMemberRecalculationCommand,
    _refresh_listing_evidence,
    recalculate_sector_member_statistics,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-date", type=date.fromisoformat, default=date(2026, 11, 19)
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--refresh-listing-evidence", action="store_true")
    mode.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        command = SectorMemberRecalculationCommand(args.target_date, args.execute)
        if args.refresh_listing_evidence:
            summary = _refresh_listing_evidence(command.target_date)
        else:
            result = recalculate_sector_member_statistics(command)
            summary = asdict(result)
            # Keep the full security/day audit in the file, not thousands of
            # terminal lines that hide the outcome an operator needs to review.
            for key in (
                "member_statistics",
                "member_exclusions",
                "missing_member_bars",
                "unresolved_listings",
            ):
                summary[key + "_count"] = len(summary.pop(key))
        print(json.dumps(summary, ensure_ascii=False, default=str))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "mode": "evidence_refresh"
                    if args.refresh_listing_evidence
                    else "execute"
                    if args.execute
                    else "preview",
                    "status": "failed",
                    "reason": str(exc)
                    if isinstance(exc, (ValueError, RuntimeError))
                    else "recalculation_failed",
                    "request_count": getattr(exc, "request_count", 0),
                    "retry_count": getattr(exc, "retry_count", 0),
                },
                ensure_ascii=False,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
