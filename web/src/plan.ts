// The sums of a plan. No React here, so tests/test_plan_sums.py can run it as it is.
import type { Block } from "./api";

export type Planning = Extract<Block, { type: "planning" }>;
type Row = Planning["rows"][number];
export type Goal = { name: string; size: string; by: number };
/** What a person changed on the page and has not saved. */
export type Draft = {
  begun: boolean; // there is a plan: it is saved, was started here, or got an amount among the goals
  start: number; // which of `starts` the amounts that nobody set come from
  amounts: Record<string, number>; // those that somebody set
  into: number;
  goal: Goal;
  /** Where the amounts came from when this was typed. It is used once another plan was saved, because
   * the starts are different from then on. */
  seen?: { said: string; amounts: Record<string, number> };
  carried?: boolean;
  // Typed among the goals, and not in the plan yet.
  row?: { name: string; size: string };
  next?: Goal;
};

export const first = (block: Planning): Draft => ({
  begun: block.was !== "",
  start: 0,
  amounts: Object.fromEntries(block.rows.flatMap((row) => (row.chosen === null ? [] : [[row.name, row.chosen]]))),
  into: block.into_next,
  goal: { name: block.goal?.name ?? "", size: block.goal ? String(block.goal.size) : "", by: block.goal?.by ?? 12 },
});

/** Cents, so that adding them up has no rounding of its own. */
const cents = (size: number) => Math.round(size * 100);

export const amountOf = (draft: Draft, row: Row) =>
  draft.amounts[row.name] ?? (draft.carried ? draft.seen?.amounts[row.name] : row.starts[draft.start]) ?? 0;

/** As it is kept: with the amounts that nobody set, too. */
export const remembered = (block: Planning, draft: Draft): Draft =>
  draft.carried
    ? draft
    : {
        ...draft,
        seen: {
          said: block.starts[draft.start]?.said ?? "",
          amounts: Object.fromEntries(block.rows.map((row) => [row.name, row.starts[draft.start] ?? 0])),
        },
      };

/** Another plan was saved. This one keeps every amount it had. */
export const carry = (draft: Draft): Draft => (draft.seen ? { ...draft, carried: true } : draft);

/** What differs between the plan that is saved and what was typed: rows, what comes in, what to save
 * for, and what is left. */
export function both(block: Planning, draft: Draft) {
  const saved = first(block);
  const [theirs, mine] = [sums(block, saved), sums(block, draft)];
  const goal = (one: Draft) => (goalSize(one) > 0 ? one.goal.name.trim() : "");
  const rows = [
    { label: block.into, theirs: saved.into, mine: draft.into },
    ...block.rows.map((row) => ({ label: row.name, theirs: amountOf(saved, row), mine: amountOf(draft, row) })),
    { label: goal(draft) || goal(saved), theirs: theirs.goal, mine: mine.goal },
  ].filter((one) => cents(one.theirs) !== cents(one.mine));
  return { rows, theirs: theirs.left, mine: mine.left };
}

/** What was typed, or null while it is not an amount. */
export const read = (text: string) => {
  const size = Number(text);
  return text.trim() === "" || !Number.isFinite(size) || size < 0 ? null : size;
};

/** What to save, or 0 while it is not an amount. */
export const goalSize = ({ goal }: Draft) => read(goal.size) ?? 0;

export function sums(block: Planning, draft: Draft) {
  const add = (each: (row: Row) => number) => block.rows.reduce((sum, row) => sum + cents(each(row)), 0);
  const next = add((row) => amountOf(draft, row));
  const goal = cents(goalSize(draft));
  return {
    before: add((row) => row.before ?? 0) / 100,
    now: add((row) => row.now) / 100,
    next: next / 100,
    goal: goal / 100,
    left: (cents(draft.into) - next - goal) / 100,
  };
}

/** What would be left if one amount were another, and how that differs. It changes nothing. */
export function tried(block: Planning, draft: Draft, name: string, size: number) {
  const { left } = sums(block, { ...draft, amounts: { ...draft.amounts, [name]: size } });
  return { left, gap: (cents(left) - cents(sums(block, draft).left)) / 100 };
}

