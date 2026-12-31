import { useContext, useEffect, useRef, useState, type ReactNode, type Ref } from "react";
import { get, post, type Answer, type Pack, type Run, type Section } from "./api";
import { how, latest, over, PURPOSE } from "./asking";
import { called, headed, holds, written, type Names } from "./cells";
import { AddingUp, Failure, Message } from "./messages";
import { Button, Field } from "./parts";
import { dayOf } from "./dates";
import { Answers, Limits } from "./Purpose";
import { Named } from "./SeeRows";
import { asText, Info, useAction } from "./shared";
import { Trace, type Step } from "./Trace";

const UNBROKEN = /^[-\d.]{1,16}$/; // an amount or a date: on two lines it reads as another one
const MOST = 500; // letters in one question
const SHOWN = 5; // questions under Asked before, until the rest is asked for

/** Something whose steps to open. With `event`, at the refusal that happened then. `change` is the
 * name of a change to the data, which has steps but is not something that was asked. */
export type Target = { id: string; event?: string; change?: string };
/** Asked for elsewhere on the page. `at` tells two requests for the same one apart. */
export type Wanted = Target & { at: number };

/** What is open. Each amount in it was added up for this look, and none came from the one before. */
type Open = {
  id: string; // the question's own steps
  run: Run | null; // what was asked, if that is still kept
  answer: Answer | null; // null: only its steps are kept
};

/** One question, its answer, how it was read, and what was asked before. The address says which
 * question it is, so a reload and Back come to the same one, worked out again. */
