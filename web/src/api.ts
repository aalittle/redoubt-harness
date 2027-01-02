// Every request goes through here. The server refuses a change without this session's token.

import type { Names } from "./cells";
import { isTrouble, next, type Trouble } from "./trouble.ts";

export type Member = { id: string; name: string; role: string };
export type Session = { members: Member[]; member: Member | null; csrf: string };
/** A heading in a long list of options, and the options under it. */
export type OptionSection = { label: string; options: string[] };
/** A form that adds one more. */
export type AddingBlock = { label: string; form: string; fields: Field[]; does: string; note: string };
export type Field = {
  name: string;
  label: string;
  help: string;
  options: string[];
  default: string;
  required: boolean;
  example: string; // in an empty field
  sections: OptionSection[];
  /** A line about each option, which then all stand in view. Empty: they are in a list. */
  details: string[];
  /** Shown only while that field holds that value. */
  only_if: [string, string] | null;
};
export type Option = { pick: string; label: string; under: string };
/** One list of a screen's filters, or a field to type in. */
export type Word = {
  name: string;
  options: Option[];
  chosen: string;
  text: string | null; // what was typed in the field. null: it is a list
  example: string;
};
/** What the importer must be told before it can read a file. Nothing has been saved yet. */
export type FileQuestion = {
  title: string;
  intro: string;
  row: [string, string][];
  fields: Field[];
  reads: string[];
  note: string;
  problem: string;
  /** The first rows as they read so far. A part with no heading can't be told yet. */
  first: { heads: [string, string, string]; rows: [string, string, string][] } | null;
  number: number;
  of: number;
  back: number; // the question before it
  saves: boolean; // its button adds the rows
  button: string;
  preview: FilePreview | null; // with the last question, where the pack can tell
  changed: string; // why the press that was to add it added nothing, and it is asked again
};
/** What adding a file would do. Nothing has been saved yet. */
export type FilePreview = {
  title: string;
  lines: string[];
  headings: string[];
  rows: string[][];
  more: number;
  new: boolean;
  seal: string; // goes back with the last button, so that what is added is what was shown
};
/** The folder that the person saves files in, and those in it that are not added yet. */
export type InFolder = {
  path: string;
  exists: boolean;
  endings: string[];
  files: { id: string | null; name: string; problem: string }[]; // no id: it can't be read
  added: number;
  others: number;
  left: number;
};

