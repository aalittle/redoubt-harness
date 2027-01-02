// What a file that was just added holds: how many of its rows match an earlier choice, how many need
// the person, and how many need nothing. No React here, so tests/test_matches.py can run it as it is.

import type { Queue, QueueItem } from "./api";
import { agreed, type Group } from "./groups.ts";
import { toSign } from "./signing.ts";

export type Match = { choice: string; groups: Group[]; count: number };
export type Tally = {
  groups: Group[]; // to sign for
  matches: Match[]; // the same, by what was chosen. The largest first
  match: number;
  need: number;
  guess: number; // of those that need the person: with a guess by the model
  older: number; // with an earlier choice, in a group that has more than one
  none: number; // with nothing
  later: number; // these wait too, but the pack says they don't need the person yet, as in Review
  settled: number; // not open at all: a move, say, or filed already
};

/** Only the file's own rows count, and each of them once. `pulled` are to be asked about instead. */
export function tally(queue: Queue, rows: string[], pulled: ReadonlySet<string>): Tally {
  const mine = new Set(rows);
  const open = queue.items.filter(({ id }) => mine.has(id));
  const groups = toSign({ ...queue, items: open }, pulled);
  const signed = new Set(groups.flatMap(({ items }) => items.map(({ id }) => id)));
  const left = open.filter(({ id }) => !signed.has(id));
  const by = new Map<string, Group[]>();
  for (const group of groups) {
    const choice = agreed(group.items) ?? "";
    by.set(choice, [...(by.get(choice) ?? []), group]);
  }
  const counted = (all: Group[]) => all.reduce((sum, { items }) => sum + items.length, 0);
  const matches = [...by].map(([choice, all]) => ({ choice, groups: all, count: counted(all) }));
  const waits = new Set(queue.first.filter(({ counts }) => !counts).map(({ group }) => group));
  const asked = left.filter(({ group }) => !waits.has(group) || pulled.has(group));
  const of = (which: (item: QueueItem) => boolean) => asked.filter(which).length;
  return {
    groups,
    matches: matches.sort((a, b) => b.count - a.count || a.choice.localeCompare(b.choice)),
    match: signed.size,
    need: asked.length,
    later: left.length - asked.length,
    guess: of(({ guess }) => guess),
    older: of(({ guess, suggested }) => !guess && suggested !== null),
    none: of(({ guess, suggested }) => !guess && suggested === null),
    settled: mine.size - open.length,
  };
}

/** "205 match what you chose before. 9 need you. 2 can wait." Each part only where there is any. */
export function said({ match, need, later, settled }: Tally): string {
  const many = (count: number, one: string, several: string) =>
    count === 0 ? "" : `${count.toLocaleString("en-US")} ${count === 1 ? one : several}`;
  return [
    many(match, "matches what you chose before.", "match what you chose before."),
    many(need, "needs you.", "need you."),
    many(later, "can wait.", "can wait."),
    many(settled, "needs nothing more.", "need nothing more."),
  ]
    .filter((part) => part !== "")
    .join(" ");
}

/** "7 have a guess by the model, and 2 match an older choice." */
export function why({ guess, older, none }: Tally): string {
  const parts = [
    guess > 0 && `${guess} ${guess === 1 ? "has" : "have"} a guess by the model`,
    older > 0 && `${older} ${older === 1 ? "matches" : "match"} an older choice`,
    none > 0 && `${none} ${none === 1 ? "has" : "have"} no guess`,
  ].filter((part) => part !== false);
  const last = parts.pop() ?? "";
  return parts.length === 0 ? `${last}.` : `${parts.join(", ")}, and ${last}.`;
}
