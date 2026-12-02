CREATE TABLE trade_sector_daily (
  sector_name VARCHAR(128) NOT NULL, sector_level TINYINT NOT NULL,
  trade_date DATE NOT NULL, sector_code VARCHAR(16) NOT NULL,
  classification_version VARCHAR(16) NOT NULL, data_source VARCHAR(32) NOT NULL,
  change_pct DECIMAL(18,6) NULL, stock_count INT NULL,
  rise_count INT NULL, fall_count INT NULL, flat_count INT NULL,
  limit_up INT NULL, limit_down INT NULL, top_stock VARCHAR(16) NULL,
  top_stock_name VARCHAR(128) NULL, top_stock_pct DECIMAL(18,6) NULL,
  open_idx DECIMAL(20,6) NOT NULL, high_idx DECIMAL(20,6) NOT NULL,
  low_idx DECIMAL(20,6) NOT NULL, close_idx DECIMAL(20,6) NOT NULL,
  total_volume DECIMAL(24,6) NULL, total_amount DECIMAL(24,4) NULL,
  avg_turnover DECIMAL(18,6) NULL, kline_stock_count INT NULL,
  coverage_status VARCHAR(16) NOT NULL, source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (sector_name,sector_level,trade_date),
  UNIQUE KEY uq_sector_code_day (classification_version,sector_code,trade_date),
  KEY idx_sector_daily_date (sector_level,trade_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
