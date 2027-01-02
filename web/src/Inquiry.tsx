import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { ended, get, post, type Answer as Answered, type AddingBlock, type Block, type Followed, type Looked } from "./api";
import { By, Failure, Loading, Message } from "./messages";
import { Button, Field, List, picks } from "./parts";
import { ModelProgress } from "./Progress";
import { Heading, Info, plural, useAction, when } from "./shared";
import type { Target } from "./Ask";
import { Add } from "./Taught";
import { useAsk } from "./AtOnce";

const EVERY = 1000; // milliseconds between looks at how the agent is doing
const SOON = 300; // before the first one: rules have answered by then, so no progress flashes by

/** What the agent can look into, where the figure that raises it is. */
export function Offer({
  block,
  model,
  onLook,
  children,
}: {
  block: Extract<Block, { type: "inquiry" }>;
  model: boolean; // whether there is one to ask on this computer
  onLook: (pick: string) => Promise<void>;
  children: ReactNode; // the fact behind it
}) {
  const { busy, note, act } = useAction();
  return (
    <section className="higher">
      <h2>{block.label}</h2>
      {children}
      <Message note={note} />
      <Button className="link" busy={busy} onClick={() => void act(() => onLook(block.pick))}>
        {block.action}
      </Button>
      {!model && <p className="quiet">The model is off. The same checks still run, in a fixed order.</p>}
    </section>
  );
}

/** What it is compared with. */
export function Ways({
  ways,
  chosen,
  onChoose,
}: {
  ways: Looked["ways"];
  chosen: string;
  onChoose: (pick: string) => void;
}) {
  return (
    <label className="inline">
      <span>Compare with</span>
      <List name="Compare with" value={chosen} options={picks(ways)} onChoose={onChoose} />
    </label>
  );
}

/** What the server has of one question: the agent at work on it, and then its answer. */
export function useLook(pick: string) {
  const [shown, setShown] = useState<Looked | null>(null);
  const [stopping, setStopping] = useState(false);
  const { busy, note, act } = useAction();
  const newest = useRef(0);
  const load = useCallback(async () => {
    const mine = ++newest.current;
    const now = await get<Looked>(`/api/look?pick=${encodeURIComponent(pick)}`);
    if (mine === newest.current) setShown(now); // a slow reply must not undo a later one
  }, [pick]);
  useEffect(() => {
    void act(load);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);
  const asking = shown?.follows.some((one) => one.working) ?? false;
  const working = (shown?.working ?? false) || asking;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void load().catch(() => undefined), EVERY);
    return () => window.clearInterval(timer);
  }, [working, load]);
  // The answer came while the keyboard was on Stop, which is gone now, or on the part
  // of the page around the answer. Anywhere else, it stays.
  const answer = useRef<HTMLDivElement>(null);
  const typing = useRef<HTMLInputElement>(null); // where the next question is typed
  const waited = useRef(false);
  const wasAsking = useRef(false); // what was waited for is the answer to one of those
  useEffect(() => {
    if (waited.current && !working) {
      const next = wasAsking.current ? typing.current : answer.current;
      const on = document.activeElement;
      if (on === document.body || on === next?.parentElement) next?.focus({ preventScroll: true });
      ended();
    }
    waited.current = working;
    wasAsking.current = asking;
  }, [working, asking]);
  /** Starts it, and shows it once it has. */
  const begin = (start: () => Promise<unknown>) =>
    void act(async () => {
      setStopping(false);
      await start();
      await load();
    });
  const stop = (
    <Button
      off={stopping && ""}
      onClick={() =>
        void act(async () => {
          await post("/api/look/stop", { pick }, false);
          setStopping(true);
        })
      }
    >
      Stop
    </Button>
  );
  const halting = stopping ? "Stopping after what it is doing now." : null;
  return { shown, busy, note, act, load, begin, asking, working, answer, typing, stop, halting, setStopping };
}
type Look = ReturnType<typeof useLook>;

/** The agent choosing what to check, for as long as it does. */
export const AtWork = ({ look, steps }: { look: Look; steps: Looked["steps"] }) => {
  const chosen = steps.filter((step) => step.chosen).length;
  return (
    <ModelProgress
      step="Find the answer"
      at={steps.length + 1}
      doing={
        chosen > 0
          ? `The agent has run ${plural(chosen, "check")}, and is choosing what to do next.`
          : "The agent is choosing what to do first."
      }
      stopping={look.halting}
    >
      {look.stop}
    </ModelProgress>
  );
};

