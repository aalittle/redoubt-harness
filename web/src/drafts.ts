// What a person typed on a pack's screens and has not saved. The page keeps it above the views, so
// that looking at another one loses nothing. No React here, so tests/test_drafts.py can run it.
import type { Balance, Line } from "./held";
import type { Into } from "./merges";
import type { Draft, Planning } from "./plan";

/** A list of merges: what is filled in, and what was pasted to fill it in. */
export type Merges = { into: Into; pasted: string; unread: string[] };
type Kinds = { plan: Draft; balance: Line[]; merges: Merges };
type Kind = keyof Kinds;

/** What is typed about, and the saved one that it takes the place of. */
export type At<K extends Kind> = { kind: K; about: string; was: string };
export const planAt = (block: Pick<Planning, "periods" | "was">): At<"plan"> => ({
  kind: "plan",
  about: block.periods[2],
  was: block.was,
});
export const balanceAt = ({ values: { was = "", ...rest } }: Pick<Balance, "values">): At<"balance"> => ({
  kind: "balance",
  about: JSON.stringify(rest),
  was,
});
export const mergesAt = ({ form }: { form: string }): At<"merges"> => ({ kind: "merges", about: form, was: "" });

/** `sent`: the change in To do that has it, until that is decided or this is typed on. `over`: another
 * one was saved while this was typed. */
type One = { typed: Kinds[Kind]; was: string; sent: string | null; over?: boolean };
export type Drafts = ReadonlyMap<string, One>;

const named = ({ kind, about }: At<Kind>) => `${kind} ${about}`;
const without = (drafts: Drafts, name: string): Drafts => new Map([...drafts].filter(([one]) => one !== name));

export const none: Drafts = new Map();

export function typedIn<K extends Kind>(drafts: Drafts, at: At<K>): Kinds[K] | undefined {
  const one = drafts.get(named(at));
  return one?.was === at.was ? (one.typed as Kinds[K]) : undefined;
}

/** `typed` as it is now, or undefined once it was saved or cleared. */
export const put = <K extends Kind>(drafts: Drafts, at: At<K>, typed: Kinds[K] | undefined): Drafts =>
  typed === undefined
    ? without(drafts, named(at))
    : new Map(drafts).set(named(at), { typed, was: at.was, sent: null, over: overtaken(drafts, at) });

/** Whether another one was saved while this was typed, and the person has not chosen between them. */
export const overtaken = (drafts: Drafts, at: At<Kind>) => {
  const one = drafts.get(named(at));
  return one?.was === at.was && one.over === true;
};

/** It waits in To do now, as this change, and can be decided there too. */
export function send(drafts: Drafts, at: At<Kind>, change: string): Drafts {
  const one = drafts.get(named(at));
  return one ? new Map(drafts).set(named(at), { ...one, sent: change }) : drafts;
}

/** What became of a change in To do. Approved, it is saved. Rejected, what was
 * typed is only on the page again. */
export function decided(drafts: Drafts, change: string, approved: boolean): Drafts {
  const found = [...drafts].find(([, { sent }]) => sent === change);
  if (!found) return drafts;
  const [name, one] = found;
  return approved ? without(drafts, name) : new Map(drafts).set(name, { ...one, sent: null });
}

/** The screen was read again. If another one was saved since, what was typed stays, and takes the
 * place of that one if it is saved. `carry` makes it stand without the one it was typed on. */
export function readAgain<K extends Kind>(
  drafts: Drafts,
  at: At<K>,
  carry: (typed: Kinds[K]) => Kinds[K] = (typed) => typed,
): Drafts {
  const one = drafts.get(named(at));
  if (!one || one.was === at.was) return drafts;
  if (one.sent === at.was) return without(drafts, named(at)); // it is the one that was saved
  const typed = carry(one.typed as Kinds[K]);
  return new Map(drafts).set(named(at), { typed, was: at.was, sent: null, over: true });
}

/** Whether closing the page would lose something. */
export const unsaved = (drafts: Drafts) => [...drafts.values()].some(({ sent }) => sent === null);