export function Ask({
  pack,
  changes,
  run,
  wanted,
  to,
  onOpen,
  onLook,
}: {
  pack: Pack;
  changes: number;
  run: string | null; // the question that is open
  wanted: Wanted | null; // which of its steps to show, if it was opened for those
  to: (run: Run) => string; // the address of something that was asked before
  onOpen: (run: string) => void;
  onLook: (pick: string) => Promise<void>; // has the agent look into it, and opens that
}) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState<Open | null>(null);
  const [before, setBefore] = useState<Run[] | "lost" | null>(null);
  const fresh = useRef<Answer | null>(null); // it has just come, so it is not worked out twice
  const newest = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const moves = useRef(false); // the keyboard goes to the answer once it is here
  const asking = useAction(); // a question on its way
  const opening = useAction(); // an address that was opened
  const busy = asking.busy || opening.busy;
  const names = useContext(Named);

  const list = () =>
    get<{ runs: Run[] }>("/api/runs").then(
      ({ runs }) => setBefore(runs),
      () => setBefore((was) => (Array.isArray(was) ? was : "lost")),
    );
  const load = () =>
    opening.act(async () => {
      const mine = ++newest.current;
      if (run === null) {
        setOpen(null);
        setText("");
        return;
      }
      const was = (await get<{ run: Run | null }>(`/api/runs/${encodeURIComponent(run)}`)).run;
      const next: Open = { id: run, run: was, answer: null };
      if (fresh.current?.run_id === run) next.answer = fresh.current;
      else if (was?.again) next.answer = await post<Answer>(`/api/runs/${encodeURIComponent(run)}/answer`, {}, false);
      fresh.current = null;
      if (mine !== newest.current) return; // something else was asked for since
      setOpen(next);
      setText(was?.kind === "question" ? was.input : "");
    });
  useEffect(() => {
    void load();
    void list();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run, changes]);
  useEffect(() => {
    if (!moves.current || !open) return;
    moves.current = false;
    heading.current?.focus();
  }, [open]);

  const go = (id: string) => {
    moves.current = true;
    onOpen(id);
  };
  const ask = (question: string) => asking.act(() => whole(question, {}, null));
  const whole = async (question: string, corrections: Record<string, string>, corrects: string | null) => {
    const body = { question, corrections, corrects };
    const answer = await post<Answer | { inquiry: { pick: string } } | { inquiry: null; told: string }>("/api/ask", body, false);
    if (answer.inquiry !== null) return onLook(answer.inquiry.pick);
    if ("told" in answer) return go(answer.told); // it is about the app itself
    // A change that was refused leaves the last good answer and reading in place.
    if (answer.error && corrects !== null) throw new Error(answer.error);
    fresh.current = answer;
    go(answer.run_id);
  };
  const none = run === null;
  const here = open?.id === run ? open : null; // not what was open before this one
  const steps = (id: string) => (
    <Steps id={id} changes={changes} wanted={wanted?.id === id ? wanted : null} />
  );
  const about = here?.run?.opens === PURPOSE ? pack.purpose : null;
  const declined = here?.run && !here.answer && over(here.run) ? here.run : null;
  const examples = [pack.wording.example, ...pack.wording.examples];
  const such = pack.purpose ? (
    <Answers purpose={pack.purpose} noModel={pack.no_model !== null} busy={busy} onAsk={(example) => void ask(example)} />
  ) : (
    <ul className="lines">
      {examples.map((example) => (
        <li key={example}>
          <Button className="link" busy={busy} onClick={() => void ask(example)}>
            {example}
          </Button>
        </li>
      ))}
    </ul>
  );
  return (
    <div className="question-page">
      <form
        className="row typed"
        onSubmit={(event) => {
          event.preventDefault();
          void ask(text);
        }}
      >
        <label>
          <span>{pack.wording.ask}</span>
          <input
            value={text}
            required
            maxLength={MOST}
            autoComplete="off"
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <Button className="main" busy={busy}>
          Ask
        </Button>
      </form>
      <Message note={asking.note ?? opening.note} />
      <p role="status" className="heard">
        {busy ? "Adding it up" : here ? spoken(here, names) : ""}
      </p>
      <AddingUp waiting={busy && !here && !none} />
      {none && (
        <section>
          <p>{pack.purpose ? pack.purpose.description : "Such as:"}</p>
          {such}
          {pack.purpose && <Limits limits={pack.purpose.limits} />}
          {pack.purpose === null && pack.inquirer !== null && (
            <p className="quiet">
              {pack.no_model === null
                ? "“Why” questions go to the agent, which takes longer."
                : "These need no model. “Why” questions say more once the model is on."}
            </p>
          )}
        </section>
      )}
      <div className="answered" aria-busy={busy}>
        {here?.answer && (
          <Whole
            key={here.answer.run_id}
            answer={here.answer}
            run={here.run}
            heading={heading}
            busy={busy}
            onCorrect={(fixes) =>
              void asking.act(() => whole(here.run?.input ?? text, { ...here.run?.corrections, ...fixes }, here.id))
            }
            onFirst={go}
            steps={steps(here.answer.run_id)}
          />
        )}
        {declined && (
          <>
            <div className="asks">
              <h2 ref={heading} tabIndex={-1}>
                Redoubt can’t answer that.
              </h2>
              {declined.missing.map((why) => (
                <p key={why}>{why}</p>
              ))}
            </div>
            {declined.instead !== null && (
              <>
                <p>You can ask this instead:</p>
                <div className="row">
                  <Button busy={busy} onClick={() => declined.instead !== null && void ask(declined.instead)}>
                    Ask “{declined.instead}”
                  </Button>
                </div>
              </>
            )}
            <section>
              <p>What it can answer:</p>
              {such}
              {pack.purpose && <Limits limits={pack.purpose.limits} />}
            </section>
            {steps(declined.id)}
          </>
        )}
        {here && about && (
          <>
            <div className="asks">
              <h2 ref={heading} tabIndex={-1}>
                This is what you can ask.
              </h2>
              <p>{about.description}</p>
            </div>
            <section>
              {such}
              <Limits limits={about.limits} />
            </section>
            {steps(here.id)}
          </>
        )}
        {here && !here.answer && !declined && !about && (
          <>
            <div className="asks">
              <h2 ref={heading} tabIndex={-1}>
                {wanted?.id === here.id && wanted.change !== undefined ? wanted.change : here.run?.input || "Every step"}
              </h2>
              <p>
                {here.run?.kind === "question"
                  ? "Its answer isn’t kept, and it can’t be worked out again from its words. These are its steps."
                  : "This isn’t a question. These are its steps."}
              </p>
            </div>
            <Steps id={here.id} changes={changes} wanted={wanted?.id === here.id ? wanted : null} opened />
          </>
        )}
      </div>
      <Before runs={before} here={run} to={to} />
    </div>
  );
}

