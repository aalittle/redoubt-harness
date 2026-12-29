// Whether a press was meant for what stands under it now. No React here, so tests/test_third_try.py
// can run it.

/** ms. A second press of the same double press comes sooner than this, and nobody has read a new
 * question by then. */
export const SOON = 500;

/** `since`: when what stands here came to stand here. */
export const isMeant = (since: number, now: number) => now - since >= SOON;
