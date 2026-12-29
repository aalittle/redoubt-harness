-- The garden app's tables and views. They have what the harness's tests need of an app: a table that
-- points at the harness's own, a sequence, a hidden row, a column no view shows, and a plain view.

create table bed (
  id           uuid primary key default gen_random_uuid(),
  household_id uuid not null references household(id),
  name         text not null,
  kind         text not null
);

create table crop (
  id   serial primary key,
  name text not null unique,
  hint text                                     -- a word in a note that means this crop
);

create table harvest (
  id            uuid primary key default gen_random_uuid(),
  bed_id        uuid not null references bed(id),
  grams         bigint not null,               -- less than nothing: thrown away
  raw_note      text not null,                 -- as written; no view shows it
  note          text not null,
  crop_id       int references crop(id),
  import_batch  uuid not null references import_batch(id),
  superseded_by uuid references harvest(id)    -- weighed again; the views leave the first one out
);

create table crop_guess (                       -- one for each harvest, so a no is remembered
  harvest_id uuid primary key references harvest(id),
  crop_id    int not null references crop(id),
  source     text not null,
  status     text not null default 'pending'
);

create view ask.harvests with (security_barrier = true) as
  select h.id, (h.grams / 100.0)::numeric(12,2) as amount, h.note, c.name as crop, b.name as bed
  from harvest h join bed b on b.id = h.bed_id left join crop c on c.id = h.crop_id
  where h.superseded_by is null;

create view ask.crops with (security_barrier = true) as select id, name from crop;

create view ask.beds with (security_barrier = true) as select id, name, kind from bed;
