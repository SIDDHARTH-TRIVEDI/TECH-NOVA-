-- All tables of SENTINEL CORE (the same as Alembic revision 0005), in an order in which every reference already exists.

CREATE TABLE campaigns (
  id CHAR(32) NOT NULL,
  name VARCHAR(120) NOT NULL,
  description TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (name)
);

CREATE TABLE chain_contracts (
  id CHAR(32) NOT NULL,
  name VARCHAR(40) NOT NULL,
  version VARCHAR(10) NOT NULL,
  network VARCHAR(66) NOT NULL,
  deployer VARCHAR(42) NOT NULL,
  address VARCHAR(42) NOT NULL,
  tx VARCHAR(66) NOT NULL,
  block BIGINT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (name, network, deployer)
);

CREATE TABLE datasets (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  name VARCHAR(200) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  label VARCHAR(20) NOT NULL,
  status VARCHAR(20) NOT NULL,
  scenario VARCHAR(30),
  seed INTEGER,
  options JSON NOT NULL,
  source JSON,
  report JSON,
  quality JSON,
  created_by_id CHAR(32) NOT NULL,
  created_by VARCHAR(100) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT kind_allowed CHECK (kind in ('generated', 'scenario', 'evidence', 'import', 'feed')),
  CONSTRAINT label_allowed CHECK (label in ('SYNTHETIC', 'PUBLIC_DATASET', 'LIVE_FEED')),
  CONSTRAINT status_allowed CHECK (status in ('building', 'ready')),
  UNIQUE (number)
);

CREATE TABLE dev_ledger_blocks (
  number INTEGER NOT NULL,
  record_key VARCHAR(64) NOT NULL,
  sha256 VARCHAR(64) NOT NULL,
  recorded_at INTEGER NOT NULL,
  previous_hash VARCHAR(64) NOT NULL,
  block_hash VARCHAR(64) NOT NULL,
  signature VARCHAR(128) NOT NULL,
  PRIMARY KEY (number),
  UNIQUE (record_key)
);

CREATE TABLE indicators (
  id CHAR(32) NOT NULL,
  type VARCHAR(10) NOT NULL,
  value VARCHAR(500) NOT NULL,
  first_seen DATETIME NOT NULL,
  last_seen DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (type, value),
  CONSTRAINT type_allowed CHECK (type in ('domain', 'url', 'ip', 'hash', 'email', 'upi'))
);
CREATE INDEX ix_indicators_value ON indicators (value);

CREATE TABLE known_vulnerabilities (
  cve VARCHAR(30) NOT NULL,
  vendor VARCHAR(200) NOT NULL,
  product VARCHAR(200) NOT NULL,
  name VARCHAR(400) NOT NULL,
  description TEXT NOT NULL,
  action TEXT NOT NULL,
  notes TEXT NOT NULL,
  date_added DATE NOT NULL,
  due_date DATE,
  ransomware BOOLEAN NOT NULL,
  PRIMARY KEY (cve)
);
CREATE INDEX ix_known_vulnerabilities_date_added ON known_vulnerabilities (date_added);

CREATE TABLE roles (
  "key" VARCHAR(20) NOT NULL,
  label TEXT NOT NULL,
  description TEXT NOT NULL,
  permissions JSON NOT NULL,
  PRIMARY KEY ("key")
);

CREATE TABLE system_settings (
  "key" VARCHAR(50) NOT NULL,
  value JSON NOT NULL,
  updated_at DATETIME NOT NULL,
  PRIMARY KEY ("key")
);

CREATE TABLE organizations (
  id CHAR(32) NOT NULL,
  name VARCHAR(120) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  state VARCHAR(60) NOT NULL,
  city VARCHAR(60) NOT NULL,
  contact_email VARCHAR(160) NOT NULL,
  active BOOLEAN NOT NULL,
  is_demo BOOLEAN NOT NULL,
  profile JSON,
  dataset_id CHAR(32),
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (name),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id)
);
CREATE INDEX ix_organizations_dataset_id ON organizations (dataset_id);