/** How far the file is that this person is adding, or was last. */
export type AddingNow = {
  state: "idle" | "working" | "done";
  name: string;
  done: number;
  of: number;
  added: FileAdded | null;
  problem: string;
};
/** What came of adding a file. `rows` are the ids of those that are new. */
/** What a file brought. `undo` is the form that takes it out again, or "". */
export type FileAdded = { id: string; title: string; said: string; rows: string[]; lines: string[]; undo: string };
/** Which model on this computer answers, and the others there are. */
export type ModelsShown = {
  chosen: string; // the id of one of them
  problem: string; // why that one can't answer, and what to do, or ""
  models: ModelShown[];
};
/** `get`: the command that downloads it. */
export type ModelShown = { id: string; label: string; lines: string[]; ready: boolean; size: string; get: string };
export type Pack = {
  called: string; // the name of the app
  queue: { title: string } | null;
  forms: { name: string; title: string; fields: Field[] }[];
  /** `questions`: how many there are, that of which file it is among them. */
  importer: { title: string; intro: string; questions: number } | null;
  /** Whether the pack offers a first list of groups. */
  starting: boolean;
  screens: { name: string; title: string }[];
  /** Under Settings. `within`: it has no tab, and this other one has the way to it. */
  setup: { name: string; title: string; within: string | null }[];
  teaches: string[]; // the names of the forms that add a rule
  /** Where each of `screens` belongs. With none, each is a place of its own. `parts` are words of a
   * `pick`, between dots, when a place has only part of a screen. */
  tabs: { place: "items" | "back" | "plan"; screen: string; title: string; parts: string[] }[];
  /** The page of sentences, and which of the screens come with it. */
  letter: { name: string } | null;
  to_do: string | null; // what Review shows beside the queue
  wording: Wording;
  /** What the columns of an answer are called, by their name in the query. */
  purpose: Purpose | null; // null: the app doesn't say
  columns: Names;
  /** The agent for questions that take several looks. */
  inquirer: { title: string } | null;
  /** Why the model on this computer can't be asked, or null. */
  no_model: string | null;
  /** What to do about that. */
  model_fix: string;
  /** Why there is nothing to import or ask about, or null when an app offers screens. */
  no_app: string | null;
  /** Whether the app adds anything to the chat. */
  chat: boolean;
};
/** What waits for a person, all of it. `count` is null when a part can't be told. */
/** `last`: who settled the last of it, once the count is 0. */
export type Needs = { count: number | null; said: string[]; last: { at: string; by: string } | null };
/** What the pack calls things. The page itself has no words for what the data is about. */
export type Wording = { example: string; ask: string; examples: string[]; item: string; group: string; choice: string; guarded: string; taught: string };
/** What the app says it answers, by what the answers rest on, and what it won't. */
export type Purpose = {
  description: string;
  answers: { title: string; rests_on: string; without: string; examples: string[] }[];
  limits: { question: string; why: string; instead: string }[];
};
/** `question` is set when the row has rows of its own to open, and `pick` when there is a closer look. */
export type ListedRow = {
  label: string;
  size: number;
  value: string;
  high: number | null;
  question: string | null;
  details: string[];
  pick: string | null;
};
/** Words in a sentence that were worked out. Pressing them opens a closer look, or the rows. */
export type Said = { said: (string | Fact)[]; start: string; title: boolean; ways: Way[] };
export type Suggested = { id: string; label: string; about: Said; action: string; opens: string; owner: boolean };
export type Fact = { text: string; question: string; pick: string | null; rows: boolean; opens: Opens | null };
/** A pack's screen: what its fixed questions came to. `size` only sets how long a bar is. */
export type Block =
  | { type: "figure"; label: string; value: string; question: string; note: string }
  | { type: "listing"; label: string; rows: ListedRow[]; question: string; note: string }
  | {
      type: "past";
      label: string;
      steps: {
        label: string;
        short: string;
        size: number;
        value: string;
        over: string; // rounded, for over the column
        above: number; // drawn on top, and not in `size`
        above_value: string;
        unfinished: boolean;
        opens: Opens | null; // the page of it
        under: number; // a column of its own under zero
        under_value: string;
        line: number | null; // drawn across the column
        line_value: string;
        line_over: string; // rounded, for on the line
      }[];
      above: string; // what that is
      question: string;
      note: string;
      columns: string; // what a column is, where there is more to tell apart
      under: string;
      line: string;
    }
  | {
      type: "bars";
      label: string;
      bars: { label: string; value: string; parts: { label: string; size: number; value: string; rest: boolean }[] }[];
      question: string;
      note: string;
    }
  | {
      type: "flow";
      label: string;
      whole: string; // what is divided
      size: number;
      value: string;
      branches: { label: string; size: number; value: string; parts: ListedRow[]; rest: boolean }[];
      question: string;
      note: string;
    }
  | {
      type: "notices";
      label: string;
      items: {
        label: string;
        detail: string;
        question: string;
        action: string;
        form: string;
        values: Record<string, string>;
      }[];
      note: string;
    }
  | { type: "paragraph"; said: (string | Fact)[]; start: string; title: boolean; ways: Way[] }
  | { type: "filters"; words: Word[] }
  | ({ type: "adding" } & AddingBlock)
  | ({ type: "grid" } & Grid)
  | { type: "suggestions"; label: string; items: Suggested[]; state: Said; none: string }
  | { type: "inquiry"; label: string; about: Said; pick: string; action: string; here: boolean };
