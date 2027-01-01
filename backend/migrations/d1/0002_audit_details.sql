-- More detail for every audit entry. The new columns stay empty for older entries, whose hashes remain valid.
ALTER TABLE audit_logs ADD COLUMN module VARCHAR(20);
ALTER TABLE audit_logs ADD COLUMN entity_type VARCHAR(40);
ALTER TABLE audit_logs ADD COLUMN entity_id VARCHAR(64);
ALTER TABLE audit_logs ADD COLUMN changes JSON;
ALTER TABLE audit_logs ADD COLUMN request_id VARCHAR(36);
ALTER TABLE audit_logs ADD COLUMN tx_hash VARCHAR(66);
CREATE INDEX ix_audit_logs_entity_id ON audit_logs (entity_id);

-- The application only ever adds entries. These triggers stop anything else from changing them by accident. Somebody with
-- full control of the database can remove a trigger, which is why every entry also contains the hash of the one before it.
CREATE TRIGGER audit_logs_no_update BEFORE UPDATE ON audit_logs
BEGIN
  SELECT RAISE(ABORT, 'Entries of the audit log cannot be changed');
END;
CREATE TRIGGER audit_logs_no_delete BEFORE DELETE ON audit_logs
BEGIN
  SELECT RAISE(ABORT, 'Entries of the audit log cannot be deleted');
END;
