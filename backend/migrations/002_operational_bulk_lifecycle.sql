-- Apply once through the migration runner. Older MySQL 8 builds do not
-- support ADD COLUMN IF NOT EXISTS, so the runner checks metadata first.
ALTER TABLE customers ADD COLUMN upload_batch_id VARCHAR(64) NULL;
ALTER TABLE customers ADD COLUMN upload_date DATETIME NULL;
CREATE INDEX ix_customers_upload_batch_id ON customers (upload_batch_id);
CREATE INDEX ix_customers_upload_date ON customers (upload_date);
UPDATE contact_state SET outreach_status = 'PENDING' WHERE outreach_status = 'New';
