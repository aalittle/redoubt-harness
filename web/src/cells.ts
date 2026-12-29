// A row of an answer in words: what its columns are called, dates, and amounts with their unit. The
// pack says the names and units. No React here, so tests/test_cells.py can run it as it is.

import { dated, datesIn } from "./dates.ts";

/** By the column's name in the query. One that is not here is shown without its underscores. */
export type Names = Record<string, { label: string; unit: string }>;

const of = (names: Names, column: string) => (Object.hasOwn(names, column) ? names[column] : undefined);

export const headed = (names: Names, column: string) => of(names, column)?.label ?? column.replaceAll("_", " ");

/** A part of a question, such as "excluded_merchants". It has its own name where the pack gives one. */
export const called = (names: Names, field: string) => {
  const said = headed(names, field);
  return said.charAt(0).toUpperCase() + said.slice(1);
};

/** What that part holds, in words. The first number of an amount gets its unit: "over 20". The
 * code's own name goes, where words follow it: "top_n (the top few, by money)". The terminal needs
 * it, to correct the part by that name. */
export const holds = (names: Names, field: string, text: string) =>
  datesIn(text.replace(/^[a-z]+(?:_[a-z]+)+ \((.+)\)$/, "$1")).replace(/(?<=^(?:over|under) )(?=\d)/, () => of(names, field)?.unit ?? "");

/** Only what has cents is an amount. A count is a whole number, and never gets a unit. */
const AMOUNT = /^(-?)(\d+)(\.\d{2,})$/;

export function written(names: Names, column: string, text: string): string {
  const unit = of(names, column)?.unit;
  const amount = unit ? AMOUNT.exec(text) : null;
  if (!amount) return dated(text);
  const [, sign = "", whole = "", cents = ""] = amount;
  return `${sign}${unit}${whole.replace(/\B(?=(\d{3})+$)/g, ",")}${cents}`;
}