export type GridCell = {
  name: string;
  value: string;
  label: string;
  note: string;
  edits: boolean;
  options: string[]; // empty: free text
  long: boolean;
  example: string;
};
export type GridRow = {
  id: string;
  name: string;
  note: string;
  group: string; // the label of one of `groups`
  cells: GridCell[];
  more: GridCell[]; // what opening it shows
  said: [string, string][];
  line: string;
  kind: string;
  removable: boolean;
  later: boolean;
  forms: string[]; // of `Grid.forms`
  ways: [string, Opens][];
  record: string; // where a query finds it
};
export type GridGroup = { label: string; about: string; note: string; note_later: string; counted: [string, string]; waits: boolean };
/** Rows that a person puts in groups and in order, and edits in place. */
export type Grid = {
  label: string;
  questions: string[]; // that its rows came from
  columns: { name: string; label: string; about: string; means: string; amount: boolean; on_card: boolean }[];
  rows: GridRow[];
  groups: GridGroup[];
  none: string;
  find: string;
  kinds: [string, string][];
  every_kind: string;
  later: [string, string];
  edits: string; // the forms that take each change
  places: string;
  ends: string;
  ends_label: string;
  removes: string;
  removes_label: string;
  adding: { label: string; form: string; fields: Field[]; does: string; note: string } | null;
  also: NonNullable<Grid["adding"]>[]; // what else can be added, which can be no row
  forms: NonNullable<Grid["adding"]>[]; // what an opened row can offer
  together: { form: string; fields: Field[] } | null;
};
export type ScreenQuestion = {
  id: string;
  label: string;
  fields: { name: string; value: string; source: string }[];
  sql: string | null;
  error: string | null;
  opens: Opens | null;
};
/** Another screen that lists the same rows, and what its lists are set to there. */
export type Opens = { screen: string; pick: string };
export type ScreenShown = {
  run_id: string;
  title: string;
  error: string | null;
  view: {
    headline: string;
    title: Said | null; // the headline, with the numbers in it that can be pressed
    summary: string;
    blocks: Block[];
    limits: string[];
    starts: boolean;
    viewer: string; // what stands in place of `summary` for someone who can only look, or ""
  } | null;
  questions: ScreenQuestion[];
};
export type Way = { label: string; form: string; values: Record<string, string> };
type Cause = { said: string; size: number; value: string; guess: boolean; rows: string[] };
/** What the agent looks into, how far it is, and then its answer. */
export type Looked = {
  question: string;
  ways: { pick: string; label: string }[]; // to ask about the same thing, this one among them
  model: boolean;
  working: boolean;
  at: string | null; // when it was asked for. null: it was not, since the server started
  steps: { check: string; found: string; chosen: boolean; guess: boolean }[];
  found: {
    run_id: string;
    headline: string;
    causes: Cause[];
    left: Cause;
    rest: Cause[]; // what `left` is made of
    summary: string;
    sums: [string, string][];
    by_agent: boolean;
    basis: string;
    note: string;
    tried: string | null; // the agent's own run, when it did not finish
    general: string[]; // what the model knows in general, in its own words. The headline is then its own too, unless `records_first`
    missing: string; // what was left out of it
    records_first: boolean; // code wrote the headline, and the records are drawn before `general`
    instead: string; // a better question, where the app has no answer to this one
    drafts: { adding: AddingBlock; point: number | null }[]; // forms filled in from the answer
  } | null;
  stopped: boolean;
  problem: string;
  suggests: string[]; // questions that can follow the answer
  follows: Followed[];
  follow_ups: boolean; // whether the app answers any
  detail: string; // what it calls one row under a reason
  guess: string; // what it says beside a reason that is the model's own
};
/** A question about an analysis. `told` is null while it is being answered, and when it can't be. */
export type Followed = {
  asked: string;
  working: boolean;
  told: { run_id: string; said: string; lines: [string, string][]; read: string; by_agent: boolean } | null;
  stopped: boolean;
  problem: string;
};
export type ScreenRows = {
  run_id: string;
  error: string | null;
  table: { columns: string[]; rows: unknown[][] } | null;
  truncated: boolean;
  total: { column: string; value: string } | null; // what all of them come to, also those not listed
  action: { label: string; form: string; column: string; values: Record<string, string> } | null;
};
type Decided = { kept: number; changed: number; dropped: number; decided: number };
type Scores = {
  started: string;
  machine: string;
  model: string | null;
  scores: { suite: string; measures: string; result: string; goal: string; passed: boolean | null }[];
};
export type AgentShown = {
  inquirer: {
    title: string;
    about: string;
    checks: { name: string; finds: string }[];
    suite: string;
    tests: Scores | null; // null: no model was measured here
  } | null;
  sources: ({ label: string; months: ({ month: string } & Decided)[] } & Decided)[];
  taught: { label: string; detail: string; form: string; values: Record<string, string>; under: string }[];
  limits: { what: string; allowed: string }[];
  tests: {
    latest: Scores | null;
    unread: number;
  };
};
/** What changed since this member last looked. No `since`: they never did. */
export type Since = { since: string | null; items: { label: string; detail: string }[] };
export type Proposal = {
  id: string;
  kind: string;
  payload: Record<string, unknown>;
  summary: [string, string][];
  reason: string;
  by_model: boolean;
  personal: boolean; // the member's own, so they decide it whatever their role
  source: string;
  proposed_by: string;
  affected_rows: number | null;
  expires_at: string;
};
export type QueueItem = {
  id: string;
  group: string;
  label: string;
  detail: string;
  current: string | null;
  suggested: string | null;
  source: string;
  confidence: number | null;
  /** A model suggested it, so a person has to confirm it. */
  guess: boolean;
  /** Nothing written this way was ever decided. */
  unseen: boolean;
};
export type Queue = {
  items: QueueItem[];
  choices: string[];
  sections: OptionSection[];
  first: { group: string; note: string; about: string; held: string; counts: boolean }[];
  /** The answer that a group needs no choice. Its rows go into the form's `rows`, one to a line. */
  aside: { label: string; form: string; values: Record<string, string> } | null;
  undo: string; // the form that takes a decision back, or ""
  mendable: boolean; // a decision can also be changed on another page
};
/** A second change that would go with a choice. All of it is shown before anyone decides. */
export type NextTime = { label: string; lines: [string, string][]; values: Record<string, string> };
/** One short round of asking the local model. `asked` goes back in the next one. */
export type Guesses = { suggested: number; unsure: number; asked: string[]; left: number; failed: string | null };
/** The first list of groups, and how the model is getting on with it. */
export type StartingShown = {
  title: string;
  form: string;
  model: boolean;
  work: { state: "idle" | "working" | "done"; asked: number; of: number; message: string };
  view: {
    list: string;
    intro: string;
    groups: { name: string; holds: string }[];
    notes: string[];
    suggested: boolean;
  } | null;
};
/** The newest signature that was not taken back. */
export type LastSigned = { id: string; at: string; by: string; changes: number };
/** What a form asked for. With `undo`, the form that takes it back, the page may save it at once. */
export type Asked = { proposal: string; said?: string; undo?: string; mendable?: boolean };
export type Outcome = { status: string; message: string; changes: number; proposal?: string | null; change?: string };
export type Answer = {
  inquiry: null;
  run_id: string;
  error: string | null;
  fields: { name: string; value: string; source: string; help: string }[];
  missing: string[];
  sql: string | null;
  table: { columns: string[]; rows: unknown[][] } | null;
  truncated: boolean;
};
export type Run = {
  id: string;
  at: string;
  agent: string;
  surface: string;
  input: string;
  stop_reason: string | null;
  corrections: Record<string, string>;
  kind: "question" | "job" | "screen";
  corrects: string | null;
  opens: string | null; // "purpose", when it asked what the app can do
  missing: string[]; // why the app won't answer it
  instead: string | null; // a question that is answered, where this one is refused
  again: boolean; // its answer can be worked out again from the words alone
};
export type TraceEvent = { type: string; seq: number; ts: string } & Record<string, unknown>;
export type Section = { title: string; events: TraceEvent[] };

