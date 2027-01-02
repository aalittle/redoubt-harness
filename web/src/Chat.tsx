import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { get, getQuietly, post, type Asked, type Outcome, type Proposal } from "./api";
import { lands } from "./handback";
import type { App } from "./Apps";
import { Earlier, Latest } from "./Earlier";
import { Failure, Loading, Message } from "./messages";
import { Button, Tick } from "./parts";
import { CHAT, read, remark, sent, step as goTo } from "./places";
import { ModelProgress } from "./Progress";
import { asText, plural, useAction } from "./shared";
import type { Subject } from "./subject";
import { STEPS } from "./views";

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
  opens: { app: { name: string; called: string }; screen: string; pick: string | null; button: string }[]; // the pages that have what it looked up
  next: string[]; // what people often ask after it
  run_id: string | null;
  working: boolean;
};
type Shown = {
  id: string; // of the conversation that is open, which is one for all apps
  app: string; // the name of the one that the next question is put to
  turns: Turn[];
  busy: boolean;
  no_model: string | null;
  model_fix: string; // what to do about that
  examples: string[];
  others: { name: string; called: string }[]; // the other apps that it can look in
  tables: string[];
  skills: { name: string; about: string }[];
};

const DECIDED = { saved: "Saved.", "not saved": "Not saved.", undone: "Undone. It is as it was before." };

/** What a screen reader hears once a turn has ended. */
const heard = ({ answer, change, was, problem }: Turn) =>
  change ? `A change waits for you: ${was}` : problem ? `There is no answer. ${problem}` : answer;

/** What the chat has when it stands on a page of its own, where no app is open. */
export type Alone = {
  apps: App[]; // those that can be asked about, as in the bar
  from: string; // the app that the person came from, which a first chat uses
  who: ReactNode; // who uses the page
  banner: ReactNode;
};

/** The conversation beside every page, or `alone` on one of its own, where the model decides what to look up. It stays while the
 * page changes, and is only hidden when closed, so nothing typed is lost. What the model did stands
 * above each answer, because the answer itself is the model's own words. */
