// What a key does in an open list. No React here, so tests/test_parts.py can run it.

const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Where a move key goes from `at`, or null when the key moves nothing. */
export function moved(key: string, at: number, count: number): number | null {
  const steps: Record<string, number> = {
    ArrowDown: at + 1,
    ArrowUp: at - 1,
    PageDown: at + 10,
    PageUp: at - 10,
    Home: 0,
    End: count - 1,
  };
  const to = steps[key];
  return to === undefined ? null : Math.max(0, Math.min(count - 1, to));
}

/** The first of the labels that what was typed fits, from `at` on and then from the top: one that
 * starts with it, or has a word that does, or has it anywhere. The same letter again is the next one. */
export function found(labels: string[], typed: string, at: number): number | null {
  const all = plain(typed).trim();
  if (all === "") return null;
  const names = labels.map(plain);
  const again = [...all].every((letter) => letter === all[0]) && !names.some((name) => name.startsWith(all));
  const want = again ? all.slice(0, 1) : all;
  const from = Math.max(0, want.length === 1 ? at + 1 : at);
  const order = names.map((_, step) => (from + step) % names.length);
  const fits = [
    (name: string) => name.startsWith(want),
    (name: string) => name.split(/[^\p{L}\p{N}]+/u).some((word) => word.startsWith(want)),
    (name: string) => want.length > 1 && name.includes(want),
  ];
  for (const fit of fits) {
    const one = order.find((index) => fit(names[index] ?? ""));
    if (one !== undefined) return one;
  }
  return null;
}
