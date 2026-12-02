-- Apply only after selecting an approved independent database.
-- Inspect an existing trade_stock_status before applying; CREATE IF NOT EXISTS
-- never proves that an existing physical layout is compatible.

CREATE TABLE IF NOT EXISTS trade_stock_status (
  stock_code VARCHAR(16) NOT NULL,
  stock_name VARCHAR(128) NULL,
  sector_1 VARCHAR(128) NULL,
  sector_2 VARCHAR(128) NULL,
  PRIMARY KEY (stock_code),
  KEY idx_stock_status_sector_1 (sector_1),
  KEY idx_stock_status_sector_2 (sector_2)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS trade_sw_industry (
  classification_version VARCHAR(16) NOT NULL,
  industry_code VARCHAR(16) NOT NULL,
  industry_name VARCHAR(128) NOT NULL,
  industry_level TINYINT NOT NULL,
  parent_code VARCHAR(16) NULL,
  is_published BOOLEAN NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, industry_code),
  KEY idx_sw_industry_parent (classification_version, industry_level, parent_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS trade_sw_member_history (
  classification_version VARCHAR(16) NOT NULL,
  stock_code VARCHAR(16) NOT NULL,
  l1_code VARCHAR(16) NOT NULL,
  l2_code VARCHAR(16) NOT NULL,
  in_date DATE NOT NULL,
  out_date DATE NULL,
  source_observed_at DATETIME NOT NULL,
  PRIMARY KEY (classification_version, stock_code, l2_code, in_date),
  KEY idx_sw_member_industry_date (classification_version, l2_code, in_date, out_date),
  KEY idx_sw_member_stock_date (classification_version, stock_code, in_date, out_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