CREATE TABLE users (
  id CHAR(32) NOT NULL,
  email VARCHAR(160) NOT NULL,
  full_name VARCHAR(100) NOT NULL,
  title VARCHAR(100) NOT NULL,
  role VARCHAR(20) NOT NULL,
  org_id CHAR(32) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  google_sub VARCHAR(255),
  active BOOLEAN NOT NULL,
  is_demo BOOLEAN NOT NULL,
  must_change_password BOOLEAN NOT NULL,
  onboarded BOOLEAN NOT NULL,
  session_version INTEGER NOT NULL,
  public_key VARCHAR(64) NOT NULL,
  signing_key BLOB NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (email),
  FOREIGN KEY(role) REFERENCES roles ("key"),
  FOREIGN KEY(org_id) REFERENCES organizations (id)
);
CREATE UNIQUE INDEX ix_users_google_sub ON users (google_sub);
CREATE INDEX ix_users_org_id ON users (org_id);
CREATE INDEX ix_users_role ON users (role);

CREATE TABLE alerts (
  id CHAR(32) NOT NULL,
  "key" VARCHAR(200) NOT NULL,
  rule VARCHAR(40) NOT NULL,
  title VARCHAR(200) NOT NULL,
  observations JSON NOT NULL,
  org_ids JSON NOT NULL,
  incident_ids JSON NOT NULL,
  confidence VARCHAR(10) NOT NULL,
  confidence_basis TEXT NOT NULL,
  recommendations JSON NOT NULL,
  status VARCHAR(15) NOT NULL,
  acknowledged_by_id CHAR(32),
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE ("key"),
  FOREIGN KEY(acknowledged_by_id) REFERENCES users (id)
);
CREATE INDEX ix_alerts_acknowledged_by_id ON alerts (acknowledged_by_id);

CREATE TABLE audit_logs (
  id INTEGER NOT NULL,
  user_id CHAR(32),
  user_label VARCHAR(200) NOT NULL,
  org_id CHAR(32),
  action VARCHAR(60) NOT NULL,
  outcome VARCHAR(10) NOT NULL,
  target VARCHAR(120) NOT NULL,
  detail TEXT NOT NULL,
  ip VARCHAR(45) NOT NULL,
  created_at DATETIME NOT NULL,
  previous_hash VARCHAR(64) NOT NULL,
  entry_hash VARCHAR(64) NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(org_id) REFERENCES organizations (id)
);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_org_id ON audit_logs (org_id);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);

CREATE TABLE chain_transactions (
  id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  status VARCHAR(10) NOT NULL,
  label VARCHAR(120) NOT NULL,
  link VARCHAR(200) NOT NULL,
  user_id CHAR(32) NOT NULL,
  sender VARCHAR(42) NOT NULL,
  contract_name VARCHAR(40) NOT NULL,
  contract VARCHAR(42) NOT NULL,
  method VARCHAR(40) NOT NULL,
  data TEXT NOT NULL,
  chain_id BIGINT NOT NULL,
  from_block BIGINT NOT NULL,
  tx_hash VARCHAR(66),
  block BIGINT,
  block_time DATETIME,
  gas_used BIGINT,
  error TEXT,
  created_at DATETIME NOT NULL,
  submitted_at DATETIME,
  finished_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT kind_allowed CHECK (kind in ('evidence', 'custody', 'incident', 'intel', 'intel_sharing')),
  CONSTRAINT status_allowed CHECK (status in ('prepared', 'submitted', 'confirmed', 'rejected', 'failed')),
  FOREIGN KEY(user_id) REFERENCES users (id),
  UNIQUE (tx_hash)
);
CREATE INDEX ix_chain_transactions_created_at ON chain_transactions (created_at);
CREATE INDEX ix_chain_transactions_status ON chain_transactions (status);
CREATE INDEX ix_chain_transactions_user_id ON chain_transactions (user_id);

