// Which rows of a change are ticked. No React here, so tests/test_ticks.py can run it as it is.

type Row = { value: string; ticked: boolean };

/** What is ticked while one change is checked. A row is named by what it was when it was listed. */
export type Ticks = {
  pick: string | null; // what the lists were set to when `known` was made
  known: ReadonlySet<string>; // the rows they brought
  own: ReadonlyMap<string, boolean>; // those the person ticked or unticked, whatever the lists say now
};

export const first = (pick: string | null, rows: Row[]): Ticks => ({
  pick,
  known: new Set(rows.map(({ value }) => value)),
  own: new Map(),
});

/** The same ticks for lists that were set to something else. New rows start as the pack ticks them. */
export const moved = (ticks: Ticks, pick: string | null, rows: Row[]): Ticks => ({
  ...first(pick, rows),
  own: ticks.own,
});

/** What the person said about a row stands. If the rows are only read again, one that changed since
 * is not known, and so not ticked. */
export const isOn = ({ known, own }: Ticks, { value, ticked }: Row) =>
  own.get(value) ?? (known.has(value) && ticked);

export const set = (ticks: Ticks, values: string[], to: boolean): Ticks => {
  const own = new Map(ticks.own);
  for (const value of values) own.set(value, to);
  return { ...ticks, own };
};
