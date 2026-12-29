// What the ticked rows of a check come to. No React here, so test_typed_change.py can run it.

import type { Block } from "./api";

type Of = Extract<Block, { type: "check" }>;
/** `by` is empty when nothing changes. */
export type Checked = { label: string; now: string; later: string; by: string };

/** The pack's words with the number in them. None is said as many, "0 rows". */
export const counted = ({ one, many }: { one: string; many: string }, n: number) =>
  n === 1 ? one : many.replace("{n}", n.toLocaleString("en-US"));

const said = (unit: string, cents: number) =>
  `${cents < 0 ? "-" : ""}${unit}${(Math.abs(cents) / 100).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

/** Each total before and after. One that these rows don't move is left out, but never the last,
 * which is the one of all the others. Added up in whole hundredths, or 0.1 + 0.2 would show. */
export function effects(effect: NonNullable<Of["effect"]>, ticked: { adds: number[] }[]): Checked[] {
  const { unit, sums } = effect;
  return sums.flatMap(({ label, now }, at) => {
    const by = ticked.reduce((sum, { adds }) => sum + Math.round((adds[at] ?? 0) * 100), 0);
    if (by === 0 && at < sums.length - 1) return [];
    const before = Math.round(now * 100);
    return [
      {
        label,
        now: said(unit, before),
        later: said(unit, before + by),
        by: by === 0 ? "" : `${by > 0 ? "+" : ""}${said(unit, by)}`,
      },
    ];
  });
}