CREATE TABLE demo_runs (
  id CHAR(32) NOT NULL,
  test_key VARCHAR(30) NOT NULL,
  status VARCHAR(10) NOT NULL,
  input TEXT NOT NULL,
  expected TEXT NOT NULL,
  actual TEXT NOT NULL,
  duration_ms INTEGER NOT NULL,
  logs JSON NOT NULL,
  user_id CHAR(32) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_demo_runs_test_key ON demo_runs (test_key);
CREATE INDEX ix_demo_runs_user_id ON demo_runs (user_id);

CREATE TABLE incidents (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  title VARCHAR(200) NOT NULL,
  description TEXT NOT NULL,
  category VARCHAR(30) NOT NULL,
  severity VARCHAR(20) NOT NULL,
  status VARCHAR(20) NOT NULL,
  visibility VARCHAR(20) NOT NULL,
  state VARCHAR(60) NOT NULL,
  city VARCHAR(60) NOT NULL,
  lat FLOAT NOT NULL,
  lng FLOAT NOT NULL,
  org_id CHAR(32) NOT NULL,
  reporter_id CHAR(32) NOT NULL,
  assignee_id CHAR(32),
  campaign_id CHAR(32),
  dataset_id CHAR(32),
  origin VARCHAR(20) NOT NULL,
  occurred_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  resolved_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT category_allowed CHECK (category in ('phishing', 'ransomware', 'malware', 'data_breach', 'financial_fraud', 'ddos', 'account_compromise', 'suspicious_login', 'unauthorized_access', 'insider_threat', 'suspicious_network', 'other')),
  CONSTRAINT severity_allowed CHECK (severity in ('low', 'medium', 'high', 'critical')),
  CONSTRAINT status_allowed CHECK (status in ('open', 'investigating', 'contained', 'resolved', 'closed')),
  CONSTRAINT visibility_allowed CHECK (visibility in ('organization', 'investigators', 'shared')),
  CONSTRAINT origin_allowed CHECK (origin in ('demo', 'live', 'simulation', 'test', 'synthetic', 'public', 'feed')),
  UNIQUE (number),
  FOREIGN KEY(org_id) REFERENCES organizations (id),
  FOREIGN KEY(reporter_id) REFERENCES users (id),
  FOREIGN KEY(assignee_id) REFERENCES users (id),
  FOREIGN KEY(campaign_id) REFERENCES campaigns (id),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id)
);
CREATE INDEX ix_incidents_assignee_id ON incidents (assignee_id);
CREATE INDEX ix_incidents_campaign_id ON incidents (campaign_id);
CREATE INDEX ix_incidents_created_at ON incidents (created_at);
CREATE INDEX ix_incidents_dataset_id ON incidents (dataset_id);
CREATE INDEX ix_incidents_filter ON incidents (state, category, severity);
CREATE INDEX ix_incidents_occurred_at ON incidents (occurred_at);
CREATE INDEX ix_incidents_org_id ON incidents (org_id);
CREATE INDEX ix_incidents_origin ON incidents (origin);
CREATE INDEX ix_incidents_reporter_id ON incidents (reporter_id);

CREATE TABLE investigations (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  title VARCHAR(200) NOT NULL,
  summary TEXT NOT NULL,
  status VARCHAR(20) NOT NULL,
  conclusion TEXT NOT NULL,
  lead_id CHAR(32) NOT NULL,
  dataset_id CHAR(32),
  origin VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL,
  closed_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('open', 'active', 'review', 'closed')),
  UNIQUE (number),
  FOREIGN KEY(lead_id) REFERENCES users (id),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id)
);
CREATE INDEX ix_investigations_dataset_id ON investigations (dataset_id);
CREATE INDEX ix_investigations_lead_id ON investigations (lead_id);

