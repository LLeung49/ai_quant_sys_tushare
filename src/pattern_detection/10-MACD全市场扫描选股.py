"""Compatibility entry for the MACD market scanner."""

from quant_sys.scanner_cli import main

if __name__ == "__main__":
    raise SystemExit(main("macd"))
