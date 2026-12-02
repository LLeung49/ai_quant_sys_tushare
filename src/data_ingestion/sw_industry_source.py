"""C05 finite SW directory/member source adapters."""

from datetime import datetime
import re

from data_ingestion.tushare_transport import TushareTransport


_INDEX_CODE = re.compile(r"^\d{6}\.SI$")
_STOCK_CODE = re.compile(r"^\d{6}\.(SH|SZ|BJ)$")
_CATALOG_FIELDS = (
    "index_code",
    "industry_name",
    "parent_code",
    "level",
    "industry_code",
    "is_pub",
    "src",
)
_MEMBER_FIELDS = (
    "l1_code",
    "l1_name",
    "l2_code",
    "l2_name",
    "l3_code",
    "l3_name",
    "ts_code",
    "name",
    "in_date",
    "out_date",
    "is_new",
)


class _AKShareLegacyCompat:
    """Only reconcile the installed AKShare name change for the fixed old function."""

    def __init__(self, ak_module, industry_codes):
        self._ak_module = ak_module
        self._industry_codes = set(industry_codes)

    def sw_index_second_info(self):
        frame = self._ak_module.index_second_info_sw()
        required = {"行业代码", "行业名称", "上级行业"}
        if not required.issubset(frame.columns):
            raise ValueError("akshare_catalog_fields_missing")
        selected = frame[
            frame["行业代码"].astype(str).isin(self._industry_codes)
        ].copy()
        self.catalog_by_code = {
            str(row["行业代码"]): str(row["行业名称"])
            for row in selected.to_dict("records")
        }
        if set(self.catalog_by_code) != self._industry_codes:
            raise ValueError("akshare_scope_incomplete")
        return selected

    def index_component_sw(self, symbol):
        return self._ak_module.index_component_sw(symbol=symbol)


def _rows(data, required):
    if not isinstance(data, dict):
        raise ValueError("source_response_invalid")
    fields = data.get("fields")
    items = data.get("items")
    if not isinstance(fields, list) or not isinstance(items, list):
        raise ValueError("source_response_invalid")
    if len(fields) != len(set(fields)) or not set(required).issubset(fields):
        raise ValueError("source_fields_missing")
    if len(items) >= 2000:
        raise ValueError("page_saturated")
    if any(not isinstance(item, list) or len(item) != len(fields) for item in items):
        raise ValueError("source_row_shape_invalid")
    return [dict(zip(fields, item, strict=True)) for item in items]


def _date(value, *, optional=False):
    if value in (None, "") and optional:
        return None
    raw = str(value)
    if not re.fullmatch(r"\d{8}", raw):
        raise ValueError("member_date_invalid")
    try:
        return datetime.strptime(raw, "%Y%m%d").date()
    except ValueError:
        raise ValueError("member_date_invalid") from None


def _fetch_tushare_scope(industry_codes, transport=None, on_industry_complete=None):
    """Fetch a finite L2 scope. Both current and former records are required."""

    transport = transport or TushareTransport()
    codes = tuple(dict.fromkeys(industry_codes))
    if not codes or any(not _INDEX_CODE.fullmatch(code) for code in codes):
        raise ValueError("industry_scope_invalid")
    catalog = {}
    members = []
    current_by_stock = {}
    member_keys = {}
    for l2_code in codes:
        l2_rows = _rows(
            transport.request(
                "index_classify",
                {"level": "L2", "src": "SW2021", "index_code": l2_code},
                _CATALOG_FIELDS,
            ),
            _CATALOG_FIELDS,
        )
        if len(l2_rows) != 1:
            raise ValueError("catalog_incomplete")
        l2 = l2_rows[0]
        parent_industry_code = str(l2["parent_code"] or "").strip()
        if (
            l2["index_code"] != l2_code
            or l2["level"] != "L2"
            or l2.get("src") != "SW2021"
            or not re.fullmatch(r"\d{6}", parent_industry_code)
            or not str(l2["industry_name"] or "").strip()
        ):
            raise ValueError("catalog_parent_or_version_invalid")
        l1_rows = _rows(
            transport.request(
                "index_classify",
                {"level": "L1", "src": "SW2021"},
                _CATALOG_FIELDS,
            ),
            _CATALOG_FIELDS,
        )
        parents = [
            row for row in l1_rows if str(row["industry_code"]) == parent_industry_code
        ]
        if len(parents) != 1:
            raise ValueError("catalog_parent_missing")
        l1 = parents[0]
        if (
            not _INDEX_CODE.fullmatch(str(l1["index_code"]))
            or l1["level"] != "L1"
            or l1.get("src") != "SW2021"
            or not str(l1["industry_name"] or "").strip()
        ):
            raise ValueError("catalog_parent_invalid")
        parent = l1["index_code"]
        l2 = dict(l2, parent_code=parent)
        for row in (l1, l2):
            previous = catalog.get(row["index_code"])
            if previous is not None and previous != row:
                raise ValueError("catalog_conflict")
            catalog[row["index_code"]] = row
        scoped = []
        for flag in ("Y", "N"):
            rows = _rows(
                transport.request(
                    "index_member_all",
                    {"l2_code": l2_code, "is_new": flag},
                    _MEMBER_FIELDS,
                ),
                _MEMBER_FIELDS,
            )
            for row in rows:
                stock_code = str(row["ts_code"] or "").strip().upper()
                if not _STOCK_CODE.fullmatch(stock_code):
                    raise ValueError("member_stock_code_invalid")
                if (
                    row["l1_code"] != parent
                    or row["l2_code"] != l2_code
                    or row["l1_name"] != l1["industry_name"]
                    or row["l2_name"] != l2["industry_name"]
                    or row["is_new"] != flag
                ):
                    raise ValueError("member_parent_or_version_invalid")
                in_date = _date(row["in_date"])
                out_date = _date(row["out_date"], optional=True)
                if out_date is not None and out_date < in_date:
                    raise ValueError("member_date_invalid")
                if flag == "Y" and out_date is not None:
                    raise ValueError("current_member_has_exit_date")
                if flag == "N" and out_date is None:
                    raise ValueError("former_member_missing_exit_date")
                member = {
                    "stock_code": stock_code,
                    "stock_name": str(row["name"] or "").strip() or stock_code,
                    "l1_code": parent,
                    "l2_code": l2_code,
                    "in_date": in_date,
                    "out_date": out_date,
                    "is_current": flag == "Y",
                }
                key = (stock_code, l2_code, in_date)
                if key in member_keys:
                    raise ValueError("member_duplicate")
                member_keys[key] = member
                if flag == "Y":
                    prior = current_by_stock.get(stock_code)
                    if prior is not None and prior != l2_code:
                        raise ValueError("member_current_conflict")
                    current_by_stock[stock_code] = l2_code
                scoped.append(member)
        if not scoped:
            raise ValueError("member_response_empty_unverified")
        by_stock = {}
        for member in scoped:
            by_stock.setdefault(member["stock_code"], []).append(member)
        for periods in by_stock.values():
            periods.sort(key=lambda member: member["in_date"])
            for earlier, later in zip(periods, periods[1:]):
                if (
                    earlier["out_date"] is None
                    or earlier["out_date"] > later["in_date"]
                ):
                    raise ValueError("member_period_overlap")
        members.extend(scoped)
        if on_industry_complete is not None:
            on_industry_complete(l2_code)
    return catalog, members