/** The agent at work on one question, and then its answer. The server keeps both, so this can be
 * left and opened again. */
export function Looking({
  pick,
  onLook,
  from,
  onBack,
  onSteps,
  onFound,
  onAsk,
}: {
  pick: string;
  onLook: (pick: string) => Promise<void>;
  from: string; // the title of the view to go back to
  onBack: () => void;
  onSteps: (open: Target) => void;
  onFound: () => Promise<void>; // the agent may have proposed a change, which now waits in Review
  onAsk: (run: string) => void; // opens the answer to a question
}) {
  const look = useLook(pick);
  const { shown, busy, note, act, working, answer } = look;
  const came = shown?.found?.run_id;
  useEffect(() => {
    if (came !== undefined) void onFound();
  }, [came, onFound]);
  const [way, setWay] = useState(pick);
  const askInstead = (question: string) =>
    act(async () => {
      const body = { question, corrections: {}, corrects: null };
      const answer = await post<Answered | { inquiry: { pick: string } }>("/api/ask", body, false);
      if (answer.inquiry !== null) return onLook(answer.inquiry.pick);
      onAsk(answer.run_id);
    });
  const back = (
    <Button className="link" onClick={onBack}>
      Back to {from}
    </Button>
  );
  if (!shown) {
    return (
      <div className="looked">
        {back}
        <Message note={note} />
        {busy && <Loading />}
      </div>
    );
  }
  const { found, steps } = shown;
  const typed = found?.drafts.find(({ point }) => point === null);
  const start = (label: string) => (
    <Button className={found ? undefined : "main"} busy={busy} onClick={() => look.begin(() => onLook(pick))}>
      {label}
    </Button>
  );
  return (
    <div className="looked">
      {back}
      <Heading about="inquiry">{shown.question}</Heading>
      <Message note={note} />
      {!working && shown.ways.length > 1 && (
        <form
          className="row"
          onSubmit={(event) => {
            event.preventDefault();
            void act(() => onLook(way));
          }}
        >
          <Ways ways={shown.ways} chosen={way} onChoose={setWay} />
          <Button className="small" busy={busy} off={way === pick && "Choose something else first."}>
            Compare
          </Button>
        </form>
      )}
      {shown.working && shown.model && <AtWork look={look} steps={steps} />}
      {shown.working && !shown.model && <p role="status">Running the checks…</p>}
      <div ref={answer} tabIndex={-1} className="came">
        {found?.instead ? (
          <Refused found={found} busy={busy} onAsk={(text) => void askInstead(text)} />
        ) : found && typed ? (
          <section className="answer-card">
            <h3>{found.headline}</h3>
            <Filled key={found.run_id} adding={typed.adding} main />
          </section>
        ) : (
          found && <Answer found={found} detail={shown.detail} guess={shown.guess} />
        )}
        {!working && shown.stopped && (
          <p role="status">You stopped it, so there is no answer. What it had checked is below.</p>
        )}
        {!working && shown.problem && <div role="status"><Failure title="There is no answer" why={shown.problem} /></div>}
        {!working && shown.at === null && (
          <p>There is no answer to show. Redoubt keeps one only until it is closed, for the person who asked.</p>
        )}
        {!working && (
          <div className="row">
            {!found?.instead && !typed && start(shown.at === null ? "Find out why" : found ? "Look again" : "Start again")}
            {found && (
              <Button className="link" onClick={() => onSteps({ id: found.run_id })}>
                See every step
              </Button>
            )}
            {found?.tried && (
              <Button className="link" onClick={() => onSteps({ id: found.tried as string })}>
                {found.by_agent ? "See the step before that" : "See where the agent stopped"}
              </Button>
            )}
          </div>
        )}
        {found && !found.instead && !typed && shown.at !== null && (
          <p className="quiet">
            From {when(shown.at)}. If your data changed after that, look again. Nothing was changed.
          </p>
        )}
      </div>
      {found && !found.instead && shown.follow_ups && <More look={look} shown={shown} pick={pick} onLook={onLook} onSteps={onSteps} />}
      {steps.length > 0 && (
        <section>
          <h3>What was checked</h3>
          <ol className="checks">
            {steps.map((step, at) => (
              <li key={at}>
                <div>
                  {step.chosen && <By agent />}
                  <strong>{step.check}</strong>
                </div>
                <div>
                  <By agent={step.guess} />
                  <p>{step.guess ? `Its own guess: ${step.found}` : step.found}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}
      {(found?.by_agent || steps.some((step) => step.chosen)) && (
        <section className="who-did">
          <h3>Who did what</h3>
          <div>
            <By agent />
            <p>
              The model on this computer.{" "}
              {found && found.general.length > 0 && !showsRecords(found) ? (
                wroteFirst(found) ? "It wrote the whole answer." : "It wrote the general knowledge."
              ) : (
                <>
                  It chose {steps.some((step) => step.chosen) && "the checks that have this label, and "}which findings
                  answer the question.
                  {found && found.general.length > 0 && (found.records_first ? " It wrote the general knowledge." : " It wrote the first line and the general knowledge.")}
                </>
              )}{" "}
              It can be wrong.
            </p>
          </div>
          <div>
            <By agent={false} />
            <p>
              Code. It ran each check and worked out every number from your records. The model can’t write or change one of
              those.
            </p>
          </div>
        </section>
      )}
    </div>
  );
}

/** Whether to show what your records say. An explanation of a word rests on none of them. */
export const showsRecords = (found: Found) =>
  found.general.length === 0 || found.causes.length > 0 || found.left.said !== "";

/** Whether the first line is the model's own words. */
export const wroteFirst = (found: Found) => found.general.length > 0 && !found.records_first;

/** What the model said in its own words, apart from the records and with its warning. */
export function InGeneral({ found }: { found: Found }) {
  if (found.general.length === 0) return null;
  return (
    <section className="general">
      <div className="heading">
        <h4>What the model knows in general</h4>
        <Info about="general" />
      </div>
      <p>This is not from your records, and nothing checked it. It can be wrong, so check it before you act on it.</p>
      <ul>
        {found.general.map((point, at) => (
          <li key={point}>
            {point}
            {found.drafts
              .filter((draft) => draft.point === at)
              .map(({ adding }) => (
                <FromPoint key={at} adding={adding} point={point} />
              ))}
          </li>
        ))}
      </ul>
      {found.missing && <p className="quiet">{found.missing}</p>}
    </section>
  );
}

/** A form that code filled in. What is sent waits in Review, and the form goes, so that it isn't sent twice. */
function Filled({ adding, main, onClose }: { adding: AddingBlock; main: boolean; onClose?: () => void }) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  const [said, setSaid] = useState("");
  const told = useRef<HTMLParagraphElement>(null);
  const form = useRef<HTMLDivElement>(null);
  const pressed = onClose !== undefined;
  useEffect(() => {
    if (pressed) form.current?.focus(); // the button that opened it is gone
  }, [pressed]);
  useEffect(() => {
    if (said) told.current?.focus();
  }, [said]);
  if (said) {
    return (
      <p ref={told} tabIndex={-1} role="status" className="drafted">
        <strong>{said}</strong>
      </p>
    );
  }
  return (
    <div ref={form} tabIndex={-1} className="drafted" role="group" aria-label={adding.label}>
      <Message note={note} />
      {adding.note && <p>{adding.note}</p>}
      <Add
        label={adding.label}
        fields={adding.fields}
        does={adding.does}
        busy={busy}
        main={main}
        onAdd={(values) => void act(async () => setSaid((await ask(adding.form, values, true)) ? "Sent. It waits for approval in Review, and is on the list after that." : "Saved."))}
      />
      {onClose && (
        <Button className="link" onClick={onClose}>
          Close
        </Button>
      )}
    </div>
  );
}

/** Work that the model named, one press away from the form that adds it. */
function FromPoint({ adding, point }: { adding: AddingBlock; point: string }) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  if (open) {
    return (
      <Filled
        adding={adding}
        main={false}
        onClose={() => {
          setOpen(false);
          requestAnimationFrame(() => button.current?.focus());
        }}
      />
    );
  }
  return (
    <div className="row">
      <Button ref={button} className="small" aria-label={`${adding.label}: ${point}`} onClick={() => setOpen(true)}>
        {adding.label}
      </Button>
    </div>
  );
}

/** The questions about an answer, and what is typed for the next one. */
export function More({
  look,
  shown,
  pick,
  onLook,
  onSteps,
}: {
  look: Look;
  shown: Looked;
  pick: string;
  onLook: (pick: string) => Promise<void>;
  onSteps: (open: Target) => void;
}) {
  const [typed, setTyped] = useState("");
  const { busy, act, load, asking, working, typing, stop, halting, setStopping } = look;
  return (
    <FollowUps
      follows={shown.follows}
      suggests={shown.suggests}
      busy={busy || working}
      progress={
        asking &&
        shown.model && (
          <ModelProgress
            step="Read your question"
            doing="The agent is working out what to look up."
            stopping={halting}
          >
            {stop}
          </ModelProgress>
        )
      }
      onSteps={onSteps}
      onAsk={(text) =>
        act(async () => {
          setStopping(false);
          const { inquiry } = await post<{ inquiry: { pick: string } | null }>("/api/look/follow", { pick, text }, false);
          if (inquiry !== null) await onLook(inquiry.pick);
          else {
            await new Promise((done) => window.setTimeout(done, SOON));
            await load();
          }
          setTyped((now) => (now === text ? "" : now)); // not what was typed while waiting
          // The button that was pressed is gone, or was off for a moment.
          window.setTimeout(() => {
            if (document.activeElement === document.body) typing.current?.focus({ preventScroll: true });
          });
        })
      }
      typed={typed}
      onType={setTyped}
      box={typing}
    />
  );
}

/** Questions about the answer above, each with what came of it, and a place for the next one. */
function FollowUps({
  follows,
  suggests,
  busy,
  progress,
  typed,
  onType,
  box,
  onAsk,
  onSteps,
}: {
  follows: Followed[];
  suggests: string[];
  busy: boolean;
  progress: ReactNode; // shown while the model may be reading the last one
  typed: string;
  onType: (text: string) => void;
  box: RefObject<HTMLInputElement | null>;
  onAsk: (text: string) => Promise<void>;
  onSteps: (open: Target) => void;
}) {
  const left = suggests.filter((one) => !follows.some((other) => other.asked === one));
  return (
    <section className="follow-ups">
      <Heading about="follow_up">Ask a follow-up</Heading>
      {follows.length > 0 && (
        <ol aria-live="polite">
          {follows.map((one, at) => (
            <li key={at}>
              <h4>{one.asked}</h4>
              {one.told && (
                <>
                  <p>
                    <strong>{one.told.said}</strong>
                  </p>
                  {one.told.lines.length > 0 && (
                    <ul className="lines">
                      {one.told.lines.map(([name, value], line) => (
                        <li key={line}>
                          <span>{name}</span>
                          <strong>{value}</strong>
                        </li>
                      ))}
                    </ul>
                  )}
                  {one.told.read && (
                    <p className="read">
                      <By agent={one.told.by_agent} />
                      <span>
                        {one.told.by_agent ? "The agent read this as" : "Read as"}: {one.told.read}
                      </span>
                    </p>
                  )}
                  {one.told.by_agent && !one.told.read && (
                    <p className="read">
                      <By agent />
                      <span>The agent decided this, and it can be wrong.</span>
                    </p>
                  )}
                  <Button className="link" onClick={() => onSteps({ id: one.told?.run_id ?? "" })}>
                    See every step
                  </Button>
                </>
              )}
              {one.working && (progress || <p>Looking it up…</p>)}
              {one.stopped && <p>You stopped it, so there is no answer.</p>}
              {one.problem && <p>There is no answer. {one.problem}</p>}
            </li>
          ))}
        </ol>
      )}
      {left.length > 0 && (
        <div className="row">
          {left.map((one) => (
            <Button key={one} className="small" busy={busy} onClick={() => void onAsk(one)}>
              {one}
            </Button>
          ))}
        </div>
      )}
      <form
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          void onAsk(typed);
        }}
      >
        <Field name="Your question">
          <input
            ref={box}
            value={typed}
            required
            maxLength={300}
            autoComplete="off"
            onChange={(event) => onType(event.target.value)}
          />
        </Field>
        <Button className="main" busy={busy}>
          Ask
        </Button>
      </form>
      <p className="quiet">
        It remembers the answer above and what you asked before. The questions are kept until you look again or close
        Redoubt.
      </p>
    </section>
  );
}

