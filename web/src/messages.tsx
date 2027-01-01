// What the app says about itself, each in one way (docs/design): what was saved, a question, nothing
// here, a failure, a wait, and what it can't tell.

import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Button } from "./parts";
import { held, left, next, STAYS, type One } from "./said";

export type Note = { text: string; bad: boolean } | null;

/** What came of an action. `low`: it stands at the bottom of the window, and keeps its room while
 * there is none. */
export function Message({ note, low = false }: { note: Note; low?: boolean }) {
  return (
    <p role="status" className={`note ${note ? (note.bad ? "bad" : "") : "empty"} ${low ? "low" : ""}`}>
      {note?.text}
    </p>
  );
}

/** The pointer is over it, or the keyboard is in it. A press with a pointer moves the focus there too,
 * and doesn't count. Nor does the last touch on a phone, which has no pointer to take away. */
const inUse = (bar: HTMLElement | null) =>
  bar !== null && (bar.matches(":focus-visible, :has(:focus-visible)") || (bar.matches(":hover") && window.matchMedia("(hover: hover)").matches));

/** The changes saved here, and the way to undo each. They stand in `bar`. */
export function useSaid(bar: RefObject<HTMLElement | null>) {
  const [all, setAll] = useState<One[]>([]);
  const say = useCallback(
    (one: Omit<One, "at" | "id">) =>
      setAll((before) => {
        const others = one.of === undefined ? before : before.filter(({ of }) => of !== one.of);
        return left([...others, { ...one, id: crypto.randomUUID(), at: Date.now() }], Date.now());
      }),
    [],
  );
  const drop = useCallback((one: One) => setAll((before) => before.filter((other) => other !== one)), []);
  /** Something else was opened: what can still be undone goes along. */
  const leave = useCallback(() => setAll((before) => before.filter((one) => one.undo && Date.now() - one.at < STAYS)), []);
  const soon = next(all);
  useEffect(() => {
    if (soon === null) return;
    const timer = window.setTimeout(() => {
      const now = Date.now();
      const used = inUse(bar.current);
      setAll((before) => left(used ? held(before, now) : before, now));
    }, soon - Date.now() + 50); // a timer can be a little early, and would then find nothing to do
    return () => window.clearTimeout(timer);
  }, [soon, bar]);
  return { all, say, drop, leave };
}

/** What `useSaid` holds, the newest last. Where it stands decides how it is read out. */
export function Said({ all, busy, onDrop, onClose }: { all: One[]; busy: boolean; onDrop: (one: One) => void; onClose: (one: One) => void }) {
  return all.map((one) => (
    <p key={one.id} className={one.bad ? "note bad" : "note done"}>
      <span>{one.text}</span>
      {one.undo && (
        <Button
          className="link"
          busy={busy}
          onClick={() => {
            onDrop(one);
            one.undo?.();
          }}
        >
          Undo<span className="heard">: {one.text}</span>
        </Button>
      )}
      <Button className="link" onClick={() => onClose(one)}>
        Close<span className="heard"> this message</span>
      </Button>
    </p>
  ));
}

/** Before something that has no Undo, and never before anything else. It takes the keyboard, and
 * Escape is the same as `keep`. */
export function Question({
  title,
  children,
  act,
  keep,
  busy,
  onAct,
  onKeep,
}: {
  title: string;
  children: ReactNode; // what will be gone
  act: string; // the act itself, such as "Erase this note", and never "Yes"
  keep: string;
  busy: boolean;
  onAct: () => void;
  onKeep: () => void;
}) {
  const question = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    question.current?.focus();
  }, []);
  return (
    <div
      role="group"
      aria-label={title}
      tabIndex={-1} // a click between its buttons stays in it, so Escape still closes it
      className="question"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || busy) return;
        event.preventDefault(); // what it stands in stays open
        onKeep();
      }}
    >
      <p ref={question} tabIndex={-1}>
        <strong>{title}</strong> {children}
      </p>
      <div className="row">
        {/* First, so that a double click on what opened this lands here or just above it. */}
        <Button busy={busy} onClick={onKeep}>
          {keep}
        </Button>
        <Button busy={busy} onClick={onAct}>
          {act}
        </Button>
      </div>
    </div>
  );
}

/** Nothing is here yet. `children` says what goes here, and the one way to start. */
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="nothing">
      <p>{title}</p>
      {children && <div>{children}</div>}
    </div>
  );
}

/** What happened, what is safe, and what to do. */
export function Failure({
  title,
  why,
  safe = "Nothing was changed.",
  again = "Try again",
  onAgain,
}: {
  title: string;
  why: string;
  safe?: string;
  again?: string;
  onAgain?: () => void;
}) {
  return (
    <div className="stopped failed">
      <strong>{title}</strong>
      {/* The server often ends with the same words. */}
      <p>{why.replace(/ ?Nothing was changed\.$/, "")}</p>
      <p>{safe}</p>
      {onAgain && <Button onClick={onAgain}>{again}</Button>}
    </div>
  );
}

/** Neither code nor the model can say. It never looks like zero, or like nothing waiting. */
export function CantTell({ children }: { children: ReactNode }) {
  return (
    <div className="stopped">
      <strong>Redoubt can’t tell yet</strong>
      {children}
    </div>
  );
}

/** Shown only once it takes long enough to notice, so that a quick answer doesn't blink. */
export const Loading = ({ what = "Looking…" }: { what?: string }) => <p className="quiet loading">{what}</p>;

const GOES = 400; // milliseconds: a little more than the fade in globals.css takes

/** What stands in for figures until they are here. "going" is while it fades out and they fade in in
 * its place, and null is gone. */
export function useStandIn(waiting: boolean): "here" | "going" | null {
  const [gone, setGone] = useState(!waiting);
  useEffect(() => {
    if (waiting) {
      setGone(false);
      return;
    }
    const timer = window.setTimeout(() => setGone(true), GOES);
    return () => window.clearTimeout(timer);
  }, [waiting]);
  return waiting ? "here" : gone ? null : "going";
}

const COLUMNS = { large: 12, small: 5 };

/** The wait while figures are added up. Nobody knows how far it is, so the columns only move, all to
 * the same height: they are not figures. `small` stands in a line, inside something already open.
 * It stays where it is in the page once `waiting` is over, so that it can fade out. */
export function AddingUp({ waiting = true, small = false }: { waiting?: boolean; small?: boolean }) {
  const standIn = useStandIn(waiting);
  if (standIn === null) return null;
  return (
    <span className={`adding ${small ? "little" : ""} ${standIn}`} aria-hidden={standIn === "going" || undefined}>
      <span className="wave" aria-hidden="true">
        {Array.from({ length: small ? COLUMNS.small : COLUMNS.large }, (_, at) => (
          <i key={at} style={{ animationDelay: `${at / 10 - 1.6}s` }} />
        ))}
      </span>
      Adding it up…
    </span>
  );
}

/** What a choice stands on, in words and in shape: a guess is dashed and asks. */
export function Mark({ name, what, guess }: { name: string; what: string; guess: boolean }) {
  return (
    <span className="mark-of">
      <span className={guess ? "guessed" : "sure"}>{name}</span> {what && <span className="quiet">{what}</span>}
    </span>
  );
}

/** Which one made what is under it. */
export const By = ({ agent, wrote = false }: { agent: boolean; wrote?: boolean }) => (
  <span className="by">{wrote ? "Written by the model" : agent ? "Chosen by the model" : "Added up by code"}</span>
);
