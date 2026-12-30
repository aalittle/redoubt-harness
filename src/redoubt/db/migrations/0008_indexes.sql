-- For what the harness looks up on every page or question, in tables that only grow.

-- What one change or import wrote, and what was written to one row.
create index on write_log (proposal_id);
create index on write_log (import_batch);
create index on write_log (target_table, target_id);

-- What waits for a decision, what was decided lately, and every change of one kind.
create index on proposal (created_at) where status = 'pending';
create index on proposal (kind);
create index on approval (decided_at);

-- The open session of a member, and the tokens to revoke when it ends. A member's come first, so
-- that ending all of theirs finds them too.
create index on session (membership_id, surface) where ended_at is null;
create index on capability_token (membership_id, session_id) where revoked_at is null;
