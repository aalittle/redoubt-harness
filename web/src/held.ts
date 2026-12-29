// What is typed into a balance, and what is sent of it. No React here, so tests/test_held.py can
// run it as it is.
import type { Block } from "./api";

export type Balance = Extract<Block, { type: "balance" }>;
export type Line = {
  side: string; // the key of its side
  name: string;
  size: string; // as it was typed
  source: string;
  before: number | null;
  added: boolean; // here, so its name can still be typed
};

export const first = (block: Balance): Line[] =>
  block.sides.flatMap(({ key, rows }) =>
    rows.map(({ name, size, source, before }) => ({
      side: key,
      name,
      size: size === null ? "" : String(size),
      source,
      before,
      added: false,
    })),
  );

export const added = (side: string): Line => ({ side, name: "", size: "", source: "", before: null, added: true });

/** Digits, and cents after a point. A comma stands between thousands and is left out. */
export const typed = (text: string) => text.replace(/[^\d.]/g, "").slice(0, 13);

/** With commas, for when nobody is typing in it. What is no amount stays as it is. */
export const read = (size: string) =>
  size === "" || !Number.isFinite(Number(size))
    ? size
    : Number(size).toLocaleString("en-US", { maximumFractionDigits: 2 });

const clean = (text: string) => text.replace(/\s+/g, " ").trim();

/** What the pack's form gets. A line with no amount is left out. One with no name is not: the form
 * says that it needs one. */
export const values = (block: Balance, lines: Line[]): Record<string, string> => ({
  ...block.values,
  rows: lines
    .filter(({ size }) => size !== "")
    .map((line) => [line.side, clean(line.name), line.size, line.source].join("\t"))
    .join("\n"),
});
