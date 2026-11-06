-- Apply to the independent project schema before using B01 preparation.
CREATE TABLE IF NOT EXISTS qs_scanner_gaps (
  asset_type VARCHAR(20) NOT NULL,
  target_date DATE NOT NULL,
  security_code VARCHAR(16) NOT NULL,
  PRIMARY KEY (asset_type, target_date, security_code)
) ENGINE=InnoDB;
