// What one signature in Review holds: what was chosen before, and never a guess. No React here, so
// tests/test_signature_page.py can run it as it is.

import type { Queue } from "./api";
import { agreed, chosen, grouped, known, type Choice, type Group } from "./groups.ts";

/** `how` is what the server checks it against. */
export type Signed = { how: "before"; items: Choice[]; values: null };

/** The groups to sign for, in the pack's order. `pulled` are those that a person wants to be asked
 * about instead. */
export function toSign(queue: Queue, pulled: ReadonlySet<string>): Group[] {
  const order = new Map(queue.first.map(({ group }, at) => [group, at]));
  const place = ({ name }: Group) => order.get(name) ?? order.size;
  return grouped(queue.items)
    .filter((group) => known(group) && !pulled.has(group.name))
    .sort((a, b) => place(a) - place(b));
}

export const signed = (groups: Group[]): Signed[] =>
  groups.map(({ items }) => ({ how: "before", items: chosen(items, agreed(items) ?? ""), values: null }));

/** Each row is one change. */
export const changesIn = (all: Signed[]) => all.reduce((sum, { items }) => sum + items.length, 0);

/** Ways of writing its name that nobody has decided about. */
export const unseen = ({ items }: Group): string[] => [
  ...new Set(items.filter((item) => item.unseen).map((item) => item.label)),
];