/** The answer itself, for someone who hears the page rather than sees it. */
function spoken({ answer, run }: Open, names: Names): string {
  if (run?.opens === PURPOSE) return "This is what you can ask.";
  if (!answer) return run && over(run) ? `Not answered. ${run.missing.join(" ")}` : "";
  const only = single(answer);
  if (only !== null) return cellOf(names, answer, 0, only);
  return answer.table ? `${answer.table.rows.length} rows` : "Not answered.";
}

const Reads = () => (
  <div className="heading">
    <h3>How the question was read</h3>
    <Info about="reading" />
  </div>
);

const single = ({ table }: Answer) => {
  const row = table?.rows.length === 1 && table.columns.length === 1 ? table.rows[0] : undefined;
  return row ? row[0] : null;
};

/** One value of an answer. Where a model wrote the SQL there are no fields, and a column can be
 * named after something it isn't, so its amounts stay as they came. */
const cellOf = (names: Names, { fields, table }: Answer, at: number, cell: unknown) =>
  written(fields.length > 0 ? names : {}, table?.columns[at] ?? "", asText(cell));

/** The answer of the reader of whole questions, and each field it read. */
function Whole({
  answer,
  run,
  heading,
  busy,
  onCorrect,
  onFirst,
  steps,
}: {
  answer: Answer;
  run: Run | null;
  heading: Ref<HTMLHeadingElement>;
  busy: boolean;
  onCorrect: (fixes: Record<string, string>) => void;
  onFirst: (id: string) => void; // the same question, before this change
  steps: ReactNode;
}) {
  const names = useContext(Named);
  const { table, fields, missing, error, sql } = answer;
  const only = single(answer);
  const changed = Object.entries(run?.corrections ?? {});
  const asked = run?.input ?? "";
  const first = run?.corrects ?? null;
  const stated = fields.filter(({ source }) => source !== "default");
  const assumed = fields.filter(({ source }) => source === "default");
  const line = (field: Answer["fields"][number]) => (
    <Stated key={field.name} field={field} names={names} busy={busy} onCorrect={onCorrect} />
  );
  return (
    <>
      <div className="asks">
        <h2 ref={heading} tabIndex={-1}>
          {only !== null ? cellOf(names, answer, 0, only) : table ? asked : "Redoubt can’t answer that yet."}
        </h2>
        {only !== null && <p>{asked}</p>}
        {!table && !error && missing.length > 0 && (
          <>
            <p>Nothing was added up, because part of the question isn’t clear:</p>
            <ul>
              {missing.map((why, index) => (
                <li key={index}>{why}</li>
              ))}
            </ul>
          </>
        )}
        {changed.length > 0 && (
          <p className="quiet">
            You changed {changed.map(([name, value]) => `${called(names, name)} to ${holds(names, name, value)}`).join(", ")}.{" "}
            {first !== null && (
              <Button className="link" onClick={() => onFirst(first)}>
                See it before that
              </Button>
            )}
          </p>
        )}
        {table && <p className="quiet">{only !== null ? "Added up" : "Looked up"} by code. No model was used.</p>}
      </div>
      {error && <Failure title="There is no answer" why={error} />}
      {table && only === null && <Table answer={answer} table={table} />}
      <div className="read-as">
        {fields.length > 0 && (
          <section>
            <Reads />
            <ul className="lines">{stated.map(line)}</ul>
            {assumed.length > 0 && (
              <details>
                <summary>What it assumed</summary>
                <ul className="lines">{assumed.map(line)}</ul>
              </details>
            )}
            {sql && (
              <details>
                <summary>The query it made</summary>
                <pre>{sql}</pre>
              </details>
            )}
          </section>
        )}
        {steps}
      </div>
    </>
  );
}

const SOURCES: Record<string, string> = {
  question: "from your question",
  default: "assumed",
  correction: "changed by you",
};

/** One field of the reading. What it shows is a description and not something to edit, so a change
 * starts from an empty box. */
