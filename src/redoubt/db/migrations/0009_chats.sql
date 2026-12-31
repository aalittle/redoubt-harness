-- What members said in the chat, and what came back. See ADR 0162. Private like a member's notes, and
-- kept until that member deletes it.
create table chat (
  id            uuid primary key,
  membership_id uuid not null references membership(id),
  app           text not null,                       -- the app it was about
  started_at    timestamptz not null default now(),
  unique (id, membership_id)                         -- so that a turn is of the member whose chat it is
);
create index on chat (membership_id, app);

create table chat_turn (                             -- one question, once its answer has ended
  id            bigint generated always as identity primary key,
  chat_id       uuid not null,
  membership_id uuid not null references membership(id),
  at            timestamptz not null,
  asked         text not null,
  came          jsonb not null,                      -- the steps with their rows, the answer, and what the model is told of it
  foreign key (chat_id, membership_id) references chat(id, membership_id) on delete cascade
);
create index on chat_turn (chat_id, id);

-- Owners are not exempt. With no member set there are no rows, as for memory_entry.
alter table chat enable row level security;
alter table chat force row level security;
create policy own_chats on chat
  using (membership_id = nullif(current_setting('app.membership_id', true), '')::uuid);
alter table chat_turn enable row level security;
alter table chat_turn force row level security;
create policy own_chat_turns on chat_turn
  using (membership_id = nullif(current_setting('app.membership_id', true), '')::uuid);

-- What was said is not rewritten. It is there, or it is deleted.
revoke update on chat, chat_turn from redoubt_app;