CREATE TABLE notifications (
  id INTEGER NOT NULL,
  user_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  body TEXT NOT NULL,
  link VARCHAR(200) NOT NULL,
  read BOOLEAN NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE TABLE test_runs (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  planned JSON NOT NULL,
  results JSON NOT NULL,
  environment JSON NOT NULL,
  user_id CHAR(32) NOT NULL,
  created_at DATETIME NOT NULL,
  finished_at DATETIME,
  PRIMARY KEY (id),
  UNIQUE (number),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_test_runs_user_id ON test_runs (user_id);

CREATE TABLE user_wallets (
  id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  address VARCHAR(42) NOT NULL,
  status VARCHAR(10) NOT NULL,
  roles JSON NOT NULL,
  access_tx VARCHAR(66),
  funding_tx VARCHAR(66),
  decided_by_id CHAR(32),
  decided_at DATETIME,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('pending', 'approved', 'revoked')),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(decided_by_id) REFERENCES users (id)
);
CREATE INDEX ix_user_wallets_decided_by_id ON user_wallets (decided_by_id);
CREATE UNIQUE INDEX uq_user_wallets_address ON user_wallets (address) WHERE status <> 'revoked';
CREATE UNIQUE INDEX uq_user_wallets_user_id ON user_wallets (user_id) WHERE status <> 'revoked';

CREATE TABLE wallet_challenges (
  id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  address VARCHAR(42) NOT NULL,
  message TEXT NOT NULL,
  expires_at DATETIME NOT NULL,
  used_at DATETIME,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_wallet_challenges_user_id ON wallet_challenges (user_id);

CREATE TABLE chain_entries (
  id CHAR(32) NOT NULL,
  transaction_id CHAR(32) NOT NULL,
  position INTEGER NOT NULL,
  kind VARCHAR(20) NOT NULL,
  subject_id CHAR(32) NOT NULL,
  version INTEGER NOT NULL,
  chain_key VARCHAR(64) NOT NULL,
  content_hash VARCHAR(64) NOT NULL,
  snapshot JSON,
  active BOOLEAN NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(transaction_id) REFERENCES chain_transactions (id) ON DELETE CASCADE
);
CREATE INDEX ix_chain_entries_content_hash ON chain_entries (content_hash);
CREATE INDEX ix_chain_entries_subject_id ON chain_entries (subject_id);
CREATE INDEX ix_chain_entries_transaction_id ON chain_entries (transaction_id);
CREATE UNIQUE INDEX uq_chain_entries_active ON chain_entries (kind, subject_id, version) WHERE active;

CREATE TABLE dataset_indicators (
  id CHAR(32) NOT NULL,
  dataset_id CHAR(32) NOT NULL,
  incident_id CHAR(32) NOT NULL,
  indicator_id CHAR(32) NOT NULL,
  category VARCHAR(30) NOT NULL,
  severity VARCHAR(20) NOT NULL,
  confidence INTEGER NOT NULL,
  source VARCHAR(200) NOT NULL,
  explanation TEXT NOT NULL,
  first_seen DATETIME NOT NULL,
  last_seen DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (dataset_id, incident_id, indicator_id),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE,
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(indicator_id) REFERENCES indicators (id) ON DELETE CASCADE
);
CREATE INDEX ix_dataset_indicators_dataset_id ON dataset_indicators (dataset_id);
CREATE INDEX ix_dataset_indicators_incident_id ON dataset_indicators (incident_id);
CREATE INDEX ix_dataset_indicators_indicator_id ON dataset_indicators (indicator_id);

CREATE TABLE dataset_records (
  id CHAR(32) NOT NULL,
  dataset_id CHAR(32) NOT NULL,
  "row" INTEGER NOT NULL,
  data JSON NOT NULL,
  mapped JSON NOT NULL,
  incident_id CHAR(32),
  PRIMARY KEY (id),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE,
  FOREIGN KEY(incident_id) REFERENCES incidents (id)
);
CREATE INDEX ix_dataset_records_dataset_id ON dataset_records (dataset_id);
CREATE INDEX ix_dataset_records_incident_id ON dataset_records (incident_id);

CREATE TABLE emergency_rooms (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  name VARCHAR(200) NOT NULL,
  objective TEXT NOT NULL,
  incident_id CHAR(32) NOT NULL,
  created_by_id CHAR(32) NOT NULL,
  status VARCHAR(10) NOT NULL,
  created_at DATETIME NOT NULL,
  closed_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('active', 'closed')),
  UNIQUE (number),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(created_by_id) REFERENCES users (id)
);
CREATE INDEX ix_emergency_rooms_created_by_id ON emergency_rooms (created_by_id);
CREATE INDEX ix_emergency_rooms_incident_id ON emergency_rooms (incident_id);

CREATE TABLE evidence (
  id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  investigation_id CHAR(32),
  filename VARCHAR(200) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  description TEXT NOT NULL,
  source VARCHAR(200) NOT NULL,
  collected_at DATETIME NOT NULL,
  size BIGINT NOT NULL,
  sha256 VARCHAR(64) NOT NULL,
  uploader_id CHAR(32) NOT NULL,
  custodian_id CHAR(32) NOT NULL,
  status VARCHAR(20) NOT NULL,
  last_verified_at DATETIME,
  ledger_mode VARCHAR(10),
  ledger_tx VARCHAR(66),
  ledger_block BIGINT,
  dataset_id CHAR(32),
  origin VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('unverified', 'verified', 'mismatch')),
  UNIQUE (number),
  FOREIGN KEY(investigation_id) REFERENCES investigations (id),
  FOREIGN KEY(uploader_id) REFERENCES users (id),
  FOREIGN KEY(custodian_id) REFERENCES users (id),
  FOREIGN KEY(dataset_id) REFERENCES datasets (id)
);
CREATE INDEX ix_evidence_custodian_id ON evidence (custodian_id);
CREATE INDEX ix_evidence_dataset_id ON evidence (dataset_id);
CREATE INDEX ix_evidence_investigation_id ON evidence (investigation_id);
CREATE INDEX ix_evidence_sha256 ON evidence (sha256);
CREATE INDEX ix_evidence_uploader_id ON evidence (uploader_id);

