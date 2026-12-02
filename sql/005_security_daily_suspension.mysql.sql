-- Apply only to an explicitly approved project database after inspecting conflicts.
CREATE TABLE trade_security_daily_suspension (
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  evidence_status ENUM('confirmed','revoked','conflict') NOT NULL,
  evidence_source VARCHAR(32) NOT NULL,
  first_confirmed_at DATETIME(6) NOT NULL,
  last_observed_at DATETIME(6) NOT NULL,
  resolution_reason VARCHAR(64) NULL,
  PRIMARY KEY (stock_code, trade_date),
  KEY idx_suspension_date_status (trade_date, evidence_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
