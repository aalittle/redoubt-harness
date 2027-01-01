// Every request goes through here. The server refuses a change without this session's token.

import type { Names } from "./cells";
import { isTrouble, next, type Trouble } from "./trouble.ts";

export type Member = { id: string; name: string; role: string };
export type Session = { members: Member[]; member: Member | null; csrf: string };
/** A heading in a long list of options, and the options under it. */
export type OptionSection = { label: string; options: string[] };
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
/** One list of a sentence or of a screen's filters. */
export type Word = {
  name: string;
  before: string;
  options: Option[];
  chosen: string;
  /** One step back and one step on from what is chosen. */
  earlier: Option | null;
  later: Option | null;
  /** `pick` is the option that opens two date fields. What they hold is sent as `first_last`. */
  days: { pick: string; first: string; last: string } | null;
  switch: boolean; // its few options stand beside each other
  more: boolean; // few people need it, so it is behind a button until it is set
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
   * `pick`, between dots, when a place has only some steps of a screen. */
  tabs: { place: "items" | "back" | "plan"; screen: string; title: string; parts: string[] }[];
  /** The page of sentences, and which of the screens come with it. */
  letter: { name: string } | null;
  /** The screen with a question to change word by word. */
  asking: string | null;
  to_do: string | null; // what To do shows beside the queue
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
export type Point = { label: string; size: number; value: string; unfinished: boolean };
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
/** An amount, the one it is set beside, and the difference. `size` is the difference as a number. */
export type Pair = { label: string; now: string; usual: string; gap: string; size: number; question: string | null; part: number };
/** Words in a sentence that were worked out. Pressing them opens a closer look, or the rows. */
export type Said = { said: (string | Fact)[]; start: string; title: boolean; ways: Way[] };
export type Suggested = { id: string; label: string; about: Said; action: string; opens: string; owner: boolean };
export type Fact = { text: string; question: string; pick: string | null; rows: boolean; opens: Opens | null };
/** What stands beside the words of a cell, and what those words stand on. */
export type Aside = { text: string; how: "" | "guess" | "known" | "quiet"; pick: string | null };
/** A pack's screen: what its fixed questions came to. `size` only sets how long a bar is. */
export type Block =
  | { type: "figure"; label: string; value: string; question: string; note: string }
  | {
      type: "series";
      label: string;
      points: Point[];
      question: string;
      note: string;
    }
  | { type: "listing"; label: string; rows: ListedRow[]; question: string; note: string }
  | {
      type: "beside";
      label: string;
      names: [string, string, string, string];
      rows: Pair[]; // the largest amount first. They add up to `whole`
      whole: Pair;
      question: string;
      every: string;
      note: string;
      before: string; // what stands before the third column on a phone. Empty: its name
      part: string; // the heading of a column that draws each row's part. Empty: the difference is drawn
    }
  | {
      type: "lines";
      label: string;
      lines: {
        label: string;
        points: Point[];
        question: string;
        note: string;
        pick: string | null; // the agent can look into it
        first: string | null; // the question whose rows come to the first point
        last: string | null; // and to the last one
      }[];
      note: string;
      action: string; // what its button says
      heads: [string, string, string, string] | null; // of a table: the names, the first point, the lines, the last
    }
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
      }[];
      above: string; // what that is
      question: string;
      note: string;
    }
  | {
      type: "stands_out";
      label: string;
      items: { said: Said["said"]; detail: string; rule: string }[];
      none: string;
      note: string;
    }
  | {
      type: "buildup";
      label: string;
      so_far: Point[];
      usual: Point[];
      spread: { low: number; high: number }[];
      ends: Point[];
      marks: Point[];
      names: { so_far: string; usual: string; spread: string; ends: string };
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
  | {
      type: "asking";
      label: string;
      detail: string[];
      question: string;
      form: string;
      answers: { label: string; values: Record<string, string> }[];
      note: string;
    }
  | {
      type: "differences";
      label: string;
      items: { label: string; size: number; value: string; question: string; details: string[] }[];
      top: number;
      question: string;
      note: string;
    }
  | {
      type: "choice";
      label: string;
      prompt: string;
      options: { pick: string; label: string }[];
      action: string;
      note: string;
    }
  | { type: "paragraph"; said: (string | Fact)[]; start: string; title: boolean; ways: Way[] }
  | {
      type: "sentence";
      words: Word[];
      end: string;
    }
  | { type: "filters"; words: Word[] }
  | {
      type: "sheet";
      label: string;
      columns: {
        label: string;
        number: boolean;
        after: string; // what follows an amount on a phone
        edit: { form: string; field: string; options: { pick: string; label: string; under: string }[]; blank: string; called: string } | null;
        /** What to open to have all the rows in order of this column, and how they stand now. */
        sort: { up: string; down: string; now: "up" | "down" | null } | null;
        phone: "labelled" | "left" | "right" | "hidden"; // where it goes there. See `lined` in Sheet.tsx
      }[];
      /** `value` null: it can't be ticked or edited. `now`: what stands in each column that is a list. */
      entries: {
        cells: string[];
        value: string | null;
        now: (string | null)[];
        beside: (Aside | null)[];
        opens: string; // what to open to have this one beside the list, or ""
        rows: string; // the question whose rows its first amount opens, or ""
      }[];
      named: number; // the column that says which row it is
      /** The rows before and after these, when there are more than fit. */
      before: Option | null;
      after: Option | null;
      find: boolean; // whether a field narrows the rows that are here
      rows_of: string; // names the rows, in any order and on any page. "": it is another list each time
      gather: { form: string; values: Record<string, string> } | null; // what the ticked rows have beside the list
      no_model: string; // to say when there is no model to ask, or ""
      total: string[]; // a cell for each column, or none. The last one is for a phone
      goes: Goes | null; // a screen that does more with these rows
      actions: {
        label: string;
        form: string;
        values: Record<string, string>;
        field: Field | null;
        ticks: "some" | "one" | "none"; // how many rows it takes
      }[];
      question: string;
      note: string;
    }
  | {
      type: "opened"; // one row of a sheet, beside it
      title: string;
      value: string;
      detail: string;
      question: string;
      label: string;
      now: string;
      aside: Aside | null;
      row: string; // goes to the form in `rows`
      pick: string; // what stands in the list now
      edit: { form: string; field: string; options: { pick: string; label: string; under: string }[]; blank: string } | null;
      parts: [string, string][];
      acts: Act[];
      source: [string, string] | null;
      note: string;
      close: Option;
      goes: Goes | null; // to what is in it
    }
  | { type: "adding"; label: string; form: string; fields: Field[]; does: string; note: string }
  | {
      type: "merging";
      label: string;
      things: Counted; // what these are
      holds: Counted; // what `count` counts
      columns: { label: string; number: boolean }[];
      entries: { name: string; cells: string[]; size: number; count: number; fixed: boolean; counts: boolean }[];
      size: string;
      out: string;
      starts: string;
      stops: string;
      unit: string;
      example: string;
      form: string;
      undo: string;
      question: string;
    }
  | { type: "queue_link"; label: string }
  | {
      type: "named_things";
      label: string;
      items: {
        label: string;
        value: string;
        size: number;
        question: string | null;
        detail: string;
        rename: Act;
        remove: Act;
      }[];
      question: string;
      add: Act;
    }
  | { type: "steps"; label: string; options: Option[]; chosen: string; alone: boolean }
  | { type: "invite"; label: string; about: string; said: string; pick: string; action: string }
  | {
      type: "columns";
      label: string;
      bars: { label: string; short: string; parts: number[]; value: string; said: string; mark: Point | null; below: number }[];
      parts: string[];
      under: string; // what a column under zero means
      mark: string; // what the line across a column is, or ""
      marks: Point[];
      question: string;
      note: string;
      sides: boolean; // over and under zero are two kinds of thing, each with a colour
    }
  | {
      type: "flow";
      label: string;
      whole: Point;
      branches: { label: string; size: number; value: string; parts: ListedRow[]; rest: boolean }[];
      question: string;
      note: string;
    }
  | {
      type: "swings";
      label: string;
      less: string;
      more: string;
      rows: { label: string; size: number; value: string; detail: string; question: string }[];
      question: string;
      note: string;
      turned: boolean;
    }
  | {
      type: "findings";
      label: string;
      items: { said: string; question: string; pick: string }[];
      action: string;
      note: string;
    }
  | { type: "suggestions"; label: string; items: Suggested[]; state: Said; none: string }
  | { type: "prompts"; label: string; items: string[] }
  | { type: "inquiry"; label: string; about: Said; pick: string; action: string; here: boolean }
  | {
      type: "planning";
      label: string;
      goals: boolean; // the step where single amounts are chosen
      periods: [string, string, string]; // the one before, this one, the next
      thing: string;
      rows: {
        name: string;
        heading: string;
        before: number | null;
        now: number;
        starts: number[];
        chosen: number | null;
        question: string | null; // what `now` is made of
      }[];
      starts: { label: string; said: string }[]; // the last one is nothing at all
      into: string;
      into_next: number;
      total: string;
      months: string[];
      unit: string;
      form: string;
      question: string;
      words: { title: string; left: string; short: string; none: string; ask: string };
      whole: string; // the step that has all of the plan, and saves it
      goal: { name: string; size: number; by: number } | null;
      was: string;
      each: "month" | "year"; // how amounts are shown and typed. All of these are a year
      into_now: number | null; // without it, what was left of this period is not drawn
      aside: Point | null; // what is in this period and in no row
      note: string;
    }
  | {
      type: "balance";
      label: string;
      prompt: string;
      sides: {
        key: string;
        label: string;
        total: string;
        add: string;
        /** One with no `size` is only a line to fill in. */
        rows: { name: string; size: number | null; value: string; before: number | null; gap: string; gap_percent: string; source: string }[];
        before: string; // its total a period ago, or nothing
        gap: string;
        gap_percent: string; // the same as a percent of a period ago, or words where there is none
      }[];
      before: string; // what a period ago is called, or nothing
      now: string;
      sources: string[];
      unit: string;
      action: string;
      save: string;
      form: string;
      values: Record<string, string>;
      typed: boolean; // there are amounts of that day
      question: string;
      past: Point[]; // the first side less the second, each period
      past_label: string;
      past_question: string;
      note: string;
    }
  | {
      type: "typing";
      label: string;
      placeholder: string;
      action: string;
      viewer: string; // the label for someone who can only look. Empty: only an owner sees the box
      text: string; // what the screen shows is what these words were found in
      clear: Option | null;
      instead: Option[];
    }
  | {
      type: "check";
      title: Counted;
      /** The words of both lists together are the `pick` of the screen that has this check. */
      which: Word[];
      change: Word[];
      columns: { label: string; number: boolean }[];
      /** `adds` is what ticking a row adds to each total. `later` is its value once it is saved. */
      entries: { cells: string[]; value: string; ticked: boolean; adds: number[]; later: string }[];
      question: string;
      prompt: string;
      notes: string[];
      effect: { label: string; unit: string; sums: { label: string; now: number }[] } | null;
      saving: { form: string; values: Record<string, string>; undo: string; said: Counted; after: string } | null;
    };
/** Words with a number in them. `many` has {n} where it goes. */
export type Counted = { one: string; many: string };
/** A screen where typed words belong. An empty name is the place where questions are asked. */
export type Elsewhere = { screen: string; label: string };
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
/** Words to press that open it. */
export type Goes = { label: string; to: Opens };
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
/** Which sentence some typed words fill in. `declined`: it is only the nearest, and no answer. */
/** Something to do with one row, or with all of the ticked ones. The pack's form does it. */
export type Act = {
  label: string;
  form: string;
  values: Record<string, string>;
  fields: Field[];
  does: string;
  note: string;
  off: string;
  most: number; // how many times the fields can be filled in
};
type Move = { label: string; before: string; after: string };
/** What stands beside a list while rows of it are ticked. */
export type Together = { move: Act; label: string; moves: Move[]; comes_to: Move[]; said: string; acts: Act[] };
export type Way = { label: string; form: string; values: Record<string, string> };
export type Heard = {
  run_id: string;
  error: string | null;
  pick: string | null;
  note: string;
  declined: boolean;
  title: string;
  /** The model on this computer may be able to read it. */
  model: boolean;
  /** Looks for the words as they are, beside anything else that they may mean. */
  search: string | null;
  opens: string; // what the button for `pick` says, when it is declined
  said: string; // the sentence that `pick` is, in words
  final: boolean; // it is declined, and nothing else may answer it either
  /** What may have been meant: all the text to type then, and what the button says. */
  instead: { text: string; label: string }[];
  elsewhere: Elsewhere | null;
  /** The agent can look into what was typed. */
  inquiry: { pick: string; label: string } | null;
};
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
export type Asked = { proposal: string; said?: string; undo?: string };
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
  /** Set when it was not answered, because it belongs on another screen. */
  elsewhere: Elsewhere | null;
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
  /** What opens its answer: the words of a sentence, or what the agent looks into, after "look:".
   * Where it was declined, it is only the nearest thing. */
  opens: string | null;
  heard: Record<string, string>; // the typed words that filled in each list
  missing: string[]; // why the sentence declined it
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

async function send<T>(path: string, options: RequestInit, saves = false): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(path, options);
  } catch (error) {
    // One that we gave up on ourselves says nothing about the server.
    if (options.signal?.aborted) throw error;
    // It may have arrived, and only the reply been lost.
    found(next(trouble, saves ? "unsure" : "stopped"));
    throw new Failed("The server did not answer. Is `redoubt web` still running?", 0, saves, saves ? "unsure" : "stopped");
  }
  const body = await reply.json().catch(() => ({ error: "The server failed. See its terminal." }));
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
