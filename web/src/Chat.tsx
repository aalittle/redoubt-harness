import { useCallback, useEffect, useRef, useState } from "react";
import { get, getQuietly, post, type Asked, type Outcome, type Proposal } from "./api";
import { lands } from "./handback";
import { Earlier } from "./Earlier";
import { Failure, Loading, Message } from "./messages";
import { Button, Tick } from "./parts";
import { ModelProgress } from "./Progress";
import { asText, plural, useAction } from "./shared";
import type { Subject } from "./subject";

const PATH = "/api/chat";
const EVERY = 700; // milliseconds between looks while the model works
const MOST = 1000; // letters in what a person types
const NEAR = 80; // px from the end that still counts as reading the end

type Step = {
  kind: "query" | "check" | "skill" | "change" | "again";
  label: string;
  sql: string;
  table: { columns: string[]; rows: unknown[][] } | null;
  truncated: boolean;
  error: string;
  app: string; // what the other app is called, if it looked there
};
type Turn = {
  asked: string;
  app: { name: string; called: string }; // the one it was put to
  about: string; // the row or the page that it is about
  at: string;
  steps: Step[];
  answer: string;
  change: Proposal | null; // it waits for a yes or a no
  decided: "saved" | "not saved" | "undone" | null;
  undo: { form: string; change: string } | null; // how to take back what was saved
  was: string; // the change in a line
  problem: string;
  notices: string[];
  run_id: string | null;
  working: boolean;
};
type Shown = {
  id: string; // of the conversation that is open, which is one for all apps
  app: string; // the name of the one that the next question is put to
  turns: Turn[];
  busy: boolean;
  no_model: string | null;
  examples: string[];
  others: { name: string; called: string }[]; // the other apps that it can look in
  tables: string[];
  skills: { name: string; about: string }[];
};

const DECIDED = { saved: "Saved.", "not saved": "Not saved.", undone: "Undone. It is as it was before." };

/** What a screen reader hears once a turn has ended. */
const heard = ({ answer, change, was, problem }: Turn) =>
  change ? `A change waits for you: ${was}` : problem ? `There is no answer. ${problem}` : answer;

/** The conversation beside every page, where the model decides what to look up. It stays while the
 * page changes, and is only hidden when closed, so nothing typed is lost. What the model did stands
 * above each answer, because the answer itself is the model's own words. */