function Stated({
  field,
  names,
  busy,
  onCorrect,
}: {
  field: Answer["fields"][number];
  names: Names;
  busy: boolean;
  onCorrect: (fixes: Record<string, string>) => void;
}) {
  const [text, setText] = useState<string | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const name = called(names, field.name);
  return (
    <li>
      <div>
        <p className="label">{holds(names, field.name, field.value)}</p>
        <p className="quiet">
          {name}, {SOURCES[field.source] ?? field.source}
        </p>
        {text !== null && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              onCorrect({ [field.name]: text });
            }}
          >
            <Field name={`New value for ${name}`} help={field.help}>
              <input value={text} autoComplete="off" autoFocus required onChange={(event) => setText(event.target.value)} />
            </Field>
            <div className="row">
              <Button busy={busy}>Ask again with this</Button>
              <Button
                type="button"
                className="link"
                onClick={() => {
                  setText(null);
                  window.setTimeout(() => button.current?.focus());
                }}
              >
                Leave it
              </Button>
            </div>
          </form>
        )}
      </div>
      {text === null && (
        <Button ref={button} type="button" className="link" aria-label={`Change ${name}`} onClick={() => setText("")}>
          Change
        </Button>
      )}
    </li>
  );
}

function Table({ answer, table }: { answer: Answer; table: NonNullable<Answer["table"]> }) {
  const names = useContext(Named);
  if (table.rows.length === 0) return <p className="quiet">No rows matched.</p>;
  return (
    <div className="scroll">
      <table className={table.columns.length === 2 ? "pairs" : ""}>
        <thead>
          <tr>
            {table.columns.map((column) => (
              <th key={column}>{headed(names, column)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, at) => (
                <td key={at} className={UNBROKEN.test(asText(cell)) ? "unbroken" : undefined}>
                  {cellOf(names, answer, at, cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {answer.truncated && <p className="note bad">Only the first rows are shown.</p>}
    </div>
  );
}

/** The steps, for anyone who wants to see how it works. They wait behind a press, unless they are
 * what was asked for. */
function Steps({
  id,
  changes,
  wanted,
  opened = false,
}: {
  id: string;
  changes: number;
  wanted: Wanted | null;
  opened?: boolean;
}) {
  const [shows, setShows] = useState(opened || wanted !== null);
  const [count, setCount] = useState<number | null>(null);
  const [step, setStep] = useState<Step | null>(null);
  useEffect(() => {
    if (!wanted) return;
    const { event, change, at } = wanted;
    setShows(true);
    setStep({ type: change !== undefined ? "proposal" : event !== undefined ? "blocked" : "run_start", ts: event, at });
  }, [wanted]);
  return (
    <section className="taken">
      <details open={shows} onToggle={(event) => setShows(event.currentTarget.open)}>
        <summary>{count === null ? "The steps" : count === 1 ? "The one step" : `The ${count} steps`}</summary>
        <Trace
          run={{ id, kind: wanted?.change !== undefined ? "change" : "run" }}
          step={step}
          changes={changes}
          onRead={(sections: Section[]) => setCount(sections.reduce((sum, { events }) => sum + events.length, 0))}
        />
      </details>
      <p className="quiet">For anyone who wants to see how it works.</p>
    </section>
  );
}

/** The last questions, each with its address. No amount: that is worked out when one is opened. */
function Before({ runs, here, to }: { runs: Run[] | "lost" | null; here: string | null; to: (run: Run) => string }) {
  const [all, setAll] = useState(false);
  if (runs === null) return null;
  if (runs === "lost") return <p className="quiet">Your earlier questions can’t be read right now.</p>;
  const asked = latest(runs).filter(({ id }) => id !== here);
  const jobs = runs.filter(({ kind }) => kind === "job");
  const line = (run: Run) => (
    <li key={run.id}>
      <div>
        <p className="label">{run.input || "(no question)"}</p>
        <p className="quiet">
          {dayOf(run.at)}. {how(run)}
        </p>
      </div>
      <a href={to(run)} aria-label={`Open ${run.input}`}>
        Open
      </a>
    </li>
  );
  return (
    <section>
      <h3>Asked before</h3>
      {asked.length === 0 && <p className="quiet">{here === null ? "No questions yet." : "No other questions yet."}</p>}
      <ul className="lines">{asked.slice(0, all ? undefined : SHOWN).map(line)}</ul>
      {!all && asked.length > SHOWN && (
        <Button className="link" onClick={() => setAll(true)}>
          Show {asked.length - SHOWN} more
        </Button>
      )}
      {jobs.length > 0 && (
        <details>
          <summary>What else Redoubt ran for you</summary>
          <ul className="lines">{jobs.map(line)}</ul>
        </details>
      )}
    </section>
  );
}