CREATE TABLE incident_events (
  id INTEGER NOT NULL,
  incident_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  text TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_incident_events_incident_id ON incident_events (incident_id);
CREATE INDEX ix_incident_events_user_id ON incident_events (user_id);

CREATE TABLE incident_indicators (
  incident_id CHAR(32) NOT NULL,
  indicator_id CHAR(32) NOT NULL,
  added_at DATETIME NOT NULL,
  PRIMARY KEY (incident_id, indicator_id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(indicator_id) REFERENCES indicators (id) ON DELETE CASCADE
);
CREATE INDEX ix_incident_indicators_indicator_id ON incident_indicators (indicator_id);

CREATE TABLE investigation_incidents (
  investigation_id CHAR(32) NOT NULL,
  incident_id CHAR(32) NOT NULL,
  PRIMARY KEY (investigation_id, incident_id),
  FOREIGN KEY(investigation_id) REFERENCES investigations (id) ON DELETE CASCADE,
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE
);
CREATE INDEX ix_investigation_incidents_incident_id ON investigation_incidents (incident_id);

CREATE TABLE investigation_members (
  investigation_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  added_at DATETIME NOT NULL,
  PRIMARY KEY (investigation_id, user_id),
  FOREIGN KEY(investigation_id) REFERENCES investigations (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_investigation_members_user_id ON investigation_members (user_id);

CREATE TABLE investigation_notes (
  id INTEGER NOT NULL,
  investigation_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  text TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(investigation_id) REFERENCES investigations (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_investigation_notes_investigation_id ON investigation_notes (investigation_id);
CREATE INDEX ix_investigation_notes_user_id ON investigation_notes (user_id);

CREATE TABLE response_plans (
  id CHAR(32) NOT NULL,
  incident_id CHAR(32) NOT NULL,
  assessment TEXT NOT NULL,
  teams JSON NOT NULL,
  engine VARCHAR(80) NOT NULL,
  uses_ai BOOLEAN NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (incident_id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE
);

CREATE TABLE response_tasks (
  id CHAR(32) NOT NULL,
  incident_id CHAR(32) NOT NULL,
  phase VARCHAR(20) NOT NULL,
  position INTEGER NOT NULL,
  title VARCHAR(200) NOT NULL,
  detail TEXT NOT NULL,
  status VARCHAR(20) NOT NULL,
  org_id CHAR(32),
  assignee_id CHAR(32),
  completed_by_id CHAR(32),
  completed_at DATETIME,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT phase_allowed CHECK (phase in ('containment', 'evidence', 'notification', 'investigation', 'recovery', 'closure')),
  CONSTRAINT status_allowed CHECK (status in ('pending', 'in_progress', 'done')),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(org_id) REFERENCES organizations (id),
  FOREIGN KEY(assignee_id) REFERENCES users (id),
  FOREIGN KEY(completed_by_id) REFERENCES users (id)
);
CREATE INDEX ix_response_tasks_assignee_id ON response_tasks (assignee_id);
CREATE INDEX ix_response_tasks_completed_by_id ON response_tasks (completed_by_id);
CREATE INDEX ix_response_tasks_incident_id ON response_tasks (incident_id);
CREATE INDEX ix_response_tasks_org_id ON response_tasks (org_id);
CREATE INDEX ix_response_tasks_status ON response_tasks (status);

CREATE TABLE shared_intel (
  id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  summary TEXT NOT NULL,
  category VARCHAR(30) NOT NULL,
  severity VARCHAR(20) NOT NULL,
  tlp VARCHAR(10) NOT NULL,
  scope VARCHAR(10) NOT NULL,
  hide_source BOOLEAN NOT NULL,
  indicators JSON NOT NULL,
  redactions INTEGER NOT NULL,
  org_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  incident_id CHAR(32),
  origin VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL,
  revoked_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT scope_allowed CHECK (scope in ('all', 'selected')),
  CONSTRAINT tlp_allowed CHECK (tlp in ('clear', 'green', 'amber', 'red')),
  FOREIGN KEY(org_id) REFERENCES organizations (id),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE
);
CREATE INDEX ix_shared_intel_incident_id ON shared_intel (incident_id);
CREATE INDEX ix_shared_intel_org_id ON shared_intel (org_id);
CREATE INDEX ix_shared_intel_user_id ON shared_intel (user_id);

CREATE TABLE threat_analyses (
  id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  input_type VARCHAR(20) NOT NULL,
  input_text TEXT NOT NULL,
  engine VARCHAR(80) NOT NULL,
  uses_ai BOOLEAN NOT NULL,
  result JSON NOT NULL,
  incident_id CHAR(32),
  origin VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE
);
CREATE INDEX ix_threat_analyses_created_at ON threat_analyses (created_at);
CREATE INDEX ix_threat_analyses_incident_id ON threat_analyses (incident_id);
CREATE INDEX ix_threat_analyses_user_id ON threat_analyses (user_id);

CREATE TABLE threat_relationships (
  id CHAR(32) NOT NULL,
  a_id CHAR(32) NOT NULL,
  b_id CHAR(32) NOT NULL,
  strength INTEGER NOT NULL,
  reasons JSON NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  UNIQUE (a_id, b_id),
  FOREIGN KEY(a_id) REFERENCES incidents (id) ON DELETE CASCADE,
  FOREIGN KEY(b_id) REFERENCES incidents (id) ON DELETE CASCADE
);
CREATE INDEX ix_threat_relationships_a_id ON threat_relationships (a_id);
CREATE INDEX ix_threat_relationships_b_id ON threat_relationships (b_id);

CREATE TABLE twin_runs (
  id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  controls JSON NOT NULL,
  position INTEGER NOT NULL,
  incident_id CHAR(32),
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(user_id) REFERENCES users (id),
  FOREIGN KEY(incident_id) REFERENCES incidents (id) ON DELETE CASCADE
);
CREATE INDEX ix_twin_runs_incident_id ON twin_runs (incident_id);
CREATE INDEX ix_twin_runs_user_id ON twin_runs (user_id);

CREATE TABLE custody_events (
  id CHAR(32) NOT NULL,
  evidence_id CHAR(32) NOT NULL,
  number INTEGER NOT NULL,
  user_id CHAR(32) NOT NULL,
  user_name VARCHAR(100) NOT NULL,
  user_role VARCHAR(20) NOT NULL,
  org_name VARCHAR(120) NOT NULL,
  action VARCHAR(30) NOT NULL,
  detail TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  previous_hash VARCHAR(64) NOT NULL,
  event_hash VARCHAR(64) NOT NULL,
  public_key VARCHAR(64) NOT NULL,
  signature VARCHAR(128) NOT NULL,
  ledger_mode VARCHAR(10),
  ledger_tx VARCHAR(66),
  ledger_block BIGINT,
  PRIMARY KEY (id),
  UNIQUE (evidence_id, number),
  FOREIGN KEY(evidence_id) REFERENCES evidence (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_custody_events_evidence_id ON custody_events (evidence_id);
CREATE INDEX ix_custody_events_ledger_mode ON custody_events (ledger_mode);
CREATE INDEX ix_custody_events_user_id ON custody_events (user_id);

CREATE TABLE custody_transfers (
  id CHAR(32) NOT NULL,
  evidence_id CHAR(32) NOT NULL,
  from_id CHAR(32) NOT NULL,
  to_id CHAR(32) NOT NULL,
  reason TEXT NOT NULL,
  status VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL,
  decided_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('pending', 'accepted', 'rejected', 'cancelled')),
  FOREIGN KEY(evidence_id) REFERENCES evidence (id) ON DELETE CASCADE,
  FOREIGN KEY(from_id) REFERENCES users (id),
  FOREIGN KEY(to_id) REFERENCES users (id)
);
CREATE INDEX ix_custody_transfers_evidence_id ON custody_transfers (evidence_id);
CREATE INDEX ix_custody_transfers_from_id ON custody_transfers (from_id);
CREATE INDEX ix_custody_transfers_to_id ON custody_transfers (to_id);

CREATE TABLE evidence_verifications (
  id CHAR(32) NOT NULL,
  evidence_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  method VARCHAR(20) NOT NULL,
  submitted_name VARCHAR(200) NOT NULL,
  computed_sha256 VARCHAR(64),
  recorded_sha256 VARCHAR(64) NOT NULL,
  ledger_sha256 VARCHAR(64),
  registry_sha256 VARCHAR(64),
  outcome VARCHAR(20),
  result VARCHAR(20) NOT NULL,
  explanation TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  CONSTRAINT result_allowed CHECK (result in ('pass', 'fail', 'unconfirmed')),
  FOREIGN KEY(evidence_id) REFERENCES evidence (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_evidence_verifications_created_at ON evidence_verifications (created_at);
CREATE INDEX ix_evidence_verifications_evidence_id ON evidence_verifications (evidence_id);
CREATE INDEX ix_evidence_verifications_user_id ON evidence_verifications (user_id);

CREATE TABLE forensic_reports (
  id CHAR(32) NOT NULL,
  investigation_id CHAR(32) NOT NULL,
  evidence_id CHAR(32),
  author_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  methodology TEXT NOT NULL,
  findings TEXT NOT NULL,
  conclusion TEXT NOT NULL,
  status VARCHAR(10) NOT NULL,
  content_hash VARCHAR(64),
  signature VARCHAR(128),
  created_at DATETIME NOT NULL,
  finalized_at DATETIME,
  PRIMARY KEY (id),
  CONSTRAINT status_allowed CHECK (status in ('draft', 'final')),
  FOREIGN KEY(investigation_id) REFERENCES investigations (id) ON DELETE CASCADE,
  FOREIGN KEY(evidence_id) REFERENCES evidence (id),
  FOREIGN KEY(author_id) REFERENCES users (id)
);
CREATE INDEX ix_forensic_reports_author_id ON forensic_reports (author_id);
CREATE INDEX ix_forensic_reports_evidence_id ON forensic_reports (evidence_id);
CREATE INDEX ix_forensic_reports_investigation_id ON forensic_reports (investigation_id);

CREATE TABLE intel_accesses (
  id INTEGER NOT NULL,
  intel_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(intel_id) REFERENCES shared_intel (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_intel_accesses_intel_id ON intel_accesses (intel_id);
CREATE INDEX ix_intel_accesses_user_id ON intel_accesses (user_id);

CREATE TABLE intel_recipients (
  intel_id CHAR(32) NOT NULL,
  org_id CHAR(32) NOT NULL,
  revoked_at DATETIME,
  PRIMARY KEY (intel_id, org_id),
  FOREIGN KEY(intel_id) REFERENCES shared_intel (id) ON DELETE CASCADE,
  FOREIGN KEY(org_id) REFERENCES organizations (id)
);

CREATE TABLE lab_copies (
  id CHAR(32) NOT NULL,
  evidence_id CHAR(32) NOT NULL,
  modification VARCHAR(200) NOT NULL,
  filename VARCHAR(200) NOT NULL,
  size BIGINT NOT NULL,
  sha256 VARCHAR(64) NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(evidence_id) REFERENCES evidence (id) ON DELETE CASCADE
);
CREATE INDEX ix_lab_copies_evidence_id ON lab_copies (evidence_id);

CREATE TABLE room_members (
  room_id CHAR(32) NOT NULL,
  org_id CHAR(32) NOT NULL,
  responsibility VARCHAR(300) NOT NULL,
  PRIMARY KEY (room_id, org_id),
  FOREIGN KEY(room_id) REFERENCES emergency_rooms (id) ON DELETE CASCADE,
  FOREIGN KEY(org_id) REFERENCES organizations (id)
);
CREATE INDEX ix_room_members_org_id ON room_members (org_id);

CREATE TABLE room_updates (
  id INTEGER NOT NULL,
  room_id CHAR(32) NOT NULL,
  user_id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  text TEXT NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (id),
  FOREIGN KEY(room_id) REFERENCES emergency_rooms (id) ON DELETE CASCADE,
  FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_room_updates_room_id ON room_updates (room_id);
CREATE INDEX ix_room_updates_user_id ON room_updates (user_id);