export function Chat({
  open,
  over,
  owner,
  fresh,
  text,
  onText: setText,
  page,
  about,
  onAbout,
  onAsked,
  onHide,
  onPlace,
  onChanged,
  onWaiting,
  alone,
}: {
  open: boolean;
  over: boolean; // it lies over the page, and nothing else can be reached
  owner: boolean;
  fresh: string; // changes when something elsewhere may have decided on a change
  text: string; // what is typed, which stays when the app changes
  onText: (to: string | ((now: string) => string)) => void;
  page: Subject | null; // the page that is open, if it can be asked about
  about: Subject | null; // what the next question is about
  onAbout: (about: Subject | null) => void;
  onAsked: (about: Subject) => void; // it went with a question. Another can have been chosen since
  onHide: () => void;
  onPlace: (app: string | null, screen: string, pick: string | null) => void; // null: in the app that is open
  onChanged: () => void;
  onWaiting: () => void; // a turn ended with a change that waits
  alone?: Alone;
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
  const turns = shown?.turns ?? [];
  // Alone: the apps that it may use. Once nobody chose, those that this chat has used.
  const chosen = ticks !== null && ticks.chat === shown?.id ? ticks.apps : null; // not for another chat
  const can = alone ? (chosen ?? used(turns, alone)) : [];
  // The one that the question is put to. Only there can a change be proposed, so one with changes goes first.
  const put = alone && (alone.apps.find(({ name, changes }) => changes && can.includes(name))?.name ?? can[0] ?? alone.from);
  const path = put ? `/api/apps/${put}/chat` : PATH;
  const load = useCallback(async () => setShown(await get<Shown>(path)), [path]);
  const wanted = useRef(alone ? (read()?.screen ?? null) : null); // the chat that the address names, until it is open
  useEffect(() => {
    void act(async () => {
      const now = await get<Shown>(path);
      setShown(now);
      const id = wanted.current;
      if (!id) return;
      try {
        if (now.id === id) return; // it is open already, and while it answers no chat can be opened
        await post(`${PATH}/open`, { id }, false);
        await load();
      } finally {
        wanted.current = null; // it is open now, or gone
        setAddressed((n) => n + 1);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const last = turns.at(-1);
  const working = last?.working ?? false;
  const others = shown?.others ?? [];
  const several = alone ? alone.apps.length > 1 : others.length > 0; // or nothing has to say which app
  // Nobody has chosen yet: those that this chat has looked in, so that it goes on as it was.
  const looked = new Set(turns.flatMap(({ app, steps }) => [app.called, ...steps.map((step) => step.app)]));
  const also = alone
    ? can.filter((name) => name !== put)
    : others.filter(({ name, called }) => (chosen ? chosen.includes(name) : looked.has(called))).map(({ name }) => name);
  const waits = last?.change; // its button is the main one then, and not Send
  useEffect(() => {
    const gone = new AbortController();
    const look = () =>
      void getQuietly(path, gone.signal).then((reply) => setShown(reply as Shown)).catch(() => undefined);
    if (!working) {
      setStopping(false);
      look(); // a change in it can be decided in Review as well
      return () => gone.abort();
    }
    const timer = window.setInterval(look, EVERY);
    return () => {
      gone.abort();
      window.clearInterval(timer);
    };
  }, [working, fresh, path]);

  // Typing is what this page is for. On a phone the keyboard would hide the answer.
  const ready = alone !== undefined && shown !== null;
  useEffect(() => {
    if (ready && window.matchMedia("(min-width: 960px)").matches) field.current?.focus();
  }, [ready]);

  // Alone, the address has the chat that is open, so that Back, a reload and a bookmark lead to it.
  const [addressed, setAddressed] = useState(0);
  const [id, kept] = [shown?.id ?? null, turns.length > 0];
  useEffect(() => {
    if (!alone || id === null || wanted.current) return;
    const now = read()?.screen ?? null;
    if (kept && now !== id) (now === null || turned.current ? remark : goTo)({ screen: id, part: null });
    if (!kept && now !== null) {
      History.prototype.pushState.call(window.history, null, "", CHAT);
      sent(); // the page did this itself, so that Back to the last chat counts as a change
    }
    turned.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, kept, addressed]);
  const turned = useRef(false); // Back or a link named a chat, so the address is not a new step
  const opening = useRef<(id: string) => void>(() => undefined);
  useEffect(() => {
    if (!alone) return;
    const follow = () => {
      const named = sent() ? (read()?.screen ?? null) : null;
      if (named) opening.current(named);
    };
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const worked = useRef(false);
  const asked = useRef<Subject | null>(null); // what the last question was about
  const back = useRef<Subject | null>(null); // put above the field again, and not by a press
  useEffect(() => {
    if (worked.current && !working && last) {
      setTold(heard(last));
      if (last.change) onWaiting();
    }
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
        await post(path, { text: typed, chat: shown?.id ?? null, about: on && { screen: on.screen, pick: on.pick, row: on.row }, others: also }, false);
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
      const keep = alone && what === "new" ? can : null; // a new one goes on with the same apps
      asked.current = null;
      atEnd.current = true;
      setTold(""); // that was the last chat's
      const now = await get<Shown>(path);
      setShown(now);
      if (keep) setTicks({ chat: now.id, apps: keep });
      setListing(false);
      window.setTimeout(() => field.current?.focus());
    });
  opening.current = (id) => {
    if (id === shown?.id) return;
    turned.current = true;
    void other("open", { id }).finally(() => setAddressed((n) => n + 1)); // it can be gone
  };
  const decide = (change: () => Promise<string>, action: "approve" | "reject") =>
    act(async () => {
      try {
        await post<Outcome>(`/api/proposals/${await change()}/${action}`);
      } finally {
        await load();
        onChanged();
      }
    });
  /** The app that a question was put to, if that isn't the one that is open. */
  const elsewhere = ({ app }: Pick<Turn, "app">) => (!alone && app.name === shown?.app ? null : app);
  /** The form is one of the app that the change was made in. */
  const undo = ({ form, change }: { form: string; change: string }, app?: string) =>
    decide(async () => (await post<Asked>(`${app ? `/api/apps/${app}` : "/api"}/forms/${form}`, { values: { change } })).proposal, "approve");
  /** The button that was pressed goes away, and typing is what comes next. */
  const choose = (what: Subject | null) => {
    onAbout(what);
    field.current?.focus();
  };
  const none = shown?.no_model ?? null;
  const nowhere = alone !== undefined && can.length === 0; // no app is ticked
  const changing = owner && alone?.apps.find(({ name, changes }) => changes && name === put)?.called;
  const unused = alone?.apps.filter(({ name }) => !can.includes(name)).map(({ called }) => called) ?? [];
  const send = () => {
    if (text.trim() === "" || busy || working || nowhere) return;
    void say(text, about);
  };

  const all = (
    <Button
      className={alone ? "chats-all link" : "link"}
      aria-expanded={listing}
      busy={busy}
      off={working ? "" : false}
      onClick={() => {
        clear();
        setListing(!listing);
      }}
    >
      All chats
    </Button>
  );
  const another = (alone || turns.length > 0 || listing) && (
    <Button className={alone ? "chats-new" : "link"} busy={busy} off={working ? "" : false} onClick={() => void other("new", {})}>
      New chat
    </Button>
  );
  const body = (
    <>
      <div
        ref={talk}
        className="talk-said"
        onScroll={({ currentTarget: box }) => {
          atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR;
        }}
      >
        {listing && (
          <Earlier open={shown?.id ?? null} several={several} busy={busy} act={act} onOpen={(id) => void other("open", { id })} onGone={load} />
        )}
        {!listing && shown === null && (busy ? <Loading what="Opening the chat." /> : <Button onClick={() => void act(load)}>Try again</Button>)}
        {!listing && shown !== null && turns.length === 0 && (
          <section className="talk-start">
            <h3>Ask anything.</h3>
            <p>
              The model on this computer decides what to look up, and answers in its own words. You see each query and
              what came back. It changes nothing unless you say yes.
            </p>
            {unused.length > 0 && <p>It doesn’t look in {unused.join(" or ")} now. Tick what it can use, under the field.</p>}
            {none === null && shown.examples.length > 0 && (
              <ul>
                {shown.examples.map((example) => (
                  <li key={example}>
                    <Button className="link" busy={busy} off={nowhere ? "" : false} onClick={() => void say(example, null)}>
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
                <Did key={index} step={step} app={several ? (elsewhere(turn)?.called ?? "") : ""} />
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
                <Waits change={turn.change} where={several ? (elsewhere(turn)?.called ?? "") : ""} main={(over || alone !== undefined) && turn.change === waits} busy={busy} owner={owner} onDecide={(action) => void decide(async () => (turn.change as Proposal).id, action)} />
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
                  <Button className="link" onClick={() => onPlace(elsewhere(turn)?.name ?? null, STEPS, turn.run_id)}>
                    See every step
                  </Button>
                </p>
              )}
              {turn === last && !working && (turn.opens.length > 0 || turn.next.length > 0) && (
                <div className="leads">
                  {turn.opens.length > 0 && (
                    <div className="row">
                      {turn.opens.map(({ app, screen, pick, button }) => (
                        <Button key={`${app.name} ${screen} ${pick}`} onClick={() => onPlace(elsewhere({ app })?.name ?? null, screen, pick)}>
                          {button}
                          {several && elsewhere({ app }) && ` in ${app.called}`}
                        </Button>
                      ))}
                    </div>
                  )}
                  {turn.next.length > 0 && none === null && !waits && (
                    <>
                      <h3>You could ask next</h3>
                      <ul>
                        {turn.next.map((question) => (
                          <li key={question}>
                            <Button className="link" busy={busy} off={nowhere ? "" : false} onClick={() => void say(question, null)}>
                              {question}
                            </Button>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </div>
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
            <strong>There is no model to chat with on this computer.</strong> The reason: {none}. {shown?.model_fix}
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
            <Button className={(over || alone) && !waits ? "main" : undefined} busy={busy} off={working || text.trim() === "" || nowhere ? "" : false}>
              Send
            </Button>
            {alone && several && (
              <fieldset className="talk-also">
                <legend>It can use</legend>
                {alone.apps.map(({ name, called }) => (
                  <Tick
                    key={name}
                    label={called}
                    on={can.includes(name)}
                    onTick={(on) => shown && setTicks({ chat: shown.id, apps: on ? [...can, name] : can.filter((one) => one !== name) })}
                  />
                ))}
                <p className={nowhere ? undefined : "quiet"}>{nowhere ? "Tick an app for it to use." : changing ? `It can suggest changes in ${changing}${can.length > 1 ? " only" : ""}.` : "It can only read."}</p>
              </fieldset>
            )}
            {!alone && others.length > 0 && (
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
    </>
  );
  if (alone) {
    return (
      <>
        <header className="side chats">
          <h1 className="heard">Chat</h1>
          {another}
          <Latest open={kept && !listing ? id : null} fresh={`${id} ${turns.length} ${working} ${fresh} ${listing}`} busy={busy || working} onOpen={(id) => void other("open", { id })} />
          {all}
          <div className="who">{alone.who}</div>
        </header>
        <div className="page whole">
          {alone.banner}
          <main id="main" className="talk" tabIndex={-1} aria-label="Chat">
            {body}
          </main>
        </div>
      </>
    );
  }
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
        {all}
        {another}
        <Button className="link" onClick={onHide}>
          Hide the chat
        </Button>
      </div>
      {body}
    </aside>
  );
}

/** The apps that this chat was put to or looked in, or the one that the person came from. */
function used(turns: Turn[], { apps, from }: Alone) {
  const names = new Set(turns.flatMap(({ app, steps }) => [app.called, ...steps.map((step) => step.app)]));
  const found = apps.filter(({ called }) => names.has(called)).map(({ name }) => name);
  return found.length > 0 ? found : [from];
}

/** A change that the model proposed. Nothing is saved until a person says so. */
function Waits({
  change,
  where,
  main,
  busy,
  owner,
  onDecide,
}: {
  change: Proposal;
  where: string; // what the app is called, where it could be another
  main: boolean; // nothing else in the window has the strongest button
  busy: boolean;
  owner: boolean;
  onDecide: (action: "approve" | "reject") => void;
}) {
  return (
    <section className="talk-waits" aria-label="A change that waits for you">
      <h3>Save this{where && ` in ${where}`}?</h3>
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
      {step.sql && <pre>{step.sql}</pre>}
    </details>
  );
}
