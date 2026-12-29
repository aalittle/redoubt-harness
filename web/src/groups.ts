// How the open rows are grouped, and what a choice about some of them sends. No React here, so
// tests/test_review_groups.py can run it as it is.

import type { QueueItem } from "./api";

export type Group = { name: string; items: QueueItem[] };
export type Choice = { id: string; current: string | null; choice: string };

export function grouped(items: QueueItem[]): Group[] {
  const groups = new Map<string, Group>();
  for (const item of items) {
    const group = groups.get(item.group) ?? { name: item.group, items: [] };
    group.items.push(item);
    groups.set(item.group, group);
  }
  // For a pack that gives no order: those with a suggestion, then the ones that settle the most rows.
  const some = (group: Group) => Number(group.items.some((item) => item.suggested !== null));
  return [...groups.values()].sort((a, b) => some(b) - some(a) || b.items.length - a.items.length);
}

/** The suggestion, if every row has the same one. */
export function agreed(items: QueueItem[]): string | null {
  const first = items[0]?.suggested ?? null;
  return items.every((item) => item.suggested === first) ? first : null;
}

/** Known from what a person did or a rule they made, all of it. It is signed for, and not asked. */
export const known = ({ items }: Group) => agreed(items) !== null && !items.some((item) => item.guess);

export const ticked = (group: Group, off: ReadonlySet<string>) =>
  group.items.filter((item) => !off.has(item.id));

export const suggestion = (item: QueueItem) =>
  item.suggested === null
    ? "no suggestion"
    : `${item.suggested}, suggested by ${item.source}, ${item.confidence === null ? "no score, so check it" : `confidence ${item.confidence.toFixed(2)}`}`;

/** What a choice sends: these rows and no others, as they were seen. */
export const chosen = (items: QueueItem[], choice: string): Choice[] =>
  items.map((item) => ({ id: item.id, current: item.current, choice }));
