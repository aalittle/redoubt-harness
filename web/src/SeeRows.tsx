import { createContext, useContext, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import type { Names } from "./cells";
import { Button } from "./parts";

/** Draws the rows behind a question. What draws a screen's figures gives it, so that any button in
 * them can open its rows where it stands. */
export const Unfolds = createContext<(question: string, onClose: () => void) => ReactNode>(() => null);

/** What the pack calls the columns of an answer. */
export const Named = createContext<Names>({});

type Unfolded = {
  open: boolean;
  button: RefObject<HTMLButtonElement | null>; // the keyboard goes back to it
  toggle: () => void;
  rows: ReactNode; // to put right after what was pressed
};

export function useUnfold(question: string): Unfolded {
  const draw = useContext(Unfolds);
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  const escape = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.stopPropagation(); // what is open around these stays
    close();
  };
  return {
    open,
    button,
    toggle: () => (open ? close() : setOpen(true)),
    rows: open ? (
      <div className="unfolded" onKeyDown={escape}>
        {draw(question, close)}
      </div>
    ) : null,
  };
}

/** An amount in a list. Pressing it opens what it is made of, right under it. */
export function Amount({ question, of, children }: { question: string; of: string; children: string }) {
  const { open, button, toggle, rows } = useUnfold(question);
  return (
    <>
      <Button
        ref={button}
        className="link amount"
        data-question={question}
        aria-label={`${children}, ${of}`}
        aria-expanded={open}
        onClick={toggle}
      >
        {children}
      </Button>
      {rows}
    </>
  );
}

/** The button to the rows behind a figure, and the rows under it. What it is about is only heard,
 * because the label stands beside it. */
export function SeeRows({
  question,
  of,
  wide = false,
  children = "See the rows",
}: {
  question: string;
  of?: string;
  wide?: boolean; // under a whole chart, and not beside one line of it
  children?: string;
}) {
  const { open, button, toggle, rows } = useUnfold(question);
  return (
    <>
      <Button
        ref={button}
        className={wide ? "go" : "small"}
        data-question={question}
        aria-expanded={open}
        onClick={toggle}
      >
        {children}
        {of && <span className="heard"> for {of}</span>}
      </Button>
      {rows}
    </>
  );
}
