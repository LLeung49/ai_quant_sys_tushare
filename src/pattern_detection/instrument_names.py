"""Resolve scanned instrument names from local metadata, with cache fallback."""

from data_ingestion.db_config import execute_query

try:
    from data_ingestion.utils import get_instrument_names
except ModuleNotFoundError as exc:
    if exc.name != "data_ingestion.utils":
        raise

    def get_instrument_names(codes):
        return {code: code for code in codes}


def get_scan_names(codes):
    """Return display names for scan hits, preferring trade_stock_status."""
    codes = list(dict.fromkeys(codes))
    if not codes:
        return {}

    names = {}
    try:
        for offset in range(0, len(codes), 500):
            batch = codes[offset : offset + 500]
            placeholders = ", ".join(["%s"] * len(batch))
            sql = (
                "SELECT stock_code, stock_name FROM trade_stock_status "
                f"WHERE stock_code IN ({placeholders})"
            )
            for row in execute_query(sql, batch):
                name = row.get("stock_name")
                if isinstance(name, str) and name.strip():
                    names[row["stock_code"]] = name.strip()
    except Exception:
        print("  [名称] 本地标的名称查询失败，使用名称回退")

    missing = [code for code in codes if code not in names]
    if missing:
        fallback = get_instrument_names(missing)
        names.update({code: fallback.get(code, code) for code in missing})
    if any(name == code for code, name in names.items()):
        print("  [名称] 部分证券使用代码显示，相关股票的 ST 状态未核实")
    return names
