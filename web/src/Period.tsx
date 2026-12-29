import { useEffect, useRef, useState } from "react";
import type { Word } from "./api";
import { Choices } from "./Choices";
import { Button } from "./parts";

/** A list among filters that also has a step back, a step on, or two days to choose. */
export function Period({
  word,
  chosen,
  stale,
  named = false,
  onChoose,
}: {
  word: Word;
  chosen: string;
  stale: boolean; // something else was chosen, so the steps shown belong to what was before
  named?: boolean; // as in `Choices`
  onChoose: (pick: string) => void;
}) {
  const { days, earlier, later } = word;
  const [open, setOpen] = useState(false);
  const from = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (open) from.current?.focus();
  }, [open]);
  const choose = (pick: string) => {
    const opens = pick === days?.pick;
    setOpen(opens);
    if (!opens) onChoose(pick);
  };
  // Kept in view while two days are what is chosen, so that one of them can be changed.
  const own = days !== null && word.chosen === `${days.first}_${days.last}` && chosen === word.chosen;
  const step = (to: Word["earlier"], name: string, sign: string) => (
    <Button
      type="button"
      className="small step"
      aria-label={to ? `${name}: ${to.label}` : `Nothing ${name.toLowerCase()}`}
      title={to ? to.label : undefined}
      busy={stale}
      off={!to && ""}
      onClick={() => to && choose(to.pick)}
    >
      <span aria-hidden="true">{sign}</span>
    </Button>
  );
  return (
    <div className="field period">
      {!named && <span aria-hidden="true">{word.name}</span>}
      <div ref={list} className="stepper">
        {step(earlier, "Earlier", "‹")}
        <Choices word={word} chosen={open && days ? days.pick : chosen} named={named} onChoose={choose} />
        {step(later, "Later", "›")}
      </div>
      {days && (open || own) && (
        <form
          key={`${days.first} ${days.last}`}
          className="days"
          onSubmit={(event) => {
            event.preventDefault();
            const given = new FormData(event.currentTarget);
            const [first, last] = [String(given.get("first")), String(given.get("last"))].sort();
            // This form is drawn anew for the days it asked for, so the keyboard goes to the list.
            list.current?.querySelector<HTMLElement>("[role=combobox]")?.focus();
            setOpen(false);
            onChoose(`${first}_${last}`);
          }}
        >
          <label>
            <span>From</span>
            <input ref={from} type="date" name="first" required min="1900-01-01" max="2999-12-31" defaultValue={days.first} />
          </label>
          <label>
            <span>To</span>
            <input type="date" name="last" required min="1900-01-01" max="2999-12-31" defaultValue={days.last} />
          </label>
          <Button className="small">Show</Button>
        </form>
      )}
    </div>
  );
}
