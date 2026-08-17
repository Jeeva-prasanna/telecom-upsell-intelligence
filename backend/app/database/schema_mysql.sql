-- =====================================================================
-- Telecom Upsell Intelligence Platform - MySQL schema
--
-- Generated from the SQLAlchemy models, so it always matches the ORM.
-- Regenerate with:  python -m app.database.schema_dump
--
-- Usage:
--   mysql -u root -p < backend/app/database/schema_mysql.sql
-- Then set DATABASE_URL in backend/.env and run:
--   python -m app.database.seed
-- =====================================================================

CREATE DATABASE IF NOT EXISTS telecom_upsell
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE telecom_upsell;

-- Create an application user with least privilege (edit the password first):
-- CREATE USER IF NOT EXISTS 'telecom_app'@'localhost' IDENTIFIED BY 'CHANGE_ME';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON telecom_upsell.* TO 'telecom_app'@'localhost';
-- FLUSH PRIVILEGES;

SET FOREIGN_KEY_CHECKS = 0;


-- ---------------------------------------------------------------- customer_segments
CREATE TABLE IF NOT EXISTS customer_segments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(64) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	rule_summary VARCHAR(255) NOT NULL, 
	customer_count INTEGER NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ---------------------------------------------------------------- model_versions
CREATE TABLE IF NOT EXISTS model_versions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	model_id VARCHAR(48) NOT NULL, 
	version VARCHAR(24) NOT NULL, 
	algorithm VARCHAR(64) NOT NULL, 
	training_date DATETIME NOT NULL, 
	dataset_version VARCHAR(64) NOT NULL, 
	training_rows INTEGER NOT NULL, 
	validation_rows INTEGER NOT NULL, 
	test_rows INTEGER NOT NULL, 
	feature_count INTEGER NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	created_by VARCHAR(64) NOT NULL, 
	notes TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_model_version UNIQUE (model_id, version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_model_versions_created_at ON model_versions (created_at);
CREATE INDEX ix_model_versions_status ON model_versions (status);

-- ---------------------------------------------------------------- notifications
CREATE TABLE IF NOT EXISTS notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(160) NOT NULL, 
	message TEXT NOT NULL, 
	level VARCHAR(16) NOT NULL, 
	category VARCHAR(48) NOT NULL, 
	link VARCHAR(255) NOT NULL, 
	target_role VARCHAR(32) NOT NULL, 
	is_read BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_notifications_is_read ON notifications (is_read);
CREATE INDEX ix_notifications_target_role ON notifications (target_role);
CREATE INDEX ix_notifications_level ON notifications (level);
CREATE INDEX ix_notifications_created_at ON notifications (created_at);

-- ---------------------------------------------------------------- recommendations
CREATE TABLE IF NOT EXISTS recommendations (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(32) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	category VARCHAR(48) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	monthly_price FLOAT NOT NULL, 
	is_active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ---------------------------------------------------------------- roles
CREATE TABLE IF NOT EXISTS roles (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(50) NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	permissions JSON NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ---------------------------------------------------------------- model_metrics
CREATE TABLE IF NOT EXISTS model_metrics (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	model_version_id INTEGER NOT NULL, 
	split VARCHAR(16) NOT NULL, 
	target VARCHAR(24) NOT NULL, 
	accuracy FLOAT NOT NULL, 
	`precision` FLOAT NOT NULL, 
	recall FLOAT NOT NULL, 
	f1 FLOAT NOT NULL, 
	roc_auc FLOAT NOT NULL, 
	pr_auc FLOAT NOT NULL, 
	pr_auc_baseline FLOAT NOT NULL, 
	confusion_matrix JSON NOT NULL, 
	curves JSON NOT NULL, 
	extra JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(model_version_id) REFERENCES model_versions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_model_metrics_model_version_id ON model_metrics (model_version_id);

-- ---------------------------------------------------------------- users
CREATE TABLE IF NOT EXISTS users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	username VARCHAR(64) NOT NULL, 
	email VARCHAR(160) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	hashed_password VARCHAR(255) NOT NULL, 
	role_id INTEGER NOT NULL, 
	is_active BOOL NOT NULL, 
	manager_id INTEGER, 
	last_login DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	FOREIGN KEY(role_id) REFERENCES roles (id), 
	FOREIGN KEY(manager_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_users_created_at ON users (created_at);
CREATE UNIQUE INDEX ix_users_username ON users (username);

-- ---------------------------------------------------------------- audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER, 
	username VARCHAR(64) NOT NULL, 
	action VARCHAR(64) NOT NULL, 
	entity_type VARCHAR(48) NOT NULL, 
	entity_id VARCHAR(64) NOT NULL, 
	detail JSON NOT NULL, 
	ip_address VARCHAR(64) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_audit_logs_entity_id ON audit_logs (entity_id);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);

-- ---------------------------------------------------------------- business_rules
CREATE TABLE IF NOT EXISTS business_rules (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	`key` VARCHAR(64) NOT NULL, 
	value JSON NOT NULL, 
	description VARCHAR(255) NOT NULL, 
	updated_by INTEGER, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(updated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE UNIQUE INDEX ix_business_rules_key ON business_rules (`key`);

-- ---------------------------------------------------------------- customers
CREATE TABLE IF NOT EXISTS customers (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id VARCHAR(24) NOT NULL, 
	phone_number VARCHAR(32),
	phone_masked VARCHAR(16) NOT NULL, 
	phone_lookup_hash VARCHAR(64) NOT NULL,
	account_length INTEGER NOT NULL, 
	area_code INTEGER NOT NULL, 
	international_plan INTEGER NOT NULL, 
	voice_mail_plan INTEGER NOT NULL, 
	vmail_message INTEGER NOT NULL, 
	day_mins FLOAT NOT NULL, 
	day_calls INTEGER NOT NULL, 
	day_charge FLOAT NOT NULL, 
	eve_mins FLOAT NOT NULL, 
	eve_calls INTEGER NOT NULL, 
	eve_charge FLOAT NOT NULL, 
	night_mins FLOAT NOT NULL, 
	night_calls INTEGER NOT NULL, 
	night_charge FLOAT NOT NULL, 
	intl_mins FLOAT NOT NULL, 
	intl_calls INTEGER NOT NULL, 
	intl_charge FLOAT NOT NULL, 
	custserv_calls INTEGER NOT NULL, 
	total_mins FLOAT NOT NULL, 
	total_calls INTEGER NOT NULL, 
	total_charge FLOAT NOT NULL, 
	avg_mins_per_call FLOAT NOT NULL, 
	intl_usage_ratio FLOAT NOT NULL, 
	service_call_ratio FLOAT NOT NULL, 
	churn INTEGER NOT NULL, 
	segment VARCHAR(64) NOT NULL, 
	assigned_to INTEGER, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(assigned_to) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_customers_assigned_to ON customers (assigned_to);
CREATE INDEX ix_customers_segment_area ON customers (segment, area_code);
CREATE UNIQUE INDEX ix_customers_customer_id ON customers (customer_id);
CREATE UNIQUE INDEX ix_customers_phone_number ON customers (phone_number);
CREATE UNIQUE INDEX ix_customers_phone_lookup_hash ON customers (phone_lookup_hash);
CREATE INDEX ix_customers_segment ON customers (segment);
CREATE INDEX ix_customers_created_at ON customers (created_at);
CREATE INDEX ix_customers_total_charge ON customers (total_charge);

-- ---------------------------------------------------------------- data_uploads
CREATE TABLE IF NOT EXISTS data_uploads (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	filename VARCHAR(255) NOT NULL, 
	uploaded_by INTEGER, 
	rows_uploaded INTEGER NOT NULL, 
	valid_rows INTEGER NOT NULL, 
	invalid_rows INTEGER NOT NULL, 
	duplicates INTEGER NOT NULL, 
	predicted_upsell INTEGER NOT NULL, 
	predicted_non_upsell INTEGER NOT NULL, 
	high_opportunities INTEGER NOT NULL, 
	medium_opportunities INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	result_file VARCHAR(255) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(uploaded_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_data_uploads_created_at ON data_uploads (created_at);

-- ---------------------------------------------------------------- reports
CREATE TABLE IF NOT EXISTS reports (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	title VARCHAR(160) NOT NULL, 
	report_type VARCHAR(48) NOT NULL, 
	period_start DATE, 
	period_end DATE, 
	payload JSON NOT NULL, 
	generated_by INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(generated_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_reports_created_at ON reports (created_at);

-- ---------------------------------------------------------------- contact_state
CREATE TABLE IF NOT EXISTS contact_state (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id VARCHAR(24) NOT NULL, 
	last_contact_date DATETIME, 
	contact_count INTEGER NOT NULL, 
	last_contact_result VARCHAR(48) NOT NULL, 
	next_allowed_contact_date DATETIME, 
	outreach_status VARCHAR(32) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE UNIQUE INDEX ix_contact_state_customer_id ON contact_state (customer_id);
CREATE INDEX ix_contact_state_next_allowed_contact_date ON contact_state (next_allowed_contact_date);
CREATE INDEX ix_contact_state_outreach_status ON contact_state (outreach_status);

-- ---------------------------------------------------------------- customer_predictions
CREATE TABLE IF NOT EXISTS customer_predictions (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id VARCHAR(24) NOT NULL, 
	model_version VARCHAR(32) NOT NULL, 
	upsell_probability FLOAT NOT NULL, 
	prediction_label VARCHAR(24) NOT NULL, 
	confidence VARCHAR(16) NOT NULL, 
	rule_upsell_score INTEGER NOT NULL, 
	rule_upsell_category VARCHAR(16) NOT NULL, 
	opportunity_score FLOAT NOT NULL, 
	priority VARCHAR(16) NOT NULL, 
	score_components JSON NOT NULL, 
	churn_probability FLOAT NOT NULL, 
	retention_status VARCHAR(24) NOT NULL, 
	retention_reasons JSON NOT NULL, 
	top_factors JSON NOT NULL, 
	recommended_offer VARCHAR(120) NOT NULL, 
	recommended_action VARCHAR(160) NOT NULL, 
	recommendation_reason TEXT NOT NULL, 
	is_current BOOL NOT NULL, 
	created_by INTEGER, 
	source VARCHAR(24) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE, 
	FOREIGN KEY(created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_pred_customer_current ON customer_predictions (customer_id, is_current);
CREATE INDEX ix_customer_predictions_priority ON customer_predictions (priority);
CREATE INDEX ix_pred_priority_prob ON customer_predictions (priority, upsell_probability);
CREATE INDEX ix_pred_current_opp ON customer_predictions (is_current, opportunity_score);
CREATE INDEX ix_customer_predictions_opportunity_score ON customer_predictions (opportunity_score);
CREATE INDEX ix_customer_predictions_customer_id ON customer_predictions (customer_id);
CREATE INDEX ix_customer_predictions_model_version ON customer_predictions (model_version);
CREATE INDEX ix_pred_current_priority ON customer_predictions (is_current, priority);
CREATE INDEX ix_customer_predictions_created_at ON customer_predictions (created_at);

CREATE INDEX ix_customer_predictions_retention_status ON customer_predictions (retention_status);
CREATE INDEX ix_customer_predictions_upsell_probability ON customer_predictions (upsell_probability);

-- ---------------------------------------------------------------- data_quality_reports
CREATE TABLE IF NOT EXISTS data_quality_reports (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	upload_id INTEGER, 
	source VARCHAR(64) NOT NULL, 
	total_records INTEGER NOT NULL, 
	valid_records INTEGER NOT NULL, 
	duplicate_records INTEGER NOT NULL, 
	missing_values INTEGER NOT NULL, 
	invalid_values INTEGER NOT NULL, 
	quality_score FLOAT NOT NULL, 
	details JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(upload_id) REFERENCES data_uploads (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_data_quality_reports_created_at ON data_quality_reports (created_at);

-- ---------------------------------------------------------------- followups
CREATE TABLE IF NOT EXISTS followups (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id VARCHAR(24) NOT NULL, 
	employee_id INTEGER, 
	due_date DATE NOT NULL, 
	reason VARCHAR(255) NOT NULL, 
	completed BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE, 
	FOREIGN KEY(employee_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_followups_customer_id ON followups (customer_id);
CREATE INDEX ix_followups_due_date ON followups (due_date);
CREATE INDEX ix_followups_completed ON followups (completed);

-- ---------------------------------------------------------------- outreach_records
CREATE TABLE IF NOT EXISTS outreach_records (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	customer_id VARCHAR(24) NOT NULL, 
	employee_id INTEGER, 
	status VARCHAR(32) NOT NULL, 
	outcome VARCHAR(48) NOT NULL, 
	channel VARCHAR(24) NOT NULL, 
	offer_presented VARCHAR(120) NOT NULL, 
	notes TEXT NOT NULL, 
	contacted_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (customer_id) ON DELETE CASCADE, 
	FOREIGN KEY(employee_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_outreach_records_created_at ON outreach_records (created_at);
CREATE INDEX ix_outreach_records_contacted_at ON outreach_records (contacted_at);
CREATE INDEX ix_outreach_records_customer_id ON outreach_records (customer_id);
CREATE INDEX ix_outreach_status_created ON outreach_records (status, created_at);
CREATE INDEX ix_outreach_records_status ON outreach_records (status);
CREATE INDEX ix_outreach_records_employee_id ON outreach_records (employee_id);

SET FOREIGN_KEY_CHECKS = 1;
