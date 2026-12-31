// Where rows stand while a change to them is being saved. No React here, so tests/test_grid.py can
// run it.

type Cell = { name: string; value: string };
export type Row = { id: string; group: string; later: boolean; cells: Cell[]; more: Cell[] };

/** A change that the page shows before the server has answered. */
export type Change =
  | { row: string; group: string; before: string } // "" for the end of the group
  | { row: string; field: string; value: string }
  | { row: string; gone: true };

const put = <C extends Cell>(cells: C[], field: string, value: string) =>
  cells.map((cell) => (cell.name === field ? { ...cell, value } : cell));

/** The rows as they will be. A change to a row that is no longer there does nothing. */
export function changed<R extends Row>(rows: R[], changes: Change[]): R[] {
  return changes.reduce((all, change) => {
    const at = all.findIndex(({ id }) => id === change.row);
    const row = all[at];
    if (!row) return all;
    const rest = all.filter((one) => one !== row);
    if ("gone" in change) return rest;
    if ("field" in change) {
      const { field, value } = change;
      return all.map((one) => (one === row ? { ...row, cells: put(row.cells, field, value), more: put(row.more, field, value) } : one));
    }
    const to = rest.findIndex(({ id }) => id === change.before);
    rest.splice(to < 0 ? rest.length : to, 0, { ...row, group: change.group });
    return rest;
  }, rows);
}

export type Place = { group: string; before: string };

/** One step up or down among the rows that are shown. At the edge of a group it goes on to the next
 * one, and never into the group that waits. Null: it can't go further. */
export function stepped(shown: Row[], groups: { label: string; waits: boolean }[], id: string, by: 1 | -1): Place | null {
  const row = shown.find((one) => one.id === id);
  if (!row) return null;
  const mates = shown.filter(({ group }) => group === row.group);
  const at = mates.indexOf(row);
  if (by < 0 && at > 0) return { group: row.group, before: mates[at - 1]?.id ?? "" };
  if (by > 0 && at < mates.length - 1) return { group: row.group, before: mates[at + 2]?.id ?? "" };
  const next = groups[groups.findIndex(({ label }) => label === row.group) + by];
  if (!next || next.waits) return null;
  return { group: next.label, before: by > 0 ? (shown.find(({ group }) => group === next.label)?.id ?? "") : "" };
}

/** Whether a row that goes there stands where it stood. */
export function stays(shown: Row[], id: string, { group, before }: Place): boolean {
  const mates = shown.filter((one) => one.group === group);
  const at = mates.findIndex((one) => one.id === id);
  return at >= 0 && (before === id || before === (mates[at + 1]?.id ?? ""));
}

/** The row to choose for next, once this one has a group. */
export function nextOf(shown: Row[], id: string): string | null {
  const mates = shown.filter(({ group }) => group === shown.find((one) => one.id === id)?.group);
  const at = mates.findIndex((one) => one.id === id);
  return (mates[at + 1] ?? mates[at - 1])?.id ?? null;
}

/** Whether all the words are somewhere in it, whatever comes between them. */
export function has(row: Row & { name: string }, words: string): boolean {
  const text = [row.name, ...[...row.cells, ...row.more].map(({ value }) => value)].join(" ").toLowerCase();
  return words.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}