export const money = (unit: string, size: number) =>
  `${Math.round(size) < 0 ? "-" : ""}${unit}${Math.abs(Math.round(size)).toLocaleString("en-US")}`;

/** The plan in two sentences. They follow what is typed, so the page says them and not the pack. */
export function said(block: Planning, draft: Draft): { title: string; lead: string } {
  const { words, unit, each } = block;
  if (!draft.begun) return { title: `${words.none}.`, lead: words.ask };
  const per = often(block);
  const show = (size: number) => money(unit, size / per);
  const { next, left, goal } = sums(block, draft);
  const every = each === "month" ? " a month" : "";
  const rest = left >= 0 ? `leaves ${show(left)}${every} ${words.left}` : `is ${show(-left)}${every} ${words.short}`;
  const aside = goal > 0 ? `, with ${show(goal)} set aside for ${draft.goal.name.trim() || "what you save for"}` : "";
  const set = Object.keys(draft.amounts).length;
  const start = (draft.carried ? draft.seen?.said : block.starts[draft.start]?.said) ?? "";
  const yours =
    set === 0 ? "you can change any amount" : set === 1 ? "you set one amount" : `you set ${set} of the amounts`;
  return { title: `${words.title} ${show(next)}${every}.`, lead: `That ${rest}${aside}. ${start}, and ${yours}.` };
}

const MOST = 8; // colours that can be told apart

/** One part for each heading, for both periods, the largest of this one first. So the order stays
 * while someone types. What is below zero can't be drawn. */
export function segments(block: Planning, draft: Draft) {
  const add = <Of>(all: Of[], size: (one: Of) => number) => all.reduce((sum, one) => sum + cents(size(one)), 0) / 100;
  const all = under(block.rows)
    .map(([label, rows]) => ({
      label,
      now: Math.max(0, add(rows, (row) => row.now)),
      next: add(rows, (row) => amountOf(draft, row)),
    }))
    .filter(({ now, next }) => now > 0 || next > 0)
    .sort((a, b) => b.now - a.now);
  if (all.length <= MOST) return all;
  const rest = all.slice(MOST - 1);
  return [
    ...all.slice(0, MOST - 1),
    { label: "The smaller ones", now: add(rest, ({ now }) => now), next: add(rest, ({ next }) => next) },
  ];
}

/** The rows under their headings, in the order they came. */
export function under(rows: Row[]): [string, Row[]][] {
  const found = new Map<string, Row[]>();
  for (const row of rows) found.set(row.heading, [...(found.get(row.heading) ?? []), row]);
  return [...found];
}

/** Those worth a line: anything was in them, or will be. */
export const used = (block: Planning, draft: Draft) =>
  block.rows.filter((row) => row.now !== 0 || row.before || amountOf(draft, row) > 0);

/** What the pack's form gets. Rows that hold nothing, and that nobody set, are left out. */
export function values(block: Planning, draft: Draft): Record<string, string> {
  const rows = block.rows.filter((row) => row.name in draft.amounts || amountOf(draft, row) > 0);
  return {
    year: block.periods[2],
    was: block.was,
    into: draft.into.toFixed(2),
    goal: draft.goal.name.trim(),
    goal_amount: draft.goal.size.trim(),
    goal_by: String(draft.goal.by),
    rows: rows
      .map((row) => [row.name, amountOf(draft, row).toFixed(2), row.name in draft.amounts ? "yes" : "no"].join("\t"))
      .join("\n"),
  };
}

/** What the parts of a plan's page share. */
export type Shared = {
  block: Planning;
  draft: Draft;
  locked: boolean;
  onPut: (changed: Partial<Draft>) => void;
};

export const digits = (text: string) => text.replace(/[^\d.]/g, "").slice(0, 10);
/** What an amount is divided by, to show it. */
export const often = ({ each }: Pick<Planning, "each">) => (each === "month" ? 12 : 1);
/** A name in the middle of a sentence. */
export const inside = (label = "") => label.slice(0, 1).toLowerCase() + label.slice(1);
