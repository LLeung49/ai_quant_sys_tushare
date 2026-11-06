-- Proposed isolated MySQL 8 schema for the SQLite release contract.
-- Review and apply only to a new database after credentials/schema are supplied.
-- Apply only after selecting ai_quant_sys_tushare_dev; no migration runner is included.
CREATE TABLE qs_batches (
  batch_id CHAR(32) PRIMARY KEY,
  scope VARCHAR(128) NOT NULL,
  request_key VARCHAR(255) NOT NULL,
  spec JSON NOT NULL,
  state ENUM('staged','ready','published') NOT NULL,
  quality JSON NULL,
  UNIQUE KEY uq_scope_request (scope, request_key)
) ENGINE=InnoDB;

CREATE TABLE qs_bars (
  batch_id CHAR(32) NOT NULL,
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  mode ENUM('raw','qfq','hfq') NOT NULL,
  payload JSON NOT NULL,
  PRIMARY KEY (batch_id, stock_code, trade_date, mode),
  CONSTRAINT fk_bars_batch FOREIGN KEY (batch_id) REFERENCES qs_batches(batch_id)
) ENGINE=InnoDB;

CREATE TABLE qs_exclusions (
  batch_id CHAR(32) NOT NULL,
  stock_code VARCHAR(16) NOT NULL,
  trade_date DATE NOT NULL,
  reason VARCHAR(128) NOT NULL,
  evidence VARCHAR(512) NOT NULL,
  PRIMARY KEY (batch_id, stock_code, trade_date),
  CONSTRAINT fk_exclusions_batch FOREIGN KEY (batch_id) REFERENCES qs_batches(batch_id)
) ENGINE=InnoDB;

CREATE TABLE qs_checkpoints (
  batch_id CHAR(32) NOT NULL,
  shard VARCHAR(512) NOT NULL,
  `cursor` JSON NOT NULL,
  revision BIGINT NOT NULL,
  PRIMARY KEY (batch_id, shard),
  CONSTRAINT fk_checkpoints_batch FOREIGN KEY (batch_id) REFERENCES qs_batches(batch_id)
) ENGINE=InnoDB;

CREATE TABLE qs_releases (
  release_id CHAR(32) PRIMARY KEY,
  batch_id CHAR(32) NOT NULL UNIQUE,
  scope VARCHAR(128) NOT NULL,
  parent_release CHAR(32) NULL,
  content_hash CHAR(64) NOT NULL,
  CONSTRAINT fk_releases_batch FOREIGN KEY (batch_id) REFERENCES qs_batches(batch_id)
) ENGINE=InnoDB;

CREATE TABLE qs_current (
  scope VARCHAR(128) PRIMARY KEY,
  release_id CHAR(32) NULL,
  CONSTRAINT fk_current_release FOREIGN KEY (release_id) REFERENCES qs_releases(release_id)
) ENGINE=InnoDB;

CREATE TABLE qs_events (
  event_id CHAR(32) PRIMARY KEY,
  scope VARCHAR(128) NOT NULL,
  action ENUM('publish','rollback') NOT NULL,
  release_id CHAR(32) NOT NULL,
  previous_id CHAR(32) NULL,
  created_at DATETIME(6) NOT NULL,
  KEY ix_scope_created (scope, created_at)
) ENGINE=InnoDB;
