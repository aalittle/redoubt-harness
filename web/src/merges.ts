// What goes into what on a page that merges many things. No React here, so test_merge.py can
// run it. The server checks all of it again.

export type Thing = { name: string; size: number; count: number; fixed: boolean; counts: boolean };
/** `turns`: those that count now and won't, or the other way round. Their size changes meaning. */
export type Group = {
  into: string;
  fresh: boolean;
  from: Thing[];
  size: number;
  count: number;
  counts: boolean;
  turns: Thing[];
};
/** What each thing goes into, by its name, as it was typed. */
export type Into = ReadonlyMap<string, string>;

const tidy = (text: string) => text.trim().replace(/\s+/g, " ");
const same = (text: string) => tidy(text).toLowerCase();
const byName = (things: Thing[]) => new Map(things.map((thing) => [same(thing.name), thing]));

/** The things that go somewhere, together. Capitals make no difference: a name there is, is that one. */
export function groups(into: Into, things: Thing[]): Group[] {
  const known = byName(things);
  const going = (thing: Thing) => {
    const to = same(into.get(thing.name) ?? "");
    return to === same(thing.name) ? "" : to;
  };
  const found = new Map<string, Group>();
  for (const thing of things) {
    const to = going(thing);
    if (to === "") continue;
    const there = known.get(to);
    const group = found.get(to) ?? {
      into: there?.name ?? tidy(into.get(thing.name) ?? ""),
      fresh: there === undefined,
      from: [],
      counts: false,
      turns: [],
      // What it has already is part of what it comes to, unless it goes elsewhere itself.
      size: there && going(there) === "" ? there.size : 0,
      count: there && going(there) === "" ? there.count : 0,
    };
    group.from.push(thing);
    group.size += thing.size;
    group.count += thing.count;
    found.set(to, group);
  }
  for (const [to, group] of found) {
    group.counts = known.get(to)?.counts ?? group.from.some(({ counts }) => counts);
    group.turns = group.from.filter(({ counts }) => counts !== group.counts);
    if (!group.counts) group.size = 0;
  }
  return [...found.values()].sort((one, two) => two.size - one.size || one.into.localeCompare(two.into));
}

/** Why this list can't be merged yet, a sentence each. */
export function problems(list: Group[]): string[] {
  const goes = new Map(list.flatMap(({ into, from }) => from.map(({ name }) => [same(name), into] as const)));
  return list.flatMap(({ into }) => {
    const on = goes.get(same(into));
    return on === undefined ? [] : [`${into} goes into ${on}, so nothing else can go into ${into}.`];
  });
}

/** Lines such as "A, B > C". What can't be read is said, line by line, and never skipped in silence. */
export function readList(text: string, things: Thing[]): { into: Map<string, string>; unread: string[] } {
  const known = byName(things);
  const into = new Map<string, string>();
  const unread: string[] = [];
  for (const line of text.split("\n").map(tidy).filter(Boolean)) {
    const parts = line.split(/\s*(?:->|=>|→|>)\s*/);
    const [left, to] = parts;
    if (parts.length !== 2 || !left || !to) {
      unread.push(`“${line}” is not like “A, B > C”.`);
      continue;
    }
    for (const name of left.split(",").map(tidy).filter(Boolean)) {
      const thing = known.get(same(name));
      if (!thing) unread.push(`There is no “${name}” in this list.`);
      else if (same(name) === same(to)) continue; // it stays, and the others join it
      else if (thing.fixed) unread.push(`${thing.name} can’t go into another.`);
      else if (into.has(thing.name)) unread.push(`${thing.name} is in there twice. The first one was used.`);
      else into.set(thing.name, known.get(same(to))?.name ?? to);
    }
  }
  return { into, unread };
}

/** How many there are after this. */
export const left = (things: Thing[], list: Group[]) =>
  things.length - list.reduce((sum, { from }) => sum + from.length, 0) + list.filter(({ fresh }) => fresh).length;

/** What the form gets: a name, a tab and what it goes into, on each line. */
export const asRows = (list: Group[]) =>
  list.flatMap(({ into, from }) => from.map(({ name }) => `${name}\t${into}`)).join("\n");
