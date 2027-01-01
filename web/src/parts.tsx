// The parts that every view is built from (docs/design). A view uses these, and never a button, a
// list or a tick box of its own.

import { useEffect, useId, useRef, useState, type ComponentProps, type KeyboardEvent, type ReactNode, type Ref } from "react";
import type { OptionSection } from "./api";
import { found, moved } from "./picking";

/** A key that is held down is one press, or it would also press what has the keyboard next. */
const held = ({ repeat, key }: { repeat: boolean; key: string }) => repeat && (key === "Enter" || key === " ");

const SOON = 200; // milliseconds from a press to the wait that it starts

/** A button that can't be used yet keeps its words and its place for the keyboard, and `off` says why
 * beside it, or is "" where the page says it there already. While something is being saved (`busy`) it
 * does nothing. All the buttons of a view wait together, and only the one that was pressed shows it. */
export function Button({
  off = false,
  busy = false,
  onClick,
  onKeyDown,
  children,
  ...rest
}: Omit<ComponentProps<"button">, "disabled" | "aria-disabled"> & { off?: string | false; busy?: boolean; "aria-disabled"?: never /* `off` or `busy` sets it */ }) {
  const why = useId();
  const pressed = useRef(-Infinity);
  const [started, setStarted] = useState(false);
  useEffect(() => {
    setStarted(busy && performance.now() - pressed.current < SOON);
  }, [busy]);
  const stopped = busy || off !== false;
  return (
    <>
      <button
        {...rest}
        aria-disabled={stopped || undefined}
        aria-describedby={off ? why : rest["aria-describedby"]}
        data-off={off !== false || undefined}
        data-busy={(busy && started) || undefined}
        // Stopping the press also stops the form from being sent, by the button or by Enter.
        onClick={(event) => {
          if (stopped) return event.preventDefault();
          pressed.current = performance.now(); // also where Enter in a field sends the form
          onClick?.(event);
        }}
        onKeyDown={(event) => {
          if (held(event)) event.preventDefault();
          onKeyDown?.(event);
        }}
      >
        {children}
      </button>
      {off && (
        <span id={why} className="reason">
          {off}
        </span>
      )}
    </>
  );
}

/** A button made of words in a sentence. A real one is a box, which can't break across two lines.
 * `open` is for one that opens something under it. */
export function Pressable({
  open,
  onPress,
  children,
}: {
  open?: boolean;
  onPress: (element: HTMLElement) => void;
  children: string;
}) {
  return (
    <span
      className="fact"
      role="button"
      tabIndex={0}
      aria-expanded={open}
      onClick={(event) => onPress(event.currentTarget)}
      onKeyDown={(event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault(); // Space would scroll the page
        onPress(event.currentTarget);
      }}
    >
      {children}
    </span>
  );
}

/** A field with its name above it, and some help under it. */
export function Field({
  name,
  help,
  children,
}: {
  name: string;
  help?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{name}</span>
      {children}
      {help && <small>{help}</small>}
    </label>
  );
}

export type Choice = { value: string; label: string; under?: string };

/** The names a pack offers as choices, under its headings where it gives them. */
export const choices = (options: string[], sections: OptionSection[] = []): Choice[] =>
  sections.length === 0
    ? options.map((name) => ({ value: name, label: name }))
    : sections.flatMap((section) => section.options.map((name) => ({ value: name, label: name, under: section.label })));

/** The same, for choices that the server names. */
export const picks = (options: { pick: string; label: string }[]): Choice[] =>
  options.map(({ pick, label }) => ({ value: pick, label }));

const TYPING = 700; // ms between two letters of one word

/** A list to choose from. It opens on the current choice, and finds as a person types. The keyboard stays on the button, and nothing is chosen
 * until Enter, a space or a press. */
