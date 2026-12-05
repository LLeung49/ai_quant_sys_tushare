"""Manual C10 run against locally stored TuShare data."""
import argparse
from .macd_pool import load_daily_metrics
from .macd_pool_store import replace_macd_daily


def run(as_of_date, level):
    frame, quality = load_daily_metrics(as_of_date, level)
    count, hits = replace_macd_daily(frame, as_of_date, level, 'tushare', quality=quality)
    return {'as_of_date': as_of_date, 'level': level, 'entities': count, 'hits': hits, 'quality': quality}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--as-of-date', required=True)
    parser.add_argument('--level', type=int, choices=(1, 2), required=True)
    args = parser.parse_args()
    print(run(args.as_of_date, args.level))
