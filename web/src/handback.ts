// Where the keyboard goes when an action ends. No React here, so tests/test_handback.py can run it.

type One = {
  isConnected: boolean;
  disabled?: boolean;
  form?: { querySelector: (fields: string) => unknown } | null;
  parentElement: One | null;
  nextElementSibling: One | null;
  previousElementSibling: One | null;
  getAttribute: (name: string) => string | null;
  focus?: (how: { preventScroll: boolean }) => void;
};
type On = { activeElement: unknown; body: unknown; querySelectorAll: (which: string) => ArrayLike<unknown> };
/** The control that was used, and what else can have the keyboard if that one is gone. */
export type From = { control: One; near: One[] };

const MARK = "data-lands";
/** For what can have the keyboard once a button inside it, or the one beside it, is gone. A view that
 * moves the keyboard itself doesn't need it. With a name it is found again after React has made it
 * anew, as it does with a group that still has rows to decide. */
export const lands = (name = "") => ({ tabIndex: -1, [MARK]: name });

const nowhere = ({ activeElement, body }: On) => activeElement === null || activeElement === body;

/** From the inside out: what is around the control, what comes after that, and what before. */
function near(control: One): One[] {
  const found: (One | null)[] = [];
  for (let one: One | null = control; one; one = one.parentElement) {
    found.push(one, one.nextElementSibling, one.previousElementSibling);
  }
  return found.filter((one) => one !== null).filter((one) => one.getAttribute(MARK) !== null);
}

/** The control an action starts from. A second action can start while the first one has the control
 * turned off, and then it is still the first one's. */
export const started = (before: From | null, page: On): From | null => {
  if (nowhere(page)) return before;
  const control = page.activeElement as One;
  return { control, near: near(control) };
};

/** The box that a form still needs, which is why its button is off. */
const wants = ({ form }: One) => (form?.querySelector("input:invalid, textarea:invalid") ?? null) as One | null;

const again = (one: One, page: On): One | undefined => {
  if (one.isConnected) return one;
  const name = one.getAttribute(MARK);
  const there = Array.from(page.querySelectorAll(`[${MARK}]`)) as One[];
  return name ? there.find((other) => other.getAttribute(MARK) === name) : undefined;
};

/** A browser takes the keyboard away from a control that is gone, and doesn't give it back. One that
 * is off now still has it, and then what comes next is more use. Nothing happens if a view or the
 * person has put it somewhere since. */
export const handBack = (from: From | null, page: On) => {
  if (from === null) return;
  const { control } = from;
  const off = control.disabled || control.getAttribute("aria-disabled") === "true";
  if (!nowhere(page) && !(off && page.activeElement === control)) return;
  const back = control.isConnected && !off;
  const box = control.isConnected ? wants(control) : null;
  const to = back ? control : (box ?? from.near.map((one) => again(one, page)).find((one) => one !== undefined));
  // A group that was made anew can stand further down now, and then the page goes along.
  const anew = !!to && to !== control && to !== box && !from.near.includes(to);
  to?.focus?.({ preventScroll: !anew });
};
