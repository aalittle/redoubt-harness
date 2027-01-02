// The questions of Review: one group at a time, and what each asks. No React here, so
// tests/test_questions.py can run it as it is.

import type { Queue, QueueItem } from "./api";
import { agreed, grouped, known, ticked, type Group } from "./groups.ts";

/** `guess`: the model's, so it asks. `before`: a person or a rule said so, of the rows that are
 * ticked. `unlike`: the suggestions differ. `none`: nobody has an idea. */
export type Asks = "guess" | "before" | "unlike" | "none";
export type Question = {
  group: Group;
  items: QueueItem[]; // the ones an answer is about: those that are ticked
  suggested: string | null;
  asks: Asks;
  about: string; // what the pack says it holds
  held: string; // why it can't be put aside
  counts: boolean; // as something that needs a person
};

/** Every group that needs an answer, in the pack's order. `front` is one that was asked for, and
 * `pulled` are known ones that a person wants to be asked about. */
export function questions(
  queue: Queue,
  off: ReadonlySet<string>,
  front: string | null,
  pulled: ReadonlySet<string> = new Set(),
): Question[] {
  const said = new Map(queue.first.map((one, at) => [one.group, { ...one, at }]));
  const place = (group: Group) => (group.name === front ? -1 : (said.get(group.name)?.at ?? said.size));
  return grouped(queue.items)
    .filter((group) => !known(group) || pulled.has(group.name))
    .sort((a, b) => place(a) - place(b))
    .map((group) => {
      const items = ticked(group, off);
      const suggested = agreed(items);
      const some = items.some((item) => item.suggested !== null);
      return {
        group,
        items,
        suggested,
        asks: suggested === null ? (some ? "unlike" : "none") : items.some((item) => item.guess) ? "guess" : "before",
        about: said.get(group.name)?.about ?? "",
        counts: said.get(group.name)?.counts ?? true,
        // Of all of it. For some of the rows only the server can say.
        held: items.length === group.items.length ? (said.get(group.name)?.held ?? "") : "",
      };
    });
}

/** The queue without what was just answered, so that the next question is there at once. What is
 * stored is read again after it. */
export function without(queue: Queue, ids: ReadonlySet<string>): Queue {
  return { ...queue, items: queue.items.filter((item) => !ids.has(item.id)) };
}

/** The group that is back after an Undo, or null. */
export const returned = (queue: Queue, ids: ReadonlySet<string>): string | null =>
  queue.items.find((item) => ids.has(item.id))?.group ?? null;
