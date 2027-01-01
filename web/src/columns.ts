// How tall the columns of a `Past` are, and where a line crosses them. No React here, so
// tests/test_columns.py can run it as it is.

export type Sizes = {
  size: number;
  above: number;
  under: number;
  under_value: string;
  line: number | null;
  line_over: string;
};
/** All in px. `over` and `below` are how far the amount stands from the end of its column, and `line` is
 * from the bottom of the drawing. */
export type Place = { size: number; above: number; under: number; line: number | null; over: number; below: number };
export type Columns = { tall: number; zero: number; each: Place[] };

const TALL = 236;
const TALLER = 300; // where there is something under zero
const TEXT = 18; // one amount
const APART = 4; // between an amount and its column
const LINE = 2; // half of it, and a little
const NAMED = 11; // half of a line with its amount on it

/** How far an amount stands from the end of its column: further out where the line would cross it. */
const clear = (end: number, line: number | null, half: number) =>
  line !== null && line + half > end && line - half < end + APART + TEXT ? line + half - end + LINE : APART;

export function placed(steps: Sizes[]): Columns {
  const half = steps.some((step) => step.line_over !== "") ? NAMED : LINE;
  const room = TEXT + LINE + (half === NAMED ? NAMED + LINE : APART);
  const up = Math.max(0, ...steps.map((step) => Math.max(Math.max(0, step.size) + step.above, step.line ?? 0)));
  const low = Math.max(0, ...steps.map((step) => Math.max(step.under, -(step.line ?? 0))));
  const tall = low > 0 ? TALLER : TALL;
  const per = up + low > 0 ? (tall - room - (low > 0 ? room : 0)) / (up + low) : 0;
  const zero = low > 0 ? low * per + room : 0;
  const each = steps.map((step) => {
    const size = Math.max(0, step.size) * per;
    const above = step.above * per;
    const under = step.under * per;
    const line = step.line === null ? null : step.line * per;
    return {
      size,
      above,
      under,
      line: line === null ? null : zero + line,
      over: clear(size + above, line, half),
      below: clear(under, line === null ? null : -line, half),
    };
  });
  return { tall, zero, each };
}