export function List({
  name,
  value,
  options,
  busy = false,
  face,
  onChoose,
  ref,
}: {
  name: string; // also where a label beside it says it, or that would be read out with every choice
  value: string;
  options: Choice[];
  busy?: boolean;
  face?: ReactNode; // what the button says, if that is not the label of the choice
  onChoose: (value: string) => void;
  ref?: Ref<HTMLButtonElement>;
}) {
  const [at, setAt] = useState<number | null>(null); // the option that Enter would choose, or null when closed
  const all = useRef<HTMLDivElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const typed = useRef({ text: "", when: 0 });
  const spaced = useRef(false);
  const id = useId();
  const open = at !== null;
  const now = options.findIndex((option) => option.value === value);
  const start = Math.max(0, options.findIndex((option) => option.value === value));
  useEffect(() => {
    const [box, list] = [all.current, popup.current];
    if (!open || !box || !list) return;
    const place = () => {
      const { left, top, bottom, width } = box.getBoundingClientRect();
      const { clientWidth, clientHeight } = document.documentElement;
      const up = clientHeight - bottom < 240 && top > clientHeight - bottom;
      list.style.minWidth = `${width}px`;
      list.style.maxHeight = `${Math.min(400, (up ? top : clientHeight - bottom) - 12)}px`;
      list.style.left = `${Math.max(8, Math.min(left, clientWidth - list.offsetWidth - 8))}px`;
      list.style.top = up ? "auto" : `${bottom + 4}px`;
      list.style.bottom = up ? `${clientHeight - top + 4}px` : "auto";
    };
    const away = (event: Event) => {
      if (!box.contains(event.target as Node)) setAt(null);
    };
    list.showPopover(); // over everything, so that a table that scrolls doesn't cut it off
    place();
    document.addEventListener("pointerdown", away);
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      document.removeEventListener("pointerdown", away);
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open]);
  useEffect(() => {
    if (at !== null) popup.current?.querySelector("[data-at]")?.scrollIntoView({ block: "nearest" });
  }, [at]);
  const choose = (index: number) => {
    setAt(null);
    const option = options[index];
    if (option && option.value !== value) onChoose(option.value);
  };
  const onKey = (event: KeyboardEvent) => {
    if (held(event)) return event.preventDefault();
    if (busy || event.ctrlKey || event.metaKey || (event.altKey && !event.key.startsWith("Arrow"))) return;
    const last = typed.current;
    const typing = event.timeStamp - last.when < TYPING && last.text !== "";
    const letter = event.key.length === 1 && (event.key !== " " || typing);
    const from = at ?? now;
    const to = moved(event.key, from, options.length);
    if (letter) {
      typed.current = { text: (typing ? last.text : "") + event.key, when: event.timeStamp };
      setAt(found(options.map(({ label }) => label), typed.current.text, from) ?? Math.max(0, from));
    } else if (at !== null && (event.key === "Enter" || event.key === " ")) choose(at);
    else if (at !== null && event.key === "Escape") setAt(null);
    else if (at === null && (event.key === "ArrowDown" || event.key === "ArrowUp")) setAt(start);
    else if (at !== null && to !== null) setAt(to);
    else return;
    spaced.current = event.key === " ";
    event.preventDefault();
    event.stopPropagation(); // Escape closes the list, and not what the list stands in
  };
  const heads = options.map(({ under = "" }, index) => (under !== (options[index - 1]?.under ?? "") ? under : ""));
  return (
    <div ref={all} className="list">
      <button
        ref={ref}
        type="button"
        role="combobox"
        aria-label={name}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-activedescendant={at === null ? undefined : `${id}-${at}`}
        aria-disabled={busy || undefined}
        onKeyDown={onKey}
        onKeyUp={(event) => {
          // Firefox still presses a button when a space that did something is let go.
          if (event.key === " " && spaced.current) event.preventDefault();
          spaced.current = false;
        }}
        onBlur={() => setAt(null)}
        onClick={(event) => {
          if (busy) return;
          event.currentTarget.focus(); // Safari doesn't, and a list with no keyboard can't be typed in
          setAt(open ? null : start);
        }}
      >
        {face ?? options[now]?.label ?? "Looking…"}
      </button>
      {open && (
        <div
          ref={popup}
          id={id}
          role="listbox"
          className="choices"
          aria-label={name}
          popover="manual"
          onMouseDown={(event) => event.preventDefault()} // the keyboard stays on the button
          onClick={(event) => event.preventDefault()} // in a label, a press would go to the button too
        >
          {options.map((option, index) => (
            <div key={`${option.under ?? ""} ${option.value}`} role="presentation">
              {heads[index] && (
                <div role="presentation" className="under">
                  {heads[index]}
                </div>
              )}
              <div
                id={`${id}-${index}`}
                role="option"
                aria-selected={index === now}
                aria-description={option.under || undefined}
                data-at={index === at || undefined}
                onPointerMove={() => index !== at && setAt(index)}
                onClick={() => choose(index)}
              >
                {option.label}
                {index === now && <span aria-hidden="true"> (now)</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

type BoxProps = { on: boolean; busy?: boolean; name?: string; onTick: (on: boolean) => void };

/** A tick box alone, as in a table. Its cell is a label, so all of it can be pressed. */
export function Box({ on, busy = false, name, onTick }: BoxProps) {
  return (
    <input
      type="checkbox"
      aria-label={name}
      aria-disabled={busy || undefined}
      checked={on}
      onChange={(event) => !busy && onTick(event.target.checked)}
    />
  );
}

/** A tick box with its words. */
export function Tick({ label, detail, ...box }: Omit<BoxProps, "name"> & { label: string; detail?: ReactNode }) {
  return (
    <label className="tick">
      <Box {...box} />
      <span>
        <span className="label">{label}</span>
        {detail && <span className="quiet">{detail}</span>}
      </span>
    </label>
  );
}

/** One of a few choices that all stand in view, with a line about each. */
export function OneOf({
  legend,
  value,
  options,
  onChoose,
}: {
  legend: string;
  value: string;
  options: (Choice & { detail: string })[];
  onChoose: (value: string) => void;
}) {
  const group = useId();
  return (
    <fieldset className="field one-of">
      <legend>{legend}</legend>
      {options.map((one) => (
        <label key={one.value}>
          <input type="radio" name={group} checked={one.value === value} onChange={() => onChoose(one.value)} />
          <span>
            <span className="label">{one.label}</span>
            {one.detail && <span className="quiet">{one.detail}</span>}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