function Rows({ rows, label }: { rows: string[]; label: string }) {
  if (rows.length === 0) return null;
  return (
    <details>
      <summary>{label}</summary>
      <ul>
        {rows.map((row, at) => (
          <li key={at}>{row}</li>
        ))}
      </ul>
    </details>
  );
}

type Found = NonNullable<Looked["found"]>;

/** Each reason with its amount, then what is left and what it is made of. They add up to the last
 * line. */
export function Causes({
  parts,
  found,
  detail,
  guess,
}: {
  parts: (Found["left"] & { paint: string })[];
  found: Found;
  detail: string;
  guess: string;
}) {
  return (
    <ul className={found.causes.concat(found.left).some(({ size }) => size > 0) ? "causes" : "causes unsized"}>
      {parts.map((part, at) => (
        <li key={at} style={{ "--box": part.paint } as CSSProperties}>
          <div>
            <p>{part.said}</p>
            {part.guess && (
              <p className="guess">
                <By agent /> {guess}
              </p>
            )}
            <Rows rows={part.rows} label={part.rows.length === 1 ? `See the ${detail}` : `See the ${plural(part.rows.length, detail)}`} />
          </div>
          <strong>{part.value}</strong>
        </li>
      ))}
      {found.rest.map((part) => (
        <li key={part.said} className="part">
          <div>
            <p>{part.said}</p>
            <Rows rows={part.rows} label="See what is in it" />
          </div>
          <span>{part.value}</span>
        </li>
      ))}
      {found.sums.map(([label, value], at) => (
        <li key={label} className={at === found.sums.length - 1 ? "sum-end" : undefined}>
          <span>{label}</span>
          <strong>{value}</strong>
        </li>
      ))}
    </ul>
  );
}

