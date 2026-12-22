# ADR 0004: Append-only history for audit logs and issue updates
Status: accepted. `audit_logs` rejects UPDATE, DELETE and TRUNCATE; `issue_updates` rejects UPDATE. Issue status is the newest
update, so history cannot be rewritten. Corrections are new rows. Enforced by database triggers and covered by tests.
