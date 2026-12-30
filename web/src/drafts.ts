// What a person typed on a pack's screens and has not saved. The page keeps it above the views, so
// that looking at another one loses nothing. No React here, so tests/test_drafts.py can run it.
import type { Into } from "./merges";

/** A list of merges: what is filled in, and what was pasted to fill it in. */
export type Merges = { into: Into; pasted: string; unread: string[] };

/** `sent`: the change in To do that has it, until that is decided or this is typed on. */
type One = { typed: Merges; sent: string | null };
/** By the form that what was typed is for. */
export type Drafts = ReadonlyMap<string, One>;

const without = (drafts: Drafts, form: string): Drafts => new Map([...drafts].filter(([one]) => one !== form));

export const none: Drafts = new Map();

export const typedIn = (drafts: Drafts, form: string) => drafts.get(form)?.typed;

/** `typed` as it is now, or undefined once it was saved or cleared. */
export const put = (drafts: Drafts, form: string, typed: Merges | undefined): Drafts =>
  typed === undefined ? without(drafts, form) : new Map(drafts).set(form, { typed, sent: null });

/** It waits in To do now, as this change, and can be decided there too. */
export function send(drafts: Drafts, form: string, change: string): Drafts {
  const one = drafts.get(form);
  return one ? new Map(drafts).set(form, { ...one, sent: change }) : drafts;
}

/** What became of a change in To do. Approved, it is saved. Rejected, what was
 * typed is only on the page again. */
export function decided(drafts: Drafts, change: string, approved: boolean): Drafts {
  const found = [...drafts].find(([, { sent }]) => sent === change);
  if (!found) return drafts;
  const [form, one] = found;
  return approved ? without(drafts, form) : new Map(drafts).set(form, { ...one, sent: null });
}

/** Whether closing the page would lose something. */
export const unsaved = (drafts: Drafts) => [...drafts.values()].some(({ sent }) => sent === null);
