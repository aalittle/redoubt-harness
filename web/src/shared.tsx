import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Field as FieldOf, Outcome } from "./api";
import { filled, shown, startValue } from "./answers";
import docs from "./docs.json";
import type { Note } from "./messages";
import { handBack, started, type From } from "./handback";
import { isMeant } from "./meant";
import { choices, Field, List, OneOf } from "./parts";

export { filled };

const REPO = "https://github.com/aalittle/redoubt-harness/blob/main/";

/** What something is, and the document that explains it. */
export function Explained({ about }: { about: string }) {
  const entry = (docs as Record<string, { text: string; doc: string }>)[about];
  if (!entry) return null;
  return (
    <>
      <p>{entry.text}</p>
      <a href={REPO + entry.doc} target="_blank" rel="noreferrer">
        {entry.doc}
      </a>
    </>
  );
}

/** The "i" beside a figure or a step that needs explaining. What explains a page is in its `Ending`. */
export function Info({ about }: { about: string }) {
  return (
    <details className="info">
      <summary aria-label={`About ${about.replaceAll("_", " ")}`}>i</summary>
      <div>
        <Explained about={about} />
      </div>
    </details>
  );
}

/** The end of a page, in one closed line: what its figures leave out, and what explains the rest. */
export function Ending({ limits = [], about = [] }: { limits?: string[]; about?: string[] }) {
  if (limits.length + about.length === 0) return null;
  return (
    <details className="page-end">
      <summary>
        {limits.length === 0 ? "How this works" : about.length === 0 ? "What this leaves out" : "What this leaves out, and how it works"}
      </summary>
      {limits.length > 0 && (
        <ul>
          {limits.map((limit, index) => (
            <li key={index}>{limit}</li>
          ))}
        </ul>
      )}
      {about.map((one) => (
        <div key={one}>
          <Explained about={one} />
        </div>
      ))}
    </details>
  );
}

export function Heading({ about, children }: { about?: string; children: ReactNode }) {
  return (
    <div className="heading">
      <h2>{children}</h2>
      {about && <Info about={about} />}
    </div>
  );
}

/** The model on this computer can't be asked. What code adds up does not need it. */
export function NoModel({ why, fix }: { why: string; fix: string }) {
  return (
    <aside className="no-model">
      <p>
        <strong>There is no model to ask on this computer.</strong> The reason: {why}. Every total is still right,
        because code adds it up, and questions still work. You get no suggestions from a model, so you choose
        yourself.
      </p>
      <p>{fix}</p>
    </aside>
  );
}

/** For an answer after which the next question stands in the same place: a press that comes too soon
 * was meant for the one before. `stands` says which one is here now. */
export function useMeant(stands: string): () => boolean {
  const since = useRef(0);
  useEffect(() => {
    since.current = performance.now();
  }, [stands]);
  return () => isMeant(since.current, performance.now());
}

/** Runs one action at a time, and turns its result or error into a message. When it ends, the control
 * that started it has the keyboard again. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>(null);
  const from = useRef<From | null>(null);
  useEffect(() => {
    if (busy) return;
    // After the view has moved the keyboard, if it does. Some do that in a timer of their own.
    const timer = window.setTimeout(() => {
      handBack(from.current, document);
      from.current = null;
    });
    return () => window.clearTimeout(timer);
  }, [busy]);
  async function act(work: () => Promise<string | void>) {
    from.current = started(from.current, document);
    setBusy(true);
    setNote(null);
    try {
      const text = await work();
      if (text) setNote({ text, bad: false });
    } catch (error) {
      setNote({ text: error instanceof Error ? error.message : String(error), bad: true });
    } finally {
      setBusy(false);
    }
  }
  return { busy, note, act, clear: () => setNote(null) };
}

export function Fields({
  fields,
  values,
  onChange,
}: {
  fields: FieldOf[];
  values: Record<string, string>;
  onChange: (values: Record<string, string>) => void;
}) {
  return fields.filter((field) => shown(field, fields, values)).map((field) => {
    const value = values[field.name] ?? startValue(field);
    const change = (next: string) => onChange({ ...values, [field.name]: next });
    if (field.details.length > 0) {
      const all = field.options.map((name, at) => ({ value: name, label: name, detail: field.details[at] ?? "" }));
      return <OneOf key={field.name} legend={field.label} value={value} options={all} onChoose={change} />;
    }
    return (
      <Field key={field.name} name={field.label} help={field.help}>
        {field.options.length > 0 ? (
          <List name={field.label} value={value} options={choices(field.options, field.sections)} onChoose={change} />
        ) : (
          <input
            value={value}
            required={field.required}
            placeholder={field.example || undefined}
            autoComplete="off"
            onChange={(e) => change(e.target.value)}
          />
        )}
      </Field>
    );
  });
}

/** Any value as plain text. React escapes it, so markup in the data is shown, never run. */
export function asText(value: unknown): string {
  if (value === null || value === undefined) return "–";
  return typeof value === "object" ? JSON.stringify(value, null, 2) : String(value);
}

export { when } from "./dates";
export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
/** What came of a change that was approved. */
export const done = (outcome: Outcome) =>
  outcome.status === "already" ? outcome.message : `Done: ${plural(outcome.changes, "row")} changed.`;
/** "add_rule" as "Add rule". */
export const sentence = (text: string) => {
  const words = text.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};
