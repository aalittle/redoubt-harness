// The model on this computer looks at what nothing is known about, a few groups at a time. Each round
// is saved as it comes, so stopping keeps what there is.

import { post, type Guesses } from "./api";

const FAILURES = 2; // rounds with no answer; then more tries won't help

export type Guessed = {
  asked: number;
  suggested: number;
  unsure: number;
  failures: number;
  early: boolean; // it gave up
  why: string; // what the last round without an answer said
};

/** `onRound` hears how many were asked about, of how many, after each round but before the next one.
 * `stopped` is asked then too. */
export async function guessing(
  stopped: () => boolean,
  onRound: (asked: number, of: number, last: boolean) => Promise<void>,
): Promise<Guessed> {
  const asked: string[] = [];
  const came = { suggested: 0, unsure: 0, failures: 0, why: "" };
  for (;;) {
    const round = await post<Guesses>("/api/queue/guess", { asked });
    asked.push(...round.asked);
    came.suggested += round.suggested;
    came.unsure += round.unsure;
    if (round.failed !== null) {
      came.failures += 1;
      came.why = round.failed;
    }
    const last = round.left === 0 || stopped() || came.failures === FAILURES;
    await onRound(asked.length, asked.length + round.left, last);
    if (last) return { ...came, asked: asked.length, early: came.failures === FAILURES };
  }
}
