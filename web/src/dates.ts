// Dates and times as a person writes them. No React here, so tests/test_dates.py can run it.

const PLACE = "en-US";

/** December 27, 2026, 9:50 PM. */
export const when = (iso: string) =>
  new Date(iso).toLocaleString(PLACE, { dateStyle: "long", timeStyle: "short" }).replace(" at ", ", ");

/** 9:50 PM. */
export const clock = (at: Date) => at.toLocaleTimeString(PLACE, { hour: "numeric", minute: "2-digit" });

/** December: the month that isn't over. */
export const thisMonth = () => new Date().toLocaleDateString(PLACE, { month: "long" });

/** December 27, or December 27, 2025 when that is not this year. */
export const dayOf = (iso: string, now = new Date()) => {
  const at = new Date(iso);
  const year = at.getFullYear() === now.getFullYear() ? {} : { year: "numeric" as const };
  return at.toLocaleDateString(PLACE, { month: "long", day: "numeric", ...year });
};

/** Dec 27. */
export const short = (at: Date) => at.toLocaleDateString(PLACE, { month: "short", day: "numeric" });

/** "2026-12-27" as Dec 27, 2026, and "2026-12" as December 2026: how a row of an answer has them.
 * A day has no time of day, so nobody's clock may move it. Anything else stays as it came. */
export const dated = (text: string) => (/^[\d-]+$/.test(text) ? datesIn(text) : text);

/** The same for every day and month in a sentence, such as "2026-10-26 to 2026-11-01". */
export const datesIn = (text: string) => text.replace(/(?<![\d-])(\d{4})-(\d{2})(?:-(\d{2}))?(?![\d-])/g, inWords);

function inWords(text: string, year: string, month: string, day: string | undefined): string {
  const at = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day ?? 1)));
  if (at.getUTCMonth() !== Number(month) - 1) return text; // no such day
  return at.toLocaleDateString(PLACE, {
    timeZone: "UTC",
    year: "numeric",
    ...(day ? { month: "short", day: "numeric" } : { month: "long" }),
  });
}
