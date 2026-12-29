// How long a message about a saved change stays. No React here, so tests/test_messages.py can run it.

/** `undo` is there when the change can still be taken back. */
export type One = {
  text: string;
  bad?: boolean;
  undo?: () => void;
  of?: string; // the change it is about. A second message about that one takes the first one's place
  at: number;
};

export const STAYS = 20_000; // ms that a way to undo is there at least, also after another change
const MOST = 3;

/** The newest one stays until there is another, if it can be undone or says what failed. Any other is
 * there for 20 seconds. One with an Undo stays that long too when another comes. */
export const left = (all: One[], now: number): One[] =>
  all
    .filter((one, at) =>
      at === all.length - 1
        ? one.undo !== undefined || one.bad === true || now - one.at < STAYS
        : one.undo !== undefined && now - one.at < STAYS,
    )
    .slice(-MOST);

/** The one to look at again in 20 seconds from when it came, or none if all of them stay. */
export const next = (all: One[]): One | undefined =>
  all.length > 1 ? all[0] : all.find((one) => one.undo === undefined && !one.bad);
