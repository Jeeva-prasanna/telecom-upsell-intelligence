-- Normalized phone identity for cumulative CDR upserts.
-- MySQL permits multiple NULLs in a UNIQUE index, allowing legacy masked-only
-- rows to be upgraded as their phone numbers appear in later uploads.
ALTER TABLE customers
    ADD COLUMN phone_number VARCHAR(32) NULL AFTER customer_id;

CREATE UNIQUE INDEX ix_customers_phone_number ON customers (phone_number);
