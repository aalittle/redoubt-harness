// What is typed in a field of a screen's filters, as one part of a `pick`. `typed_in` in
// src/redoubt/surface/figures.py reads it back. No React here, so tests/test_typed.py can run it.

const LONGEST = 100; // characters, the same as there

/** What will be looked for: on one line, with nothing in it that can't be seen. */
export const tidy = (text: string) =>
  [...text.replace(/[\p{C}\p{Z}]+/gu, " ").trim()].slice(0, LONGEST).join("").trim();

/** Letters, digits, - and _ only, because a full stop would end the part. */
export function asPart(text: string): string {
  const bytes = new TextEncoder().encode(tidy(text));
  return btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}
