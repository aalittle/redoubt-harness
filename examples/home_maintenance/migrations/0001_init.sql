-- The house log. The app reads and writes these tables. A model's SQL could reach only the views.
--
-- The text before ADR 0144 also made the schema `ask` and its grants. Redoubt does that now.
-- replaces sha256 4fe5f9a5931d7dd7bdd125f77a6cd301de7c4b3df80aa265d1ebcc798818196c

create table item (                             -- a thing in the house
  id           serial primary key,
  household_id uuid not null references household(id),
  name         text not null unique,
  place        text not null
);

create table job (                              -- work that comes back
  id         serial primary key,
  item_id    int not null references item(id),
  name       text not null,
  every_days int not null check (every_days > 0),
  risk       text not null check (risk in ('danger', 'damage', 'cost', 'comfort'))  -- if it waits
);

create table work (                             -- each time a job was done
  id      serial primary key,
  job_id  int not null references job(id),
  done_on date not null
);

create table noticed (                          -- what somebody saw, in their own words
  id         serial primary key,
  item_id    int not null references item(id),
  noticed_on date not null,
  said       text not null
);

create table reminder (                         -- only an approved proposal adds one
  id        uuid primary key,
  job_id    int not null references job(id),
  remind_on date not null,
  unique (job_id, remind_on)
);

create view ask.jobs with (security_barrier = true) as
  select j.id, i.name as item, i.place, j.name as job, j.every_days, j.risk,
         (select max(done_on) from work w where w.job_id = j.id) as last_done,
         (select max(remind_on) from reminder r where r.job_id = j.id) as remind_on
  from job j join item i on i.id = j.item_id;

create view ask.work with (security_barrier = true) as
  select j.id as job_id, i.name as item, j.name as job, w.done_on
  from work w join job j on j.id = w.job_id join item i on i.id = j.item_id;

create view ask.noticed with (security_barrier = true) as
  select n.id, i.name as item, n.noticed_on, n.said
  from noticed n join item i on i.id = n.item_id;
