"""C05 source contract: bounded scope, complete fields, and no silent fallback."""

import json
from pathlib import Path

import pytest


FIXTURE = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures/c05/sw_industry.json").read_text()
)


def _response(rows):
    fields = list(rows[0]) if rows else list(FIXTURE["current_members"][0])
    return {
        "fields": fields,
        "items": [[row.get(field) for field in fields] for row in rows],
    }


class FakeTransport:
    def __init__(self, *, catalog=None, current=None, former=None):
        self.catalog = catalog or FIXTURE["catalog"]
        self.current = FIXTURE["current_members"] if current is None else current
        self.former = [FIXTURE["former_member"]] if former is None else former
        self.calls = []

    def request(self, api_name, parameters, fields):
        self.calls.append((api_name, dict(parameters), fields))
        if api_name == "index_classify":
            rows = [
                r
                for r in self.catalog
                if r["level"] == parameters["level"]
                and (
                    "index_code" not in parameters
                    or r["index_code"] == parameters["index_code"]
                )
            ]
            return _response(rows)
        assert api_name == "index_member_all"
        rows = self.current if parameters["is_new"] == "Y" else self.former
        return _response([r for r in rows if r["l2_code"] == parameters["l2_code"]])


def test_fetch_tushare_scope_validates_parent_and_both_member_states():
    from data_ingestion.sw_industry_source import _fetch_tushare_scope

    transport = FakeTransport()
    catalog, members = _fetch_tushare_scope(("801016.SI",), transport)
    assert catalog["801016.SI"]["parent_code"] == "801010.SI"
    assert {m["stock_code"] for m in members if m["is_current"]} >= {
        "000998.SZ",
        "600598.SH",
    }
    assert any(
        m["out_date"].isoformat() == "2023-12-31"
        for m in members
        if not m["is_current"]
    )
    assert [call[0] for call in transport.calls] == [
        "index_classify",
        "index_classify",
        "index_member_all",
        "index_member_all",
    ]


def test_progress_callback_runs_once_after_each_validated_industry():
    from data_ingestion.sw_industry_source import _fetch_tushare_scope

    class RetryingTransport(FakeTransport):
        def request(self, api_name, parameters, fields):
            # A transport retry is represented in the trace but is not a work item.
            return super().request(api_name, parameters, fields)

    calls = []
    transport = RetryingTransport()
    _fetch_tushare_scope(("801016.SI",), transport, on_industry_complete=calls.append)
    assert calls == ["801016.SI"]
    assert len(transport.calls) == 4
    assert [call[0] for call in transport.calls] == [
        "index_classify",
        "index_classify",
        "index_member_all",
        "index_member_all",
    ]
    assert _fetch_tushare_scope(("801016.SI",), FakeTransport())


def test_progress_callback_does_not_fire_for_invalid_industry():
    from data_ingestion.sw_industry_source import _fetch_tushare_scope

    calls = []
    with pytest.raises(ValueError):
        _fetch_tushare_scope(
            ("801016.SI",),
            FakeTransport(current=[], former=[]),
            on_industry_complete=calls.append,
        )
    assert calls == []


def test_fetch_tushare_scope_rejects_malformed_parent_and_saturation():
    from data_ingestion.sw_industry_source import _fetch_tushare_scope

    bad = [dict(row) for row in FIXTURE["catalog"]]
    next(r for r in bad if r["index_code"] == "801016.SI")["parent_code"] = "370000"
    with pytest.raises(ValueError, match="parent"):
        _fetch_tushare_scope(("801016.SI",), FakeTransport(catalog=bad))

    page = [
        dict(FIXTURE["current_members"][0], ts_code=f"{n:06d}.SZ") for n in range(2000)
    ]
    with pytest.raises(ValueError, match="page_saturated"):
        _fetch_tushare_scope(("801016.SI",), FakeTransport(current=page))


def test_fetch_tushare_scope_rejects_empty_and_conflicting_current_members():
    from data_ingestion.sw_industry_source import _fetch_tushare_scope

    with pytest.raises(ValueError, match="empty"):
        _fetch_tushare_scope(("801016.SI",), FakeTransport(current=[], former=[]))

    duplicate = FIXTURE["current_members"] + [
        dict(FIXTURE["current_members"][0], name="冲突名称")
    ]
    with pytest.raises(ValueError, match="duplicate"):
        _fetch_tushare_scope(("801016.SI",), FakeTransport(current=duplicate))

    overlap = [dict(FIXTURE["former_member"], in_date="20231201", out_date="20250101")]
    with pytest.raises(ValueError, match="period_overlap"):
        _fetch_tushare_scope(("801016.SI",), FakeTransport(former=overlap))


def test_akshare_compat_uses_installed_method_without_changing_legacy_names():
    from data_ingestion.sw_industry_source import _AKShareLegacyCompat

    class InstalledAK:
        def index_second_info_sw(self):
            import pandas as pd

            return pd.DataFrame(
                [
                    {
                        "行业代码": "801016.SI",
                        "行业名称": "种植业",
                        "上级行业": "农林牧渔",
                    },
                    {
                        "行业代码": "801783.SI",
                        "行业名称": "医疗服务",
                        "上级行业": "医药生物",
                    },
                ]
            )

        def index_component_sw(self, symbol):
            import pandas as pd

            assert symbol == "801016"
            return pd.DataFrame([{"证券代码": "000998", "证券名称": "隆平高科"}])

    adapter = _AKShareLegacyCompat(InstalledAK(), ("801016.SI",))
    assert len(adapter.sw_index_second_info()) == 1
    assert adapter.index_component_sw("801016").iloc[0]["证券代码"] == "000998"