/** A request the server refused or could not do, with its status. */
export class Failed extends Error {
  readonly status: number; // 0: no reply at all
  readonly unsure: boolean; // it may have been saved all the same
  readonly trouble: Trouble | null; // what is wrong with the whole page, if that is why
  constructor(message: string, status: number, unsure = false, trouble: Trouble | null = null) {
    super(message);
    this.status = status;
    this.unsure = unsure;
    this.trouble = trouble;
  }
}

/** For the promises strip: something is about to change ("before"), or may have, or the server
 * just failed at something ("after"). Any of these can make its last answer untrue. */
export type News = "before" | "after";
export const listeners = new Set<(news: News) => void>();
const tell = (news: News) => listeners.forEach((listener) => listener(news));
/** Something that ran behind the page has ended, so what the trace says can be read again. */
export const ended = () => tell("after");

/** What is wrong with the whole page, for the banner. Every reply can start or end it. */
let trouble: Trouble | null = null;
/** What is wrong now, for a banner that is new: a watcher hears only of a change. */
export const troubleNow = () => trouble;
export const watchers = new Set<(trouble: Trouble | null) => void>();
const found = (now: Trouble | null) => {
  if (now === trouble) return;
  trouble = now;
  watchers.forEach((watcher) => watcher(now));
};
let read: Date | null = null; // when something was last read
/** When what is on the page was read, for as long as nothing new can be. */
export const readAt = () => read;
/** The person has looked, and everything could be read. */
export const settled = () => found(null);

