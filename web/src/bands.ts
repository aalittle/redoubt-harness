// Where the bands of a flow go. No React here, so tests/test_bands.py can run it as it is.

export type Part = { label: string; size: number; value: string };
export type Branch = Part & { parts: Part[]; rest: boolean };
/** Colours go by place, and what is left over has one of its own. */
export type Colour = number | "rest";
export type Band = { d: string; colour: Colour };
export type Post = { left: number; top: number; height: number; colour: Colour | "whole" };
export type Tag = { top: number; label: string; value: string };
export type Drawing = { height: number; bands: Band[]; posts: Post[]; tags: Tag[]; ends: Tag[] };

export const ACROSS = 1000; // the drawing's width, which is then stretched to fit
export const POST = 14; // of that
const TALL = 440; // px, for the whole amount, and less where there are few names to fit beside it
const EACH = 88;
const GAP = 14; // px between branches
const LINE = 23; // px that one name needs
const TWO_LINES = 46;

const total = (sizes: number[]) => sizes.reduce((sum, size) => sum + size, 0);

const band = (from: number, y: number, to: number, end: number, thick: number) => {
  const half = (from + to) / 2;
  return (
    `M${from} ${y}C${half} ${y} ${half} ${end} ${to} ${end}` +
    `L${to} ${end + thick}C${half} ${end + thick} ${half} ${y + thick} ${from} ${y + thick}Z`
  );
};

/** `deep`: with the parts of each branch, for which a narrow page has no room. */
export function drawing(branches: Branch[], whole: number, deep: boolean): Drawing {
  const all = Math.max(whole, total(branches.map(({ size }) => size)));
  const names = deep ? total(branches.map(({ parts }) => Math.max(1, parts.length))) : branches.length;
  const tall = Math.min(TALL, EACH * Math.max(2, names));
  const per = all > 0 ? tall / all : 0;
  const middle = deep ? 380 : 460;
  const end = 680;
  const slot = (size: number) => Math.max(LINE, size * per + 4);
  const needs = branches.map(({ size, parts }) =>
    Math.max(size * per, TWO_LINES, deep ? total(parts.map((part) => slot(part.size))) : 0),
  );
  const height = Math.max(tall, total(needs) + GAP * Math.max(0, branches.length - 1));
  const found: Drawing = { height, bands: [], posts: [], tags: [], ends: [] };
  let from = (height - tall) / 2;
  let top = 0;
  found.posts.push({ left: 0, top: from, height: tall, colour: "whole" });
  branches.forEach((branch, at) => {
    const need = needs[at] ?? 0;
    const thick = branch.size * per;
    const colour = branch.rest ? "rest" : at;
    const start = top + (need - thick) / 2;
    found.bands.push({ d: band(POST, from, middle, start, thick), colour });
    found.posts.push({ left: middle, top: start, height: thick, colour });
    found.tags.push({ top: start + thick / 2, label: branch.label, value: branch.value });
    from += thick;
    if (deep) {
      let out = start;
      let place = top + (need - total(branch.parts.map((part) => slot(part.size)))) / 2;
      for (const part of branch.parts) {
        const thin = part.size * per;
        const room = slot(part.size);
        const y = place + (room - thin) / 2;
        found.bands.push({ d: band(middle + POST, out, end, y, thin), colour });
        found.posts.push({ left: end, top: y, height: thin, colour });
        found.ends.push({ top: place + room / 2, label: part.label, value: part.value });
        out += thin;
        place += room;
      }
    }
    top += need + GAP;
  });
  return found;
}
