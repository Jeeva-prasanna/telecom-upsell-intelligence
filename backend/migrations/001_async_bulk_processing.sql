-- Apply once to an existing MySQL 8 database before deploying this release.
ALTER TABLE data_uploads ADD COLUMN IF NOT EXISTS celery_task_id VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE data_uploads ADD COLUMN IF NOT EXISTS result_summary JSON NOT NULL DEFAULT (JSON_OBJECT());
ALTER TABLE data_uploads ADD COLUMN IF NOT EXISTS result_preview JSON NOT NULL DEFAULT (JSON_ARRAY());
ALTER TABLE data_uploads ADD COLUMN IF NOT EXISTS failure_reason TEXT NOT NULL;
ALTER TABLE data_uploads ADD COLUMN IF NOT EXISTS completed_at DATETIME NULL;
CREATE INDEX IF NOT EXISTS ix_data_uploads_status ON data_uploads (status);
CREATE INDEX IF NOT EXISTS ix_data_uploads_celery_task_id ON data_uploads (celery_task_id);

CREATE TABLE IF NOT EXISTS prediction_outputs (
  id INTEGER NOT NULL AUTO_INCREMENT PRIMARY KEY,
  upload_id INTEGER NOT NULL,
  customer_db_id INTEGER NULL,
  customer_id VARCHAR(24) NOT NULL,
  prediction_label VARCHAR(24) NOT NULL,
  upsell_probability FLOAT NOT NULL,
  opportunity_score FLOAT NOT NULL,
  priority VARCHAR(16) NOT NULL,
  shap_explanation JSON NOT NULL,
  score_components JSON NOT NULL,
  retention_context JSON NOT NULL,
  recommendation JSON NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_prediction_outputs_upload FOREIGN KEY (upload_id) REFERENCES data_uploads (id) ON DELETE CASCADE,
  CONSTRAINT fk_prediction_outputs_customer FOREIGN KEY (customer_db_id) REFERENCES customers (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE INDEX ix_prediction_outputs_upload_id ON prediction_outputs (upload_id);
CREATE INDEX ix_prediction_outputs_customer_id ON prediction_outputs (customer_id);
