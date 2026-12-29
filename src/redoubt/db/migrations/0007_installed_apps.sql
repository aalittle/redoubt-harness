-- Which apps have a place in this database, so that the audit can tell an app that is no longer
-- installed from a schema that nobody knows (ADR 0146). Written by whoever runs the migrations.
create table installed_app (
  name        text primary key,          -- the pack's name
  read_role   text not null unique,
  read_schema text not null unique,
  added_at    timestamptz not null default now()
);
revoke all on installed_app from redoubt_app;
