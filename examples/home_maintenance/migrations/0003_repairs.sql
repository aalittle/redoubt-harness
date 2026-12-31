-- Work that is done once, such as a cracked window. A person may not know the day or the cost.
--
-- The read schema was `ask` before ADR 0170.
-- replaces sha256 05729431ab5a87db270f7dd941c79f2ec09cf380dc58b2316dd23cf99706d2dd

create table repair (
  id             serial primary key,
  item_id        int not null references item(id),
  name           text not null,                       -- what is wrong, in a few words
  details        text not null default '',
  noticed_on     date,                                -- null: nobody knows
  estimate_cents int check (estimate_cents >= 0),     -- null: nobody said
  fixed          boolean not null default false,
  fixed_on       date check (fixed or fixed_on is null),
  cost_cents     int check (cost_cents >= 0 and (fixed or cost_cents is null))
);

-- A reminder is for work that comes back or for a repair, never for both.
alter table reminder alter column job_id drop not null;
alter table reminder add column repair_id int references repair(id);
alter table reminder add constraint reminder_is_for_one check (num_nonnulls(job_id, repair_id) = 1);
alter table reminder add unique (repair_id, remind_on);

create view home.repairs with (security_barrier = true) as
  select r.id, i.name as item, r.name as repair, r.details, r.noticed_on,
         (r.estimate_cents / 100.0)::numeric(12,2) as estimate, r.fixed, r.fixed_on,
         (r.cost_cents / 100.0)::numeric(12,2) as cost,
         (select max(remind_on) from reminder m where m.repair_id = r.id) as remind_on
  from repair r join item i on i.id = r.item_id;
