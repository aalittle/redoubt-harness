-- What a person decides about work: how soon it matters, its place in the list, the day to have it
-- done by, and who does it. Null everywhere means that nobody has said, so what is in the log stays
-- as it is.
--
-- The read schema was `ask` before ADR 0170.
-- replaces sha256 37c3de3afe3ebe2c80ad47e86cd65ab0a8290ebcb26668462d00cd21f4fca93e

alter table repair add column priority text check (priority in ('now', 'soon', 'minor'));
alter table repair add column rank numeric;                    -- its place. A lower one stands higher
alter table repair add column who text check (who in ('us', 'hired'));
alter table repair add column do_by date;                      -- the last day of the span it is for
alter table repair add column do_by_span text check (do_by_span in ('month', 'season', 'year'));
alter table repair add constraint repair_day_has_a_span check ((do_by is null) = (do_by_span is null));

alter table job add column details text not null default '';
alter table job add column priority text check (priority in ('now', 'soon', 'minor'));
alter table job add column rank numeric;
alter table job add column who text check (who in ('us', 'hired'));

-- Work that nobody has put in a place keeps the order it was added in, and stands after 1000000:
-- repairs, then jobs.
create or replace view home.repairs with (security_barrier = true) as
  select r.id, i.name as item, r.name as repair, r.details, r.noticed_on,
         (r.estimate_cents / 100.0)::numeric(12,2) as estimate, r.fixed, r.fixed_on,
         (r.cost_cents / 100.0)::numeric(12,2) as cost,
         (select max(remind_on) from reminder m where m.repair_id = r.id) as remind_on,
         r.priority, coalesce(r.rank, 1000000 + r.id) as rank, r.who, r.do_by, r.do_by_span
  from repair r join item i on i.id = r.item_id;

create or replace view home.jobs with (security_barrier = true) as
  select j.id, i.name as item, i.place, j.name as job, j.every_days, j.risk, newest.done_on as last_done,
         (select max(remind_on) from reminder r
          where r.job_id = j.id and r.made_at >= coalesce(newest.recorded_at, r.made_at)) as remind_on,
         j.details, j.priority, coalesce(j.rank, 2000000 + j.id) as rank, j.who
  from job j join item i on i.id = j.item_id
  left join lateral (
    select done_on, recorded_at from work w where w.job_id = j.id
    order by done_on desc, recorded_at desc limit 1
  ) newest on true;

create or replace view home.work with (security_barrier = true) as
  select j.id as job_id, i.name as item, j.name as job, w.done_on,
         (w.cost_cents / 100.0)::numeric(12,2) as cost, w.id
  from work w join job j on j.id = w.job_id join item i on i.id = j.item_id;