export function Chat({
  open,
  over,
  owner,
  fix,
  fresh,
  text,
  onText: setText,
  page,
  about,
  onAbout,
  onAsked,
  onHide,
  onSteps,
  onChanged,
}: {
  open: boolean;
  over: boolean; // it lies over the page, and nothing else can be reached
  owner: boolean;
  fix: string; // what to do when there is no model
  fresh: string; // changes when something elsewhere may have decided on a change
  text: string; // what is typed, which stays when the app changes
  onText: (to: string | ((now: string) => string)) => void;
  page: Subject | null; // the page that is open, if it can be asked about
  about: Subject | null; // what the next question is about
  onAbout: (about: Subject | null) => void;
  onAsked: (about: Subject) => void; // it went with a question. Another can have been chosen since
  onHide: () => void;
  onSteps: (run: string, app: string | null) => void; // null: they are in the app that is open
  onChanged: () => void;
}) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [stopping, setStopping] = useState(false);
  const [listing, setListing] = useState(false); // the earlier chats stand here instead
  const [ticks, setTicks] = useState<{ chat: string; apps: string[] } | null>(null); // the other apps, once one was ticked or not
  const [told, setTold] = useState(""); // for a screen reader
  const { busy, note, act, clear } = useAction();
  const field = useRef<HTMLTextAreaElement>(null);
  const talk = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true); // the person reads the end, so it may move along
  const load = useCallback(async () => setShown(await get<Shown>(PATH)), []);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);

  const turns = shown?.turns ?? [];
  const last = turns.at(-1);
  const working = last?.working ?? false;
  const others = shown?.others ?? [];
  const ticked = ticks !== null && ticks.chat === shown?.id ? ticks.apps : null; // not for another chat
  // Nobody has chosen yet: those that this chat has looked in, so that it goes on as it was.
  const looked = new Set(turns.flatMap(({ app, steps }) => [app.called, ...steps.map((step) => step.app)]));
  const also = others.filter(({ name, called }) => (ticked ? ticked.includes(name) : looked.has(called))).map(({ name }) => name);
  const waits = last?.change; // its button is the main one then, and not Send
  useEffect(() => {
    const gone = new AbortController();
    const look = () =>
      void getQuietly(PATH, gone.signal).then((reply) => setShown(reply as Shown)).catch(() => undefined);
    if (!working) {
      setStopping(false);
      look(); // a change in it can be decided in To do as well
      return () => gone.abort();
    }
    const timer = window.setInterval(look, EVERY);
    return () => {
      gone.abort();
      window.clearInterval(timer);
    };
  }, [working, fresh]);

  const worked = useRef(false);
  const asked = useRef<Subject | null>(null); // what the last question was about
  const back = useRef<Subject | null>(null); // put above the field again, and not by a press
  useEffect(() => {
    if (worked.current && !working && last) setTold(heard(last));
    if (!working && last && asked.current) {
      // A turn that came to nothing is not in the conversation, so the next question needs this again.
      if (last.problem && !about) {
        back.current = asked.current;
        onAbout(asked.current);
      }
      asked.current = null;
    }
    if (working) setTold("");
    worked.current = working;
  }, [working, last]);

  // What is new is at the end. Someone who reads further back is left where they are.
  const steps = last?.steps.length ?? 0;
  useEffect(() => {
    const box = talk.current;
    if (!box || !open || !atEnd.current) return;
    const answer = working ? null : box.querySelector<HTMLElement>(".turns > li:last-child > .replied");
    box.scrollTop = box.scrollHeight;
    // Of a long answer the beginning is what they read first.
    if (answer && answer.offsetTop < box.scrollTop) box.scrollTop = answer.offsetTop - 12;
  }, [turns.length, working, steps, open, listing]);

  // A row was put here from the page, and a question about it comes next.
  useEffect(() => {
    if (!about || about === back.current) return; // that one takes the keyboard from nobody
    setListing(false);
    const timer = window.setTimeout(() => field.current?.focus()); // the list stood in its place
    return () => window.clearTimeout(timer);
  }, [about]);

  const say = (typed: string, on: Subject | null) =>
    act(async () => {
      atEnd.current = true;
      try {
        await post(PATH, { text: typed, chat: shown?.id ?? null, about: on && { screen: on.screen, pick: on.pick, row: on.row }, others: also }, false);
      } catch (error) {
        await load().catch(() => undefined); // another tab can have opened another chat
        throw error;
      }
      asked.current = on;
      if (on) onAsked(on); // the questions after it have it from the conversation
      // Only once it was taken, so that a refusal loses nothing. An example isn't what stands there.
      setText((now) => (now === typed ? "" : now));
      await load();
    });
  /** Another conversation, and the keyboard in its field. */
  const other = (what: "new" | "open", body: { id?: string }) =>
    act(async () => {
      await post(`${PATH}/${what}`, body, false);
      asked.current = null;
      atEnd.current = true;
      await load();
      setListing(false);
      window.setTimeout(() => field.current?.focus());
    });
  const decide = (path: () => Promise<string>, action: "approve" | "reject") =>
    act(async () => {
      try {
        await post<Outcome>(`/api/proposals/${await path()}/${action}`);
      } finally {
        await load();
        onChanged();
      }
    });
  /** The app that a question was put to, if that isn't the one that is open. */
  const elsewhere = ({ app }: Turn) => (app.name === shown?.app ? null : app);
  /** The form is one of the app that the change was made in. */
  const undo = ({ form, change }: { form: string; change: string }, app?: string) =>
    decide(async () => (await post<Asked>(`${app ? `/api/apps/${app}` : "/api"}/forms/${form}`, { values: { change } })).proposal, "approve");
  /** The button that was pressed goes away, and typing is what comes next. */
  const choose = (what: Subject | null) => {
    onAbout(what);
    field.current?.focus();
  };
  const none = shown?.no_model ?? null;
  const send = () => {
    if (text.trim() === "" || busy || working) return;
    void say(text, about);
  };

  return (
    <aside
      id="chat"
      className="talk"
      aria-labelledby="chat-name"
      hidden={!open}
      onKeyDown={(event) => {
        if (event.key === "Escape" && over && !event.defaultPrevented) onHide();
      }}
    >
      <div className="talk-top">
        <h2 id="chat-name">Chat</h2>
        <Button
          className="link"
          aria-expanded={listing}
          busy={busy}
          off={working ? "" : false}
          onClick={() => {
            clear();
            setListing(!listing);
          }}
        >
          Earlier chats
        </Button>
        {(turns.length > 0 || listing) && (
          <Button className="link" busy={busy} off={working ? "" : false} onClick={() => void other("new", {})}>
            New chat
          </Button>
        )}
        <Button className="link" onClick={onHide}>
          Hide the chat
        </Button>
      </div>
      <div
        ref={talk}
        className="talk-said"
        onScroll={({ currentTarget: box }) => {
          atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR;
        }}
      >
        {listing && (
          <Earlier open={shown?.id ?? null} several={others.length > 0} busy={busy} act={act} onOpen={(id) => void other("open", { id })} onGone={load} />
        )}
        {!listing && shown === null && (busy ? <Loading what="Opening the chat." /> : <Button onClick={() => void act(load)}>Try again</Button>)}
        {!listing && shown !== null && turns.length === 0 && (
          <section className="talk-start">
            <h3>Ask anything.</h3>
            <p>
              The model on this computer decides what to look up, and answers in its own words. You see each query and
              what came back. It changes nothing unless you say yes.
            </p>
            {none === null && shown.examples.length > 0 && (
              <ul>
                {shown.examples.map((example) => (
                  <li key={example}>
                    <Button className="link" busy={busy} onClick={() => void say(example, null)}>
                      {example}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
            {shown.skills.length > 0 && (
              <details>
                <summary>What it has to work with</summary>
                <p>It can follow these ways of working:</p>
                <ul>
                  {shown.skills.map(({ name, about }) => (
                    <li key={name}>{about}</li>
                  ))}
                </ul>
              </details>
            )}
          </section>
        )}
        <ol className="turns" hidden={listing}>
          {turns.map((turn) => (
            <li key={turn.at} {...lands(turn.at)}>
              <p className="said">
                <span className="heard">You: </span>
                {turn.asked}
                {turn.about && <span className="quiet">About {turn.about}</span>}
              </p>
              {turn.steps.map((step, index) => (
                <Did key={index} step={step} app={elsewhere(turn)?.called ?? ""} />
              ))}
              {turn.working && (
                <ModelProgress step="Answer" doing="The model is working on it." stopping={stopping ? "It stops after this step." : null}>
                  <Button
                    busy={stopping}
                    onClick={() => {
                      setStopping(true);
                      void act(async () => {
                        try {
                          await post(`${PATH}/stop`, {}, false);
                        } catch (error) {
                          setStopping(false); // it goes on, so it can be pressed again
                          throw error;
                        }
                      });
                    }}
                  >
                    Stop
                  </Button>
                </ModelProgress>
              )}
              {turn.answer && <p className="replied">{turn.answer}</p>}
              {turn.change && (
                <Waits change={turn.change} main={over && turn.change === waits} busy={busy} owner={owner} onDecide={(action) => void decide(async () => (turn.change as Proposal).id, action)} />
              )}
              {turn.decided && (
                <p className="settled">
                  <span>
                    {DECIDED[turn.decided]} <span className="quiet">{turn.was}</span>
                  </span>
                  {turn.undo && (
                    <Button className="link" busy={busy} onClick={() => void undo(turn.undo as { form: string; change: string }, elsewhere(turn)?.name)}>
                      Undo<span className="heard">: {turn.was}</span>
                    </Button>
                  )}
                </p>
              )}
              {turn.problem && <Failure title="There is no answer" why={turn.problem} />}
              {turn.notices.map((one) => (
                <p key={one} className="quiet">
                  {one}
                </p>
              ))}
              {!turn.working && turn.run_id && (
                <p className="quiet">
                  {turn.answer && (turn.steps.some(({ table }) => table) ? "The model’s own words. Check them against the rows above. " : turn.about ? "The model’s own words, from what stands there. It looked nothing else up. " : "The model’s own words. It looked nothing up. ")}
                  <Button className="link" onClick={() => onSteps(turn.run_id as string, elsewhere(turn)?.name ?? null)}>
                    See every step
                  </Button>
                </p>
              )}
            </li>
          ))}
        </ol>
      </div>
      <p role="status" className="heard">
        {told}
      </p>
      <div className="talk-next">
        <Message note={note} />
        {listing ? null : none !== null ? (
          <p className="no-model">
            <strong>There is no model to chat with on this computer.</strong> The reason: {none}. {fix}
          </p>
        ) : (
          <form
            className="typed"
            onSubmit={(event) => {
              event.preventDefault();
              send();
            }}
          >
            {(about ?? page) && (
              <p className="talk-about">
                {about ? (
                  <>
                    <span>About {about.label}</span>
                    <Button type="button" className="link" busy={busy} onClick={() => choose(null)}>
                      Take it off<span className="heard">: {about.label}</span>
                    </Button>
                  </>
                ) : (
                  <Button type="button" className="link" busy={busy} onClick={() => choose(page)}>
                    Ask about this page
                  </Button>
                )}
              </p>
            )}
            <label>
              <span>{turns.length === 0 ? "Your question" : "What next?"}</span>
              <textarea
                ref={field}
                value={text}
                rows={2}
                maxLength={MOST}
                onChange={(event) => {
                  setText(event.target.value);
                  if (note) clear();
                }}
                onKeyDown={(event) => {
                  if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
                  event.preventDefault();
                  if (!event.repeat) send();
                }}
              />
            </label>
            <Button className={over && !waits ? "main" : undefined} busy={busy} off={working || text.trim() === "" ? "" : false}>
              Send
            </Button>
            {others.length > 0 && (
              <fieldset className="talk-also">
                <legend>Also look in</legend>
                {others.map(({ name, called }) => (
                  <Tick
                    key={name}
                    label={called}
                    on={also.includes(name)}
                    onTick={(on) => shown && setTicks({ chat: shown.id, apps: on ? [...also, name] : also.filter((one) => one !== name) })}
                  />
                ))}
              </fieldset>
            )}
          </form>
        )}
      </div>
    </aside>
  );
}

/** A change that the model proposed. Nothing is saved until a person says so. */
function Waits({
  change,
  main,
  busy,
  owner,
  onDecide,
}: {
  change: Proposal;
  main: boolean; // nothing else in the window has the strongest button
  busy: boolean;
  owner: boolean;
  onDecide: (action: "approve" | "reject") => void;
}) {
  return (
    <section className="talk-waits" aria-label="A change that waits for you">
      <h3>Save this?</h3>
      <dl>
        {change.summary.map(([name, value], index) => (
          <div key={index}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {owner && (
        <div className="row">
          <Button className={main ? "main" : undefined} busy={busy} onClick={() => onDecide("approve")}>
            Save it
          </Button>
          <Button busy={busy} onClick={() => onDecide("reject")}>
            Don’t save it
          </Button>
        </div>
      )}
    </section>
  );
}

/** One thing that the model did: closed it is one line, and open it has the query and its rows.
 * `app` is what the app of the question is called, if that isn't the one that is open. */
function Did({ step, app }: { step: Step; app: string }) {
  if (step.kind === "change") return null; // the card says it
  if (step.kind === "skill") return <p className="did">Followed the way of working “{step.label}”</p>;
  if (step.kind === "again") return <p className="did">{step.label} Redoubt asked it to go on.</p>;
  const rows = step.table?.rows ?? [];
  const where = step.app || app;
  return (
    <details className="did">
      <summary>
        {step.kind === "check" ? "Worked out" : "Looked up"}{where && ` in ${where}`}: {step.label}
        <span className="quiet"> {step.error ? (step.sql ? "The database refused it" : "It did not work") : rows.length === 0 ? "Nothing found" : plural(rows.length, "row")}</span>
      </summary>
      {step.sql && <pre>{step.sql}</pre>}
      {step.error && <p className="note bad">{step.error}</p>}
      {step.table && rows.length > 0 && (
        <div className="scroll" tabIndex={0} role="group" aria-label={`Rows: ${step.label}`}>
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
