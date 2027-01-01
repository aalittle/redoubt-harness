// How long a message about a saved change stays. No React here, so tests/test_messages.py can run it.

/** `undo` is there when the change can still be taken back. */
export type One = {
  id: string;
  text: string;
  bad?: boolean;
  undo?: () => void;
  stands?: boolean; // its Undo is the only way back, so it does not hide by itself
  of?: string; // the change it is about. A second message about that one takes the first one's place
  at: number;
};

export const STAYS = 20_000; // ms that the only way back is there at least, also after another change
export const HIDES = 10_000; // ms until any other message hides
const AGAIN = 3_000; // ms that one still has after the pointer or the keyboard was on it
const MOST = 3;

/** When it goes. The newest stays until there is another, if its Undo is the only way back or it says
 * what failed. */
const ends = (one: One, newest: boolean): number => {
  if (newest && (one.bad || one.stands)) return Infinity;
  return one.at + (one.stands ? STAYS : HIDES);
};

/** What is still there. What can't be undone goes at once when another comes. */
export const left = (all: One[], now: number): One[] =>
  all
    .filter((one, at) => {
      const newest = at === all.length - 1;
      return (newest || one.undo !== undefined) && now < ends(one, newest);
    })
    .slice(-MOST);

/** When to look again, or null if all of them stay. */
export const next = (all: One[]): number | null => {
  const soonest = Math.min(...all.map((one, at) => ends(one, at === all.length - 1)));
  return Number.isFinite(soonest) ? soonest : null;
};

/** The pointer or the keyboard is on them, so those whose time is up get a little more. */
export const held = (all: One[], now: number): One[] =>
  all.map((one, at) => {
    const over = ends(one, at === all.length - 1) - now;
    return over < AGAIN ? { ...one, at: one.at + AGAIN - over } : one;
  });