/** A model says that the question is one the app has no answer to. It can be wrong, so this says what
 * it took the question for. */
function Refused({ found, busy, onAsk }: { found: Found; busy: boolean; onAsk: (text: string) => void }) {
  return (
    <section className="answer-card">
      {found.note && <p><strong>{found.note}</strong></p>}
      <h3>{found.headline}</h3>
      {found.causes.map(({ said }) => (
        <p key={said}>{said}</p>
      ))}
      <p>{found.left.said}</p>
      <p>You can ask this instead:</p>
      <div className="row">
        <Button className="main" busy={busy} onClick={() => onAsk(found.instead)}>
          Ask “{found.instead}”
        </Button>
      </div>
    </section>
  );
}

function Answer({ found, detail, guess }: { found: Found; detail: string; guess: string }) {
  const parts = [
    ...found.causes.map((cause, at) => ({ ...cause, paint: `var(--hue-${at % 8})` })),
    { ...found.left, paint: "var(--rest)" },
  ];
  const all = parts.reduce((sum, part) => sum + part.size, 0);
  const own = found.general.length > 0;
  const said = showsRecords(found) && (
    <>
      {own && <h4>What your records say</h4>}
      <Causes parts={parts} found={found} detail={detail} guess={guess} />
    </>
  );
  return (
    <section className="answer-card">
      <div className="heading">
        <By agent={found.by_agent} wrote={wroteFirst(found)} />
        <h3>{found.headline}</h3>
      </div>
      {found.by_agent && !own && <p>The agent picked what is listed here, and it can be wrong. Code worked out the rest.</p>}
      {found.summary && <p>{found.summary}</p>}
      {found.note && <p>{found.note}</p>}
      {all > 0 && (
        <div className="split" aria-hidden="true">
          {parts.map((part, at) =>
            part.size > 0 ? (
              <i key={at} style={{ width: `${(100 * part.size) / all}%`, background: part.paint }} />
            ) : null,
          )}
        </div>
      )}
      {found.records_first && said}
      <InGeneral found={found} />
      {!found.records_first && said}
      <p className="quiet">{found.basis}</p>
    </section>
  );
}
