import { useCallback, useEffect, useRef, useState } from "react";
import { get, getQuietly, post, type Outcome, type Proposal } from "./api";
import { Failure, Loading, Message } from "./messages";
import { Button } from "./parts";
import { ModelProgress } from "./Progress";
import { asText, plural, useAction } from "./shared";

const PATH = "/api/chat";
const EVERY = 700; // milliseconds between looks while the model works
const MOST = 1000; // letters in what a person types

type Step = {
  kind: "query" | "skill" | "change";
  label: string;
  sql: string;
  table: { columns: string[]; rows: unknown[][] } | null;
  truncated: boolean;
  error: string;
};
type Turn = {
  asked: string;
  at: string;
  steps: Step[];
  answer: string;
  change: Proposal | null; // it waits for a yes or a no
  decided: "saved" | "not saved" | null;
  was: string; // the change in a line, once it is decided
  problem: string;
  notices: string[];
  run_id: string | null;
  working: boolean;
};
type Shown = {
  turns: Turn[];
  busy: boolean;
  no_model: string | null;
  examples: string[];
  tables: string[];
  skills: { name: string; about: string }[];
};

/** An open conversation, where the model decides what to look up. A prototype: what it did stands
 * above each answer, because the answer itself is the model's own words. */
export function Chat({ owner, onSteps, onChanged }: { owner: boolean; onSteps: (run: string) => void; onChanged: () => void }) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [text, setText] = useState("");
  const [stopping, setStopping] = useState(false);
  const { busy, note, act } = useAction();
  const end = useRef<HTMLDivElement>(null);
  const load = useCallback(async () => setShown(await get<Shown>(PATH)), []);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
  const turns = shown?.turns ?? [];
  const working = turns.at(-1)?.working ?? false;
  const waits = turns.at(-1)?.change; // its button is the main one then, and not Send
  useEffect(() => {
    if (!working) {
      setStopping(false);
      return;
    }
    const gone = new AbortController();
    const timer = window.setInterval(
      () => void getQuietly(PATH, gone.signal).then((reply) => setShown(reply as Shown)).catch(() => undefined),
      EVERY,
    );
    return () => {
      gone.abort();
      window.clearInterval(timer);
    };
  }, [working]);
  // What is new is at the end. Only when a turn begins or ends, so that a person can read back.
  useEffect(() => {
    if (turns.length > 0) end.current?.scrollIntoView({ block: "end" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [turns.length, working]);

  const say = (typed: string) =>
    act(async () => {
      await post(PATH, { text: typed }, false);
      setText(""); // only once it was taken, so that a refusal loses nothing
      await load();
    });
  const decide = (change: Proposal, action: "approve" | "reject") =>
    act(async () => {
      try {
        await post<Outcome>(`/api/proposals/${change.id}/${action}`);
      } finally {
        await load();
        onChanged();
      }
    });
  if (!shown) return <div className="chat">{busy ? <Loading what="Opening the chat." /> : <Message note={note} />}</div>;
  return (
    <div className="chat">
      {turns.length === 0 && (
        <section className="chat-start">
          <h2>Ask anything.</h2>
          <p>
            The model on this computer decides what to look up, and answers in its own words. You see each query and what
            came back. It can’t change anything unless you say yes.
          </p>
          <ul className="lines">
            {shown.examples.map((example) => (
              <li key={example}>
                <Button className="link" busy={busy} onClick={() => void say(example)}>
                  {example}
                </Button>
              </li>
            ))}
          </ul>
          {shown.skills.length > 0 && (
            <details>
              <summary>What it has to work with</summary>
              <p>It can read {shown.tables.join(", ")}. It can follow these skills:</p>
              <ul>
                {shown.skills.map(({ name, about }) => (
                  <li key={name}>
                    <strong>{name}</strong>: {about}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
      <ol className="turns">
        {turns.map((turn) => (
          <li key={turn.at}>
            <p className="said">
              <span className="heard">You: </span>
              {turn.asked}
            </p>
            {turn.steps.map((step, index) => (
              <Did key={index} step={step} />
            ))}
            {turn.working && (
              <ModelProgress step="Answer" doing="The model is working on it." stopping={stopping ? "It stops after this step." : null}>
                <Button
                  busy={stopping}
                  onClick={() => {
                    setStopping(true);
                    void act(async () => void (await post(`${PATH}/stop`, {}, false)));
                  }}
                >
                  Stop
                </Button>
              </ModelProgress>
            )}
            {turn.answer && <p className="replied">{turn.answer}</p>}
            {turn.change && (
              <section className="card" aria-label="A change that waits for you">
                <h3>Save this?</h3>
                <dl>
                  {turn.change.summary.map(([name, value], index) => (
                    <div key={index}>
                      <dt>{name}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
                {owner && (
                  <div className="row">
                    <Button className={turn.change === waits ? "main" : undefined} busy={busy} onClick={() => void decide(turn.change as Proposal, "approve")}>
                      Save it
                    </Button>
                    <Button busy={busy} onClick={() => void decide(turn.change as Proposal, "reject")}>
                      Don’t save it
                    </Button>
                  </div>
                )}
              </section>
            )}
            {turn.decided && <p>{turn.decided === "saved" ? `Saved. ${turn.was}` : `Not saved. ${turn.was}`}</p>}
            {turn.problem && <Failure title="There is no answer" why={turn.problem} />}
            {turn.notices.map((one) => (
              <p key={one} className="quiet">
                {one}
              </p>
            ))}
            {!turn.working && turn.run_id && (
              <p className="quiet">
                {turn.answer && (turn.steps.some(({ table }) => table) ? "The model’s own words. Check them against the rows above. " : "The model’s own words. It looked nothing up. ")}
                <Button className="link" onClick={() => onSteps(turn.run_id as string)}>
                  See every step
                </Button>
              </p>
            )}
          </li>
        ))}
      </ol>
      <div className="composer">
        <Message note={note} />
        {shown.no_model !== null && <p className="note bad">No model can answer: {shown.no_model}</p>}
        <form
          className="row typed"
          onSubmit={(event) => {
            event.preventDefault();
            void say(text);
          }}
        >
          <label>
            <span>{turns.length === 0 ? "Your question" : "What next?"}</span>
            <input value={text} required maxLength={MOST} autoComplete="off" onChange={(event) => setText(event.target.value)} />
          </label>
          <Button className={waits ? undefined : "main"} busy={busy || working}>
            Send
          </Button>
          {turns.length > 0 && (
            <Button
              type="button"
              busy={busy || working}
              onClick={() => void act(async () => void (await post(`${PATH}/new`, {}, false).then(load)))}
            >
              New chat
            </Button>
          )}
        </form>
      </div>
      <div ref={end} />
    </div>
  );
}

/** One thing that the model did: closed it is one line, and open it has the query and its rows. */
function Did({ step }: { step: Step }) {
  if (step.kind === "skill") return <p className="did">Followed the skill {step.label}</p>;
  if (step.kind === "change") return null; // the card says it
  const rows = step.table?.rows ?? [];
  return (
    <details className="did">
      <summary>
        Looked up: {step.label}
        <span className="quiet"> {step.error ? "The database refused it" : rows.length === 0 ? "Nothing found" : plural(rows.length, "row")}</span>
      </summary>
      <pre>{step.sql}</pre>
      {step.error && <p className="note bad">{step.error}</p>}
      {step.table && rows.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {step.table.columns.map((column, at) => (
                  <th key={at}>{column.replaceAll("_", " ")}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index}>
                  {row.map((cell, at) => (
                    <td key={at}>{asText(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {step.truncated && <p className="note bad">Only the first rows are shown.</p>}
        </div>
      )}
    </details>
  );
}
