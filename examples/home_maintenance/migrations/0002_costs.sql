-- What work cost, and which reminders are settled because the work was done after them.
--
-- The read schema was `ask` before ADR 0170.
-- replaces sha256 24863ae93e458e211e670e86ce884dc85da6815d4017f427ee8e368964e2a87d

alter table work add column cost_cents int check (cost_cents >= 0);  -- null: nobody said
alter table work add column recorded_at timestamptz not null default now();
alter table reminder add column made_at timestamptz not null default now();

create or replace view home.work with (security_barrier = true) as
  select j.id as job_id, i.name as item, j.name as job, w.done_on,
         (w.cost_cents / 100.0)::numeric(12,2) as cost
  from work w join job j on j.id = w.job_id join item i on i.id = j.item_id;

create or replace view home.jobs with (security_barrier = true) as
  select j.id, i.name as item, i.place, j.name as job, j.every_days, j.risk, newest.done_on as last_done,
         (select max(remind_on) from reminder r
          where r.job_id = j.id and r.made_at >= coalesce(newest.recorded_at, r.made_at)) as remind_on
  from job j join item i on i.id = j.item_id
  left join lateral (
    select done_on, recorded_at from work w where w.job_id = j.id
    order by done_on desc, recorded_at desc limit 1
  ) newest on true;
