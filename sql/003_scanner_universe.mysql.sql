-- Apply only to the independent project database.
CREATE TABLE IF NOT EXISTS qs_scanner_universe (
  asset_type VARCHAR(20) NOT NULL,
  security_code VARCHAR(16) NOT NULL,
  observed_on DATE NOT NULL,
  PRIMARY KEY (asset_type, security_code)
) ENGINE=InnoDB;
