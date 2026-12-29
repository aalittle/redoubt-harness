/** How much was done, and when, in milliseconds. */
export type Mark = { asked: number; at: number };

/** How many of the latest marks to go by. */
export const ROUNDS = 6;

/** About how long the rest takes, going by the latest rounds. Nothing until there are two marks:
 * the time before the first can hold the loading of the model. */
export function timeLeft(marks: Mark[], of: number): string {
  const first = marks[0];
  const last = marks.at(-1);
  if (!first || !last || last.asked <= first.asked || last.asked >= of) return "";
  const each = (last.at - first.at) / (last.asked - first.asked);
  const seconds = (each * (of - last.asked)) / 1000;
  if (seconds < 50) return "Less than a minute left";
  const minutes = Math.round(seconds / 60);
  return `About ${minutes} minute${minutes === 1 ? "" : "s"} left`;
}