let csrf = "";

export function setToken(value: string) {
  csrf = value;
}

/** The page at /apps/NAME/ asks about that app. The one at / asks about the first. An address that
 * names an app itself stays as it is. */
export const appOf = (page: string) => /^\/apps\/([a-z0-9_]+)\/?$/.exec(page)?.[1] ?? null;
export function addressOf(path: string, page: string) {
  const app = appOf(page);
  return app && !path.startsWith("/api/apps/") ? path.replace(/^\/api\//, `/api/apps/${app}/`) : path;
}

let page = globalThis.location?.pathname ?? "/"; // not read later: Back changes the address before the page follows
let visit = 0;

/** The page is another app's from here on. What the last one asked for still arrives, and nobody
 * hears of it: whatever waited for a reply would go on in the wrong app. */
export function enter(address: string) {
  if (addressOf("/api/", address) === addressOf("/api/", page)) return;
  page = address;
  visit++;
  open = 0; // what is still on its way is not waited for again
}

const LONGEST = 2000; // milliseconds. A file can take minutes, and nothing is asked after it
let open = 0; // requests that somebody waits for, without those that only look again
/** Done when nothing is on its way. One change can be two requests, and one can wait for another. */
export async function quiet() {
  const end = Date.now() + LONGEST;
  do await new Promise((resolve) => setTimeout(resolve, 10));
  while (open > 0 && Date.now() < end);
}

async function send<T>(path: string, options: RequestInit, saves = false): Promise<T> {
  const mine = visit;
  const late = () => mine !== visit;
  const counts = options.signal ? 0 : 1;
  open += counts;
  try {
    const reply = await asked<T>(path, options, saves, late);
    return late() ? never<T>() : reply;
  } catch (error) {
    if (late()) return never<T>();
    throw error;
  } finally {
    if (!late()) open -= counts;
  }
}
const never = <T>() => new Promise<T>(() => undefined);

async function asked<T>(path: string, options: RequestInit, saves: boolean, late: () => boolean): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(addressOf(path, page), options);
  } catch (error) {
    // One that we gave up on ourselves says nothing about the server.
    if (options.signal?.aborted || late()) throw error;
    // It may have arrived, and only the reply been lost.
    found(next(trouble, saves ? "unsure" : "stopped"));
    throw new Failed("The server did not answer. Is `redoubt web` still running?", 0, saves, saves ? "unsure" : "stopped");
  }
  const body = await reply.json().catch((error: unknown) => {
    // Given up on while it came in. The reply was fine, so this would pass for one.
    if (options.signal?.aborted) throw error;
    return { error: "The server failed. See its terminal." };
  });
  if (late()) return body as T; // which `send` keeps from everybody
  if (reply.ok) {
    read = new Date();
    found(next(trouble, null));
    return body as T;
  }
  const why = isTrouble(body.trouble) ? body.trouble : null;
  if (why) found(next(trouble, why));
  const error = String(body.error ?? "The request failed."); // an app says why in the middle of a sentence
  throw new Failed(error.charAt(0).toUpperCase() + error.slice(1), reply.status, why === "unsure", why);
}

export const get = <T>(path: string) =>
  send<T>(path, {}).catch((error: unknown) => {
    tell("after");
    throw error;
  });

/** For the strip itself: tells it nothing, or a failure would make it ask again for ever. */
export const getQuietly = (path: string, signal: AbortSignal) => send<unknown>(path, { signal });

/** For what changes nothing that the strip shows. */
export const postQuietly = <T>(path: string, body: unknown = {}, saves = false) =>
  send<T>(
    path,
    {
      method: "POST",
      headers: { "content-type": "application/json", "x-csrf-token": csrf },
      body: JSON.stringify(body),
    },
    saves,
  );

/** `saves` is false for a post that keeps nothing, so losing its reply leaves nothing unknown. */
export function post<T>(path: string, body: unknown = {}, saves = true) {
  tell("before"); // while a question runs, nobody knows how it will be answered
  return postQuietly<T>(path, body, saves).finally(() => tell("after")); // a refused one is news as well
}
