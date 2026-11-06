"""Small synthetic end-to-end run; never contacts a provider or user database."""

import json
from datetime import date
from decimal import Decimal
from tempfile import TemporaryDirectory
from pathlib import Path

from quant_sys.market import CanonicalBar
from quant_sys.pipeline import publish_projected
from quant_sys.projection import AdjustmentFactor
from quant_sys.storage import SQLiteReleaseStore


def run_demo():
    day1, day2 = date(2026, 10, 27), date(2026, 10, 28)
    code = "000001.SZ"
    raw = tuple(
        CanonicalBar(
            code,
            day,
            Decimal("10"),
            Decimal("11"),
            Decimal("9"),
            Decimal("10"),
            Decimal("1.25"),
            Decimal("1250"),
            "raw",
            "lot",
            "CNY",
            "synthetic",
            "demo-raw-v1",
            day,
        )
        for day in (day1, day2)
    )
    factors = tuple(
        AdjustmentFactor(code, day, factor, "synthetic")
        for day, factor in ((day1, Decimal("2")), (day2, Decimal("4")))
    )
    provenance = {
        "provider": "synthetic",
        "interface": "offline-demo",
        "fetched_at": "2026-10-29T00:00:00+00:00",
        "available_at": None,
        "availability_basis": "unknown",
    }
    with TemporaryDirectory(prefix="quant-data-demo-") as directory:
        store = SQLiteReleaseStore(Path(directory) / "demo.sqlite")
        release = publish_projected(
            store,
            scope="stock",
            request_key="demo-v1",
            expected_keys=((code, day1), (code, day2)),
            raw_bars=raw,
            factors=factors,
            qfq_anchor=day2,
            hfq_base=day1,
            raw_version="demo-raw-v1",
            factor_version="demo-factor-v1",
            provenance=provenance,
            expected_current=None,
        )
        counts = {
            mode: len(store.load_window((code,), day2, 2, mode, release.release_id).rows[code])
            for mode in ("raw", "qfq", "hfq")
        }
        result = {"status": "published", "mode": "synthetic-offline", "rows": counts}
        store.close()
        return json.dumps(result, sort_keys=True)
