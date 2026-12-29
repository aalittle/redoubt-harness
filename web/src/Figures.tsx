import { useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import {
  Failed,
  get,
  post,
  type Block,
  type Opens,
  type Outcome,
  type Pack,
  type Said as Sentences,
  type ScreenQuestion,
  type ScreenRows,
  type ScreenShown,
  type Since,
} from "./api";
import { pressed, useAsk } from "./AtOnce";
import { AddingUp, By, Failure, Loading, Message, Said, useSaid } from "./messages";
import { asText, Ending, Heading, Info, plural, useAction, useMeant, when } from "./shared";
import { Check } from "./Check";
import { Offer } from "./Inquiry";
import { counted } from "./effects";
import { Choices, Switch } from "./Choices";
import { lands } from "./handback";
import { Lined } from "./Lined";
import { Merging } from "./Merging";
import { NamedThings } from "./NamedThings";
import { Opened } from "./Opened";
import { Add } from "./Taught";
import { Past } from "./Past";
import { Period } from "./Period";
import { Readout } from "./Readout";
import { headed, written } from "./cells";
import { Amount, Named, SeeRows, Unfolds, useUnfold } from "./SeeRows";
import { Sheet } from "./Sheet";
import { Together } from "./Beside";
import type { Target } from "./Ask";
import { Stands, Told, useTold } from "./Told";
import { carry, first as firstPlan, remembered, said as planned } from "./plan";
import { Planner, StartFrom } from "./Planner";
import { Balanced } from "./Balance";
import { balanceAt, mergesAt, none, overtaken, planAt, put, readAgain, send, typedIn, type Drafts } from "./drafts";
import { Button, List, picks as offered } from "./parts";
import { Typed, type Given } from "./Typed";
import { Why } from "./Why";
import { within } from "./views";
import { Flowing, Found, Invited, Standing, StepBar, StepName, StepOn, Swinging, Talking } from "./Walk";

export const OLD = 60_000; // ms. Coming back to the window sooner than this shows what is already here.

/** Whether one row of a list takes the place of the list. The same width is in globals.css. */
const NARROW = () => window.matchMedia("(max-width: 1000px)").matches;

/** Where a screen is, or the closer look at one of its options, or the rows behind a question. */
export const address = (screen: string, pick: string | null = null, question: string | null = null) =>
  `/api/screens/${encodeURIComponent(screen)}` +
  (question === null ? "" : `/${encodeURIComponent(question)}`) +
  (pick === null ? "" : `?pick=${encodeURIComponent(pick)}`);

/** What everything that draws a screen's figures needs to know. */
type Around = {
  drafts?: Drafts; // what was typed and not saved
  onDrafts?: (change: (drafts: Drafts) => Drafts) => void;
  name: string; // the screen
  pack: Pack;
  owner: boolean;
  asked: ReadonlySet<string>; // changes that now wait in To do
  onAsked: (key: string, proposal: string) => void;
  onChanged: () => void;
  onAnswered: () => void; // something the page asked, so what is drawn next is all different
  onReview: () => void;
  onSteps: (open: Target) => void;
  onLook?: (pick: string) => Promise<void>;
  onGo?: (to: Opens, question: string) => void; // to the screen that lists the rows of a question
};

let crossing = false; // a step was opened that is in another place, so this screen starts again there

/** Where on a screen the person was when they left it for another one. */
export type Left = { pick: string | null; question: string; scroll: number };

/** A pack's screen. The page knows how to draw a figure, and not what any of them is about. */
export function Figures({
  name,
  pack,
  owner,
  looks,
  changes,
  asked,
  onAsked,
  drafts,
  onDrafts,
  onChanged,
  onReview,
  onSteps,
  given,
  onTaken,
  onElsewhere,
  start,
  parts,
  onPick,
  left,
  back,
  onGo,
  onLook,
  onFile = null,
}: {
  name: string;
  pack: Pack;
  owner: boolean;
  looks: number;
  changes: number;
  asked: ReadonlySet<string>;
  onAsked: (key: string, proposal: string) => void;
  drafts: Drafts; // kept above the views, so that looking at another one loses nothing
  onDrafts: (change: (drafts: Drafts) => Drafts) => void;
  onChanged: () => void;
  onReview: () => void;
  onSteps: (open: Target) => void;
  given: Given | null; // words typed elsewhere that belong on this screen
  onTaken: () => void;
  onElsewhere: ((screen: string, text: string) => void) | null;
  start: string | null; // what the filters are set to at first
  parts: string[]; // the steps that belong in this place. None: all of them
  onPick: (pick: string | null) => void; // what they are set to now, for a reload and Back
  left: Left | null; // the place to go back to, for a person who comes back
  back: { title: string; to: string } | null; // the screen that opened this one, and its address
  onGo: (to: Opens, from: Left) => void;
  onLook: (pick: string) => Promise<void>; // has the agent look into it, and opens that
  onFile?: { title: string; open: () => void } | null; // to the view that adds a file
}) {
  const [shown, setShown] = useState<ScreenShown | null>(null);
  const [pick, setPick] = useState<string | null>(start); // what the filters are set to
  const before = useRef<string | null>(null); // the same, when a check took their place
  const unsought = useRef<string | null>(null); // the same, when words were looked for from there
  const said = useSaid();
  const [marked, setMarked] = useState<ReadonlySet<string>>(new Set()); // the rows that the last change was in
  // The filters as they were just set. If that can't be shown, they go back to what is.
  const [wanted, setWanted] = useState<string[] | null>(null);
  const [turned, setTurned] = useState<string | null>(null); // the part of a long list that was asked for
  const [begun, setBegun] = useState(0); // changes that were typed. Each is checked from the start
  const [every, setEvery] = useState(false); // the filters that few people need are in view
  const loaded = useRef({ at: 0, changes: -1 });
  const newest = useRef(0);
  const seen = useRef(false); // something was shown
  const beside = useRef(false); // whether a row stands open beside its list
  const { busy, note, act } = useAction();

  const load = useCallback(
    (next: string | null, typed = false) =>
      act(async () => {
        const mine = ++newest.current;
        try {
          const reply = await get<ScreenShown>(address(name, next)).catch((error: unknown) => {
            // The address can name something that was renamed or merged since. Then it starts afresh.
            // So does a list whose open row has another name now, or is gone.
            const fresh = !seen.current || beside.current;
            const gone = fresh && next !== null && error instanceof Failed && error.status === 404;
            if (!gone) throw error;
            next = null;
            return get<ScreenShown>(address(name));
          });
          if (mine !== newest.current) return;
          seen.current = true;
          beside.current = reply.view?.blocks.some(({ type }) => type === "opened") ?? false;
          setShown(reply);
          setPick(next);
          if (typed) setBegun((n) => n + 1);
        } finally {
          if (mine === newest.current) setWanted(null);
        }
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [name],
  );
  useEffect(() => {
    const { at, changes: then } = loaded.current;
    if (then === changes && Date.now() - at < OLD) return;
    loaded.current = { at: Date.now(), changes };
    void load(wanted?.join(".") ?? pick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, looks, changes]);

  // The button that was pressed is gone by then, so the keyboard goes to what took its place.
  const top = useRef<HTMLDivElement>(null);
  const answered = useRef(false);
  const stepped = useRef(crossing); // to another step, which is read from its top
  const leftAt = useRef(left);
  const sent = useRef(back !== null); // by another screen, to the rows and not to what stands above them
  const way = useRef<HTMLParagraphElement>(null);
  const all = useRef<HTMLDivElement>(null);
  const told = useRef<HTMLDivElement>(null); // what was saved, with the way to undo it
  const telling = useRef(false);
  useEffect(() => {
    if (shown?.view && leftAt.current) {
      const { question, scroll } = leftAt.current;
      leftAt.current = null;
      // Its button is gone if it has no more rows.
      const buttons = all.current?.querySelectorAll<HTMLElement>("[data-question]") ?? [];
      [...buttons].find((one) => one.dataset.question === question)?.focus({ preventScroll: true });
      window.scrollTo(0, scroll);
      return;
    }
    if (shown?.view && sent.current) {
      sent.current = false;
      top.current?.focus({ preventScroll: true });
      way.current?.scrollIntoView();
      return;
    }
    if (shown && stepped.current) {
      stepped.current = false;
      crossing = false;
      top.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      return;
    }
    if (shown?.view && telling.current) {
      telling.current = false;
      // Not if the person has put it somewhere since. The rows can take a while to come.
      if (document.activeElement === document.body) told.current?.focus();
      return;
    }
    if (!answered.current) return;
    answered.current = false;
    top.current?.focus();
  }, [shown]);
  // What was typed for a plan or amounts that someone has saved again since stays beside the new ones.
  useEffect(() => {
    for (const block of shown?.view?.blocks ?? []) {
      if (block.type === "planning") onDrafts((all) => readAgain(all, planAt(block), carry));
      if (block.type === "balance") onDrafts((all) => readAgain(all, balanceAt(block)));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown]);
  const onAnswered = () => {
    answered.current = true;
    onChanged();
  };
  const step = (next: string) => {
    if (parts.length > 0 && !within(parts, next)) {
      crossing = true;
      return onPick(next); // it is in another place, which starts this screen again
    }
    stepped.current = true;
    setWanted(next.split("."));
    void load(next);
  };

  const view = shown?.view ?? null;
  const walk = view?.blocks.find((block): block is Of<"steps"> => block.type === "steps");
  const steps = walk?.alone ? undefined : walk; // one alone needs no way to the others
  const around = {
    drafts,
    onDrafts,
    name, pack, owner, asked, onAsked, onChanged, onAnswered, onReview, onSteps, onLook,
    onGo: (to: Opens, question: string) => {
      const now = filters?.words.map((word) => word.chosen).join(".") ?? null;
      onGo(to, { pick: pick ?? now, question, scroll: window.scrollY });
    },
  };
  const filters = view?.blocks.find((block): block is Of<"filters"> => block.type === "filters");
  const typing = view?.blocks.find((block): block is Of<"typing"> => block.type === "typing");
  const check = view?.blocks.find((block): block is Of<"check"> => block.type === "check");
  const checking = check !== undefined;
  const lead = view?.blocks[0];
  const led = filters && lead?.type === "paragraph" ? lead : undefined; // what the filters are about comes first
  // The words of a plan follow what is typed, so the page says them.
  const whole = view?.blocks.find((block): block is Of<"planning"> => block.type === "planning" && !block.goals);
  const draft = whole && (typedIn(drafts, planAt(whole)) ?? firstPlan(whole));
  const plan = whole && draft && { ...planned(whole, draft), block: whole, draft };
  const own = led !== undefined || plan !== undefined; // the filters stand in a row, with their names inside
  const opened = view?.blocks.find((block): block is Of<"opened"> => block.type === "opened");
  const isOpen = opened !== undefined;
  const opens = view?.blocks.some((block) => block.type === "sheet" && block.entries.some((entry) => entry.opens !== "")) ?? false;
  const [gathers, setGathers] = useState(false); // ticked rows stand beside their list
  const listAt = useRef(0);
  const from = useRef<string | null>(null); // the row that was opened, for the keyboard to go back to
  const closing = useRef(false);
  useEffect(() => {
    if (isOpen) {
      if (NARROW()) window.scrollTo(0, 0);
      return;
    }
    if (!closing.current) return;
    closing.current = false;
    if (NARROW()) window.scrollTo(0, listAt.current);
    const names = all.current?.querySelectorAll<HTMLElement>("[data-opens]") ?? [];
    [...names].find((one) => one.dataset.opens === from.current)?.focus({ preventScroll: true });
  }, [isOpen]);
  useEffect(() => {
    if (shown && !checking) onPick(pick); // a change that is being checked is not a place to come back to
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown, checking, pick]);
  const words = check ? [...check.which, ...check.change] : (filters?.words ?? []);
  const picks = wanted ?? words.map((word) => word.chosen);
  // Filters that stand beside the field have their names inside them, and some behind a button.
  const named = filters?.words.some((word) => word.more) ?? false;
  /** What is on its way, by the time it is from: it is what people change most. */
  const coming = () => {
    const at = words.findIndex((word) => word.days);
    const word = words[at];
    const one = [...(word?.options ?? []), word?.earlier, word?.later].find((option) => option?.pick === wanted?.[at]);
    return one && word?.chosen !== one.pick ? `Getting ${one.label}.` : "Looking…";
  };
  const change = (at: number, to: string) => {
    const next = picks.map((old, index) => (index === at ? to : old));
    setWanted(next);
    void load(next.join("."));
  };
  /** Ask for a change, and approve it: the person pressed the button under all of it. */
  const approve = async (form: string, values: Record<string, string>) => {
    const { proposal } = await post<{ proposal: string }>(`/api/forms/${form}`, { values });
    await post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws
    return proposal;
  };
  const open = (next: string | null) => {
    setShown(null); // the box starts empty again, and no old row can be pressed
    setPick(next);
    setWanted(null);
  };
  const save = (rows: Of<"check">["entries"]) => {
    const saving = check?.saving;
    if (!saving) return;
    void act(async () => {
      try {
        const rowsSent = rows.map(({ value }) => value).join("\n");
        const id = await approve(saving.form, { ...saving.values, rows: rowsSent });
        const text = `Saved. ${counted(saving.said, rows.length)}.`;
        said.say({ text, undo: () => undo(saving.undo, id) });
        setMarked(new Set(rows.map(({ later }) => later)));
        telling.current = true;
        open(saving.after);
      } finally {
        onChanged(); // it reads the screen again, also when it was refused because a row is not as shown
      }
    });
  };
  const undo = (form: string, id: string) =>
    void act(async () => {
      try {
        await approve(form, { change: id });
        said.say({ text: "Undone. Every row is as it was before." });
        setMarked(new Set());
      } finally {
        onChanged();
      }
    });
  return (
    <div ref={all} className={walk ? "figures walk" : named ? "figures listed" : opens ? "figures listed plain" : "figures"} aria-busy={busy}>
      <Message note={note} />
      <AddingUp waiting={!shown && busy} />
      {shown?.error && <NoFigures error={shown.error} onAgain={() => void load(pick)} />}
      {shown && view && (
        <>
          {steps && <StepBar block={steps} open={wanted?.join(".") ?? steps.chosen} onOpen={step} />}
          {!check && (
            <>
              {back && (
                <p ref={way} className="back">
                  <a href={back.to}>Back to {back.title}</a>
                </p>
              )}
              <div ref={top} tabIndex={-1}>
                {steps && <StepName block={steps} />}
                {view.title ? (
                  <Unfolding pick={pick} shown={shown} around={around}>
                    <Titled
                      key={shown.run_id}
                      said={view.title.said}
                      onGo={around.onGo}
                      onPick={(to) => {
                        answered.current = true;
                        void load(to);
                      }}
                    />
                  </Unfolding>
                ) : (
                  <Heading>{plan?.title ?? view.headline}</Heading>
                )}
              </div>
              {plan && <p className="lead">{plan.lead}</p>}
              {((wanted && named) || view.summary) && <p className="lead">{wanted && named ? coming() : owner ? view.summary : view.viewer || view.summary}</p>}
              {view.starts && owner && onFile && (
                <Button className="main start" onClick={onFile.open}>
                  {onFile.title}
                </Button>
              )}
            </>
          )}
          {led && (
            <Unfolding pick={pick} shown={shown} around={around}>
              <Told key={shown.run_id} said={led.said} onGo={around.onGo} />
            </Unfolding>
          )}
          {(typing || filters) && (
          <div className="finding">
          {typing && (owner || typing.viewer !== "") && (
            <Typed
              address={address(name)}
              block={typing}
              given={given}
              owner={owner}
              busy={busy}
              checking={check !== undefined}
              yielding={gathers || (owner && opened?.aside?.pick != null)}
              onTaken={onTaken}
              onElsewhere={onElsewhere}
              onFound={(next) => {
                if (!check) before.current = pick;
                if (!check && !typing.text) unsought.current = pick;
                setMarked(new Set());
                void load(next, true);
              }}
              onClear={(all) => void load(unsought.current ?? all)}
            />
          )}
          {filters && (
            <>
              <div className={named || own ? `filters named ${every ? "all" : ""}` : "filters"}>
                {filters.words.map((word, at) =>
                  word.options.length === 0 ? null : named && at > 0 ? (
                    <div key={word.name} className={`field ${word.more ? "more" : "next"} ${word.options[0]?.pick === (picks[at] ?? word.chosen) ? "" : "set"}`}>
                      <Choices word={word} chosen={picks[at] ?? word.chosen} named onChoose={(to) => change(at, to)} />
                    </div>
                  ) : own ? (
                    <div key={word.name} className="field">
                      <Choices word={word} chosen={picks[at] ?? word.chosen} named onChoose={(to) => change(at, to)} />
                    </div>
                  ) : word.switch ? (
                    <Switch
                      key={word.name}
                      word={word}
                      chosen={picks[at] ?? word.chosen}
                      onChoose={(to) => change(at, to)}
                    />
                  ) : word.days || word.earlier || word.later ? (
                    <Period
                      key={word.name}
                      word={word}
                      chosen={picks[at] ?? word.chosen}
                      stale={wanted !== null}
                      named={named}
                      onChoose={(to) => change(at, to)}
                    />
                  ) : (
                    <div key={word.name} className="field">
                      <span aria-hidden="true">{word.name}</span>
                      <Choices word={word} chosen={picks[at] ?? word.chosen} onChoose={(to) => change(at, to)} />
                    </div>
                  ),
                )}
                {plan?.draft.begun && (
                  <StartFrom
                    block={plan.block}
                    draft={plan.draft}
                    onKeep={(next) => onDrafts((all) => put(all, planAt(plan.block), remembered(plan.block, next)))}
                  />
                )}
                {named && (
                  <Button className="small" aria-expanded={every} onClick={() => setEvery(!every)}>
                    {every ? "Fewer filters" : "More filters"}
                  </Button>
                )}
              </div>
              <p role="status" className="heard">
                {wanted ? coming() : `${view.headline.replace(/\.$/, "")}. ${view.summary}`}
              </p>
            </>
          )}
          </div>
          )}
          {said.all.length > 0 && (
            <div ref={told} {...lands()} role="status" className="said">
              <Said all={said.all} busy={busy} onDrop={said.drop} />
            </div>
          )}
          {check && (
            <Check
              key={begun}
              block={check}
              pick={pick}
              item={pack.wording.item}
              owner={owner}
              picks={picks}
              busy={busy}
              onChoose={change}
              onSave={save}
              onCancel={() => void load(before.current)}
            />
          )}
          {!check && (
            <Blocks
              shown={shown}
              view={view}
              pick={pick}
              top
              led={led !== undefined}
              stale={wanted !== null}
              turned={turned}
              onTurn={(next) => {
                setTurned(next);
                void load(next);
              }}
              onSort={(next) => void load(next)}
              onGather={setGathers}
              onOpen={(one, next) => {
                if (one !== null) {
                  // On a phone it takes the place of the list, so the way back is kept.
                  if (!isOpen) listAt.current = window.scrollY;
                  from.current = one;
                } else closing.current = true;
                void load(next);
              }}
              marked={marked}
              onStep={step}
              onCloser={(to) => {
                stepped.current = true;
                void load(to);
              }}
              around={around}
            />
          )}
          {steps && <StepOn block={steps} onOpen={step} />}
        </>
      )}
    </div>
  );
}

/** A headline with amounts in it that can be pressed. */
function Titled({
  said,
  onPick,
  onGo,
}: {
  said: Sentences["said"];
  onPick: (pick: string) => void;
  onGo?: (to: Opens, question: string) => void;
}) {
  const { words, rows } = useTold(said, onPick, onGo);
  return (
    <>
      <Heading>{words}</Heading>
      {rows}
    </>
  );
}

export const NoFigures = ({ error, onAgain }: { error: string; onAgain?: () => void }) => (
  <Failure title="This couldn’t be added up" why={error} onAgain={onAgain} />
);

const OF: Partial<Record<Block["type"], string>> = { notices: "notices", asking: "asking", findings: "findings", choice: "choice" };
/** What explains a screen, or a closer look inside one: the kind of page, then its parts. */
export const explains = (blocks: Block[], page: string | boolean) => {
  const plans = blocks.some(({ type }) => type === "planning");
  const kind = page === false ? [] : [typeof page === "string" ? page : plans ? "planning" : "figures", "rows"];
  return [...new Set([...kind, ...blocks.flatMap(({ type }) => OF[type] ?? [])])];
};

/** A screen's blocks, the rows behind the one that was pressed, and what is left out. `pick` is set
 * for the closer look inside a screen, whose headings are one step down. */
export function Blocks({
  shown,
  view,
  pick,
  top = pick === null,
  led = false,
  stale = false,
  marked,
  turned = null,
  onTurn,
  onSort,
  onOpen,
  onGather,
  onStep,
  onCloser,
  around,
}: {
  shown: ScreenShown;
  view: NonNullable<ScreenShown["view"]>;
  pick: string | null;
  top?: boolean; // the screen itself, and not a closer look inside it
  led?: boolean; // its first paragraph stands above the filters already
  stale?: boolean; // something else was chosen, and is not here yet
  marked?: ReadonlySet<string>; // rows of a sheet that were just changed
  turned?: string | null; // the part of a long sheet that was asked for
  onTurn?: (pick: string) => void;
  onSort?: (pick: string) => void;
  onOpen?: (one: string | null, pick: string) => void; // opens one row beside its list, or none
  onGather?: (are: boolean) => void;
  onStep?: (pick: string) => void; // opens another step of the screen
  onCloser?: (pick: string) => void; // opens a closer look, in place of all this
  around: Around;
}) {
  const { owner, asked, onAsked, onChanged, onAnswered, onReview } = around;
  const { drafts = none, onDrafts } = around;
  const Title = top ? "h3" : "h5";
  const [percent, setPercent] = useState(false); // here, so that it stays when another period is shown
  // On a page with a way into its steps, the list before that stands with it.
  const before = view.blocks[view.blocks.findIndex(({ type }) => type === "invite") - 1];
  const listed = before?.type === "listing" ? before : undefined;
  const besides = view.blocks.find((block): block is Of<"opened"> => block.type === "opened")?.close.pick ?? null;
  return (
    <Unfolding pick={pick} shown={shown} around={around}>
    <div className="blocks">
      {view.blocks.some((block) => block.type === "figure") && (
        <div className="tiles">
          {view.blocks.map((block, index) =>
            block.type === "figure" ? <Tile key={index} block={block} /> : null,
          )}
        </div>
      )}
      {view.blocks.map((block, index) =>
        block.type === "series" ? (
          <Bars key={index} block={block} />
        ) : block.type === "paragraph" && led && index === 0 ? null : block.type === "paragraph" ? (
          <Told key={`${shown.run_id} ${index}`} said={block.said} onPick={onCloser} onGo={around.onGo} />
        ) : block.type === "past" ? (
          <Past key={index} block={block} onGo={around.onGo && ((to) => around.onGo?.(to, block.question))} />
        ) : block.type === "beside" ? (
          <Together key={shown.run_id} block={block} />
        ) : block.type === "stands_out" ? (
          <Stands key={index} block={block} />
        ) : block.type === "inquiry" && around.onLook && block.here ? (
          <Why
            key={block.pick}
            block={block}
            model={around.pack.no_model === null}
            onLook={around.onLook}
            onSteps={around.onSteps}
          >
            <Told said={block.about.said} />
          </Why>
        ) : block.type === "inquiry" && around.onLook ? (
          <Offer key={index} block={block} model={around.pack.no_model === null} onLook={around.onLook}>
            <Told said={block.about.said} />
          </Offer>
        ) : block.type === "lines" && block.heads ? (
          <Lined key={index} block={block} heads={block.heads} model={around.pack.no_model === null} onLook={around.onLook} />
        ) : block.type === "columns" ? (
          <Standing key={index} block={block} title={view.title ? "h2" : "h3"} />
        ) : block.type === "flow" ? (
          <Flowing key={index} block={block} title={view.title ? "h2" : "h3"} />
        ) : block.type === "swings" ? (
          <Swinging key={index} block={block} />
        ) : block.type === "findings" && onStep ? (
          <Found key={index} block={block} onOpen={onStep} />
        ) : block.type === "planning" ? (
          <Planner
            key={`${block.periods[2]} ${block.goals}`}
            block={block}
            kept={typedIn(drafts, planAt(block))}
            owner={owner}
            stale={stale}
            over={overtaken(drafts, planAt(block))}
            onKeep={(draft) => onDrafts?.((all) => put(all, planAt(block), draft && remembered(block, draft)))}
            onAsked={(key, proposal) => {
              onAsked(key, proposal);
              onDrafts?.((all) => send(all, planAt(block), proposal));
            }}
            onSaved={onChanged}
            onWhole={onStep}
          />
        ) : block.type === "balance" ? (
          <Balanced
            key={`${block.label} ${balanceAt(block).about}`} // not `was`: a save that lost keeps the keyboard
            block={block}
            kept={typedIn(drafts, balanceAt(block))}
            owner={owner}
            stale={stale}
            over={overtaken(drafts, balanceAt(block))}
            percent={percent}
            onPercent={setPercent}
            onKeep={(lines) => onDrafts?.((all) => put(all, balanceAt(block), lines))}
            onAsked={(key, proposal) => {
              onAsked(key, proposal);
              onDrafts?.((all) => send(all, balanceAt(block), proposal));
            }}
            onSaved={onChanged}
          />
        ) : block.type === "prompts" ? (
          <Talking key={index} block={block} />
        ) : block.type === "named_things" ? (
          <NamedThings key={index} block={block} owner={owner} />
        ) : block.type === "invite" ? (
          <div key={index} className="beside-it">
            {listed && <Parts block={listed} />}
            <Invited block={block} onOpen={onStep} />
          </div>
        ) : block === listed ? null : block.type === "listing" ? (
          <Parts key={index} block={block} />
        ) : block.type === "lines" ? (
          <Small key={index} block={block} model={around.pack.no_model === null} onLook={around.onLook} />
        ) : block.type === "buildup" ? (
          <Growing key={index} block={block} />
        ) : block.type === "notices" ? (
          <Looks
            key={index}
            block={block}
            owner={owner}
            asked={asked}
           
            onReview={onReview}
          />
        ) : block.type === "asking" ? (
          <OneQuestion
            key={block.question}
            block={block}
            owner={owner}
           
            onAnswered={onAnswered}
          />
        ) : block.type === "differences" ? (
          <Apart key={index} block={block} title={Title} />
        ) : block.type === "choice" ? (
          <Closer key={index} block={block} asOf={shown.run_id} around={around} />
        ) : block.type === "sheet" ? (
          <Sheet
            key={`${index} ${block.rows_of || pick}`}
            block={block}
            at={pick ?? ""}
            noModel={around.pack.no_model !== null}
            owner={owner}
            stale={stale}
            marked={marked}
            arrived={pick !== null && pick === turned}
            onTurn={onTurn}
            onSort={onSort}
            onOpen={onOpen && ((to) => onOpen(to === besides ? null : to, to))}
            beside={besides}
            onGather={onGather}
            onAsked={onAsked}
            onChanged={onChanged}
            onGo={around.onGo && ((to) => around.onGo?.(to, block.question))}
          />
        ) : block.type === "opened" ? (
          <Opened
            key={pick}
            block={block}
            owner={owner}
            onClose={() => onOpen?.(null, block.close.pick)}
            onGo={around.onGo && ((to) => around.onGo?.(to, block.question))}
          />
        ) : block.type === "adding" ? (
          owner && <Adding key={index} block={block} />
        ) : block.type === "merging" ? (
          <Merging
            key={index}
            block={block}
            kept={typedIn(drafts, mergesAt(block))}
            owner={owner}
            stale={stale}
            onKeep={(merges) => onDrafts?.((all) => put(all, mergesAt(block), merges))}
            onSent={(proposal) => onDrafts?.((all) => send(all, mergesAt(block), proposal))}
            onAsked={onAsked}
            onChanged={onChanged}
          />
        ) : null,
      )}
      <Ending limits={view.limits} about={explains(view.blocks, top)} />
    </div>
    </Unfolding>
  );
}

/** What changed since this member last looked. On their first visit there is nothing to say. */
export function Changed({ news }: { news: Since | "lost" }) {
  if (news === "lost") return <p className="quiet">What changed since you last looked can't be read right now.</p>;
  if (news.since === null) return null;
  if (news.items.length === 0) {
    return <p className="quiet since">Nothing has changed since you last looked, on {when(news.since)}.</p>;
  }
  return (
    <details>
      <summary>Since you last looked, {plural(news.items.length, "thing")} changed</summary>
      <p className="quiet">That was on {when(news.since)}.</p>
      <ul className="lines">
        {news.items.map((item) => (
          <li key={item.label}>
            <div>
              <strong>{item.label}</strong>
              <p className="quiet">{item.detail}</p>
            </div>
          </li>
        ))}
      </ul>
    </details>
  );
}

type Of<Name extends Block["type"]> = Extract<Block, { type: Name }>;

/** Adds one more to what the page lists, and saves it on the press. */
function Adding({ block }: { block: Of<"adding"> }) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  return (
    <div>
      <Message note={note} />
      <Add
        label={block.label}
        fields={block.fields}
        does={block.does}
        note={block.note}
        busy={busy}
        onAdd={(values, after) =>
          void act(async () => {
            const said = await ask(block.form, values, true);
            after();
            return said;
          })
        }
      />
    </div>
  );
}

function Tile({ block }: { block: Of<"figure"> }) {
  const { open, button, toggle, rows } = useUnfold(block.question);
  return (
    <>
      <Button ref={button} className="tile" data-question={block.question} aria-expanded={open} onClick={toggle}>
        <span>{block.label}</span>
        <strong>{block.value}</strong>
        <span className="quiet">{block.note}</span>
      </Button>
      {rows}
    </>
  );
}

/** How long a bar is, from 0 to 100. Money coming back can be more than money out: that is no bar. */
export const share = (size: number, most: number) => (most > 0 ? Math.max(0, (size / most) * 100) : 0);

function Bars({ block }: { block: Of<"series"> }) {
  const most = Math.max(0, ...block.points.map((point) => point.size));
  return (
    <section>
      <h3>{block.label}</h3>
      <ol className="bars">
        {block.points.map((point) => (
          <li key={point.label} className={point.unfinished ? "unfinished" : undefined}>
            <span>{point.label}</span>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${share(point.size, most)}%` }} />
            </span>
            <span className="amount">
              {point.value}
              {point.unfinished && " so far"}
            </span>
          </li>
        ))}
      </ol>
      <p className="quiet">{block.note}</p>
      <SeeRows question={block.question} wide />
    </section>
  );
}

function Parts({ block }: { block: Of<"listing"> }) {
  const most = Math.max(0, ...block.rows.map((row) => row.high ?? row.size));
  if (block.rows.some((row) => row.details.length > 0)) {
    return (
      <section>
        <h3>{block.label}</h3>
        <Described
          items={block.rows.map((row) => ({ ...row, question: row.question ?? block.question }))}
          top={most}
         
        />
        <p className="quiet">{block.note}</p>
      </section>
    );
  }
  return (
    <section>
      <h3>{block.label}</h3>
      <ul className="bars">
        {block.rows.map((row, index) => (
          <li key={index}>
            <span>{row.label}</span>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${share(row.size, most)}%` }} />
              {row.high !== null && (
                <span className="maybe" style={{ width: `${share(row.high, most) - share(row.size, most)}%` }} />
              )}
            </span>
            {row.question === null ? (
              <span className="amount">{row.value}</span>
            ) : (
              <Amount of={row.label} question={row.question}>
                {row.value}
              </Amount>
            )}
          </li>
        ))}
      </ul>
      <p className="quiet">{block.note}</p>
      <SeeRows question={block.question} wide />
    </section>
  );
}

/** Parts with something to say about each one: too much to fit beside its bar. */
function Described({
  items,
  top,
}: {
  items: { label: string; size: number; value: string; question: string; details: string[] }[];
  top: number;
}) {
  return (
    <ul className="lines">
      {items.map((item, index) => (
        <li key={index}>
          <div className="apart">
            <div className="line-head">
              <strong>{item.label}</strong>
              <strong className="amount">{item.value}</strong>
            </div>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${share(item.size, top)}%` }} />
            </span>
            {item.details.map((detail, index) => (
              <p key={index} className="quiet">
                {detail}
              </p>
            ))}
          </div>
          <SeeRows of={item.label} question={item.question} />
        </li>
      ))}
    </ul>
  );
}

/** What made one amount differ from another, each part with what it was made of. */
function Apart({
  block,
  title: Title,
}: {
  block: Of<"differences">;
  title: "h3" | "h5";
}) {
  return (
    <section>
      <Title>{block.label}</Title>
      <Described items={block.items} top={block.top} />
      <p className="quiet">{block.note}</p>
      <SeeRows question={block.question} of={block.label} wide>
        See how it was worked out
      </SeeRows>
    </section>
  );
}

/** A list to pick one thing from, and the closer look at it. The server is asked only when the
 * button is pressed: moving through a list with the keyboard must not start anything. */
function Closer({ block, asOf, around }: { block: Of<"choice">; asOf: string; around: Around }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [look, setLook] = useState<{ pick: string; shown: ScreenShown } | null>(null);
  const [arrived, setArrived] = useState(0); // looks that were asked for, and not only refreshed
  const result = useRef<HTMLDivElement>(null);
  const newest = useRef(0);
  const drawn = useRef(asOf);
  const { busy, note, act } = useAction();
  // A new month, or other data, may have taken the chosen one off the list.
  const known = block.options.find((option) => option.pick === chosen) ?? block.options[0];

  const load = (pick: string, asked: boolean) =>
    act(async () => {
      const mine = ++newest.current;
      try {
        const shown = await get<ScreenShown>(address(around.name, pick));
        if (mine !== newest.current) return;
        setLook({ pick, shown });
        if (asked) setArrived((n) => n + 1);
      } catch (error) {
        if (mine !== newest.current) return; // a later one is on its way
        setLook(null); // the old figures may no longer hold
        throw error;
      }
    });
  useEffect(() => {
    if (drawn.current === asOf) return;
    drawn.current = asOf; // the figures around this one were asked again, so ask these again too
    if (look) void load(look.pick, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asOf]);
  useEffect(() => {
    if (arrived > 0) result.current?.focus();
  }, [arrived]);

  if (!known) return null;
  const view = look?.shown.view ?? null;
  return (
    <section>
      <h3>{block.label}</h3>
      <p className="quiet">{block.note}</p>
      <form
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          void load(known.pick, true);
        }}
      >
        <label className="inline">
          <span>{block.prompt}</span>
          <List name={block.prompt} value={known.pick} options={offered(block.options)} onChoose={setChosen} />
        </label>
        <Button className="small">{block.action}</Button>
      </form>
      <Message note={note} />
      <p role="status" className="quiet">
        <AddingUp small waiting={busy} />
      </p>
      {look && (
        <div className="look">
          <div ref={result} tabIndex={-1}>
            {view ? <h4>{view.headline}</h4> : <NoFigures error={look.shown.error ?? "There is no answer."} />}
          </div>
          {view && (
            <>
              <p className="lead">{view.summary}</p>
              <Blocks key={look.pick} shown={look.shown} view={view} pick={look.pick} around={around} />
            </>
          )}
        </div>
      )}
    </section>
  );
}

/** A chart's own numbers, for a person who can't see it or wants them exactly. */
export function Numbers({ of, heads, rows }: { of: string; heads?: string[]; rows: string[][] }) {
  return (
    <details className="numbers">
      <summary aria-label={`The numbers: ${of}`}>The numbers</summary>
      <table>
        {heads && (
          <thead>
            <tr>
              {heads.map((head) => (
                <th key={head} scope="col">
                  {head}
                </th>
              ))}
            </tr>
          </thead>
        )}
        <tbody>
          {rows.map(([first, ...others]) => (
            <tr key={first}>
              <th scope="row">{first}</th>
              {others.map((value, at) => (
                <td key={at}>{value}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

const WIDE = 300; // of a line's own drawing, which is then stretched to fit
const HIGH = 56;

type Point = Of<"lines">["lines"][number]["points"][number];

const reached = (point: Point) => point.value + (point.unfinished ? " so far" : "");
const inWords = (point: Point) => `${point.label}: ${reached(point)}`;

/** A small line for each thing. Each has its own scale, from zero, so only its shape is compared. */
export function Small({
  block,
  model = false,
  onLook,
}: {
  block: Of<"lines">;
  model?: boolean; // whether there is one to ask on this computer
  onLook?: (pick: string) => Promise<void>;
}) {
  const { busy, note, act } = useAction();
  const ask = onLook && block.action ? onLook : null;
  return (
    <section>
      <div className="heading">
        <h3>{block.label}</h3>
        {ask && <Info about="line_year" />}
        {ask && <By agent={model} />}
      </div>
      <p className="quiet">{block.note}</p>
      <Message note={note} />
      <ul className="small-lines">
        {block.lines.map((line) => {
          const first = line.points[0];
          const last = line.points[line.points.length - 1];
          const most = Math.max(0, ...line.points.map((point) => point.size));
          const least = Math.min(0, ...line.points.map((point) => point.size));
          const x = (at: number) => (line.points.length > 1 ? (at / (line.points.length - 1)) * WIDE : WIDE / 2);
          const y = (size: number) => (most > least ? HIGH - 3 - ((size - least) / (most - least)) * (HIGH - 6) : HIGH / 2);
          const at = line.points.map((point, index) => `${x(index)},${y(point.size)}`);
          const whole = line.points.filter((point) => !point.unfinished).length;
          return (
            <li key={line.question}>
              <div className="line-head">
                <strong>{line.label}</strong>
                <div className="both">
                  {ask && line.pick !== null && (
                    <Button
                      className="small"
                      busy={busy}
                      aria-label={`${block.action}: ${line.label}`}
                      onClick={() => void act(() => ask(line.pick as string))}
                    >
                      {block.action}
                    </Button>
                  )}
                  <SeeRows question={line.question} of={line.label} />
                </div>
              </div>
              <div className="plot">
                <svg
                  viewBox={`0 0 ${WIDE} ${HIGH}`}
                  preserveAspectRatio="none"
                  role="img"
                  aria-label={line.points.map(inWords).join(", ")}
                >
                  <line className="zero" x1="0" x2={WIDE} y1={y(0)} y2={y(0)} />
                  <polyline points={at.slice(0, whole).join(" ")} />
                  {whole > 0 && whole < at.length && (
                    <polyline className="so-far" points={at.slice(whole - 1).join(" ")} />
                  )}
                </svg>
                <Readout
                  count={line.points.length}
                  slider={{
                    label: `${line.label}, one point at a time`,
                    said: (at) => inWords(line.points[at]!),
                  }}
                  left={(at) => (x(at) / WIDE) * 100}
                  tops={(at) => [(y(line.points[at]!.size) / HIGH) * 100]}
                >
                  {(at) => (
                    <p>
                      <strong>{reached(line.points[at]!)}</strong> {line.points[at]!.label}
                    </p>
                  )}
                </Readout>
              </div>
              <div className="ends">
                <span>
                  {first?.label}: {first?.value}
                </span>
                <span>
                  {last?.label}: {last?.value}
                  {last?.unfinished && " so far"}
                </span>
              </div>
              {line.note && <p className="note">{line.note}</p>}
              <Numbers
                of={line.label}
                rows={line.points.map((point) => [point.label, reached(point)])}
              />
            </li>
          );
        })}
      </ul>
    </section>
  );
}

const TALL = 1000; // of the drawing, which is then stretched to fit

/** One total step by step, beside how earlier ones grew. The slider only looks back: it changes the
 * sentence and the marker, and asks nothing. */
export function Growing({ block }: { block: Of<"buildup"> }) {
  const last = block.so_far.length - 1;
  const [back, setBack] = useState(0); // steps before the last one, so new figures don't move it
  const at = Math.max(0, last - back);
  const steps = block.usual.length;
  const top = block.marks[block.marks.length - 1]?.size ?? 1;
  const least = block.marks[0]?.size ?? 0;
  const inside = useId();
  const x = (step: number) => (steps > 1 ? (step / (steps - 1)) * TALL : TALL);
  const y = (size: number) => TALL - ((size - least) / (top - least)) * TALL;
  const path = (sizes: number[]) => sizes.map((size, step) => `${x(step)},${y(size)}`).join(" ");
  const percent = (of: number) => `${of / 10}%`;
  const band = [
    ...block.spread.map((span, step) => `${x(step)},${y(span.high)}`),
    ...block.spread.map((span, step) => `${x(step)},${y(span.low)}`).reverse(),
  ].join(" ");
  const now = block.so_far[at];
  const then = block.usual[at];
  const newest = block.so_far[last];
  if (!now || !then || !newest) return null;
  const said = `${now.label}: ${now.value}. By then, ${block.names.usual} had ${then.value}.`;
  return (
    <section className="growing">
      <Heading about="buildup">{block.label}</Heading>
      <ul className="key">
        <li className="so-far">{block.names.so_far}</li>
        {block.ends.length > 0 && <li className="end">{block.names.ends}</li>}
        <li className="usual">{block.names.usual}</li>
        <li className="spread">{block.names.spread}</li>
      </ul>
      <div className="room">
        <div
          className="drawing"
          role="img"
          aria-label={[
            `${newest.label}: ${newest.value}`,
            ...block.ends.map((end) => `${block.names.ends}, ${end.label}: ${end.value}`),
          ].join(". ")}
        >
          {block.marks.map((mark) => (
            <span key={mark.label} className={mark.size === 0 ? "mark zero" : "mark"} style={{ top: percent(y(mark.size)) }}>
              <span>{mark.value}</span>
            </span>
          ))}
          <svg viewBox={`0 0 ${TALL} ${TALL}`} preserveAspectRatio="none" aria-hidden="true">
            {/* An earlier one can go off the scale. The lines never do. */}
            <clipPath id={inside}>
              <rect width={TALL} height={TALL} />
            </clipPath>
            <polygon points={band} clipPath={`url(#${inside})`} />
            <polyline className="usual" points={path(block.usual.map((point) => point.size))} />
            {block.ends.map((end) => (
              <polyline
                key={end.label}
                className="end"
                points={`${x(last)},${y(newest.size)} ${TALL},${y(end.size)}`}
              />
            ))}
            <polyline className="so-far" points={path(block.so_far.map((point) => point.size))} />
          </svg>
          <span className="at" style={{ left: percent(x(at)), top: percent(y(now.size)) }} />
          {block.ends.map((end, index) => (
            <span key={end.label} className={index === 0 ? "ending low" : "ending"} style={{ top: percent(y(end.size)) }}>
              {end.value}
            </span>
          ))}
          {/* The slider below does this for the keyboard, and the table has the steps still to come. */}
          <Readout
            count={steps}
            left={(step) => x(step) / 10}
            tops={(step) => [block.so_far[step], block.usual[step]].flatMap((point) => (point ? [y(point.size) / 10] : []))}
          >
            {(step) => (
              <>
                <p>{block.usual[step]?.label}</p>
                {block.so_far[step] && (
                  <p className="so-far">
                    <strong>{block.so_far[step].value}</strong> {block.names.so_far}
                  </p>
                )}
                <p className="usual">
                  <strong>{block.usual[step]?.value}</strong> {block.names.usual}
                </p>
              </>
            )}
          </Readout>
        </div>
        <div className="ends">
          <span>{block.usual[0]?.label}</span>
          <span>{block.usual[steps - 1]?.label}</span>
        </div>
        {last > 0 && (
          <input
            type="range"
            aria-label="Look back"
            aria-valuetext={said}
            min={0}
            max={last}
            value={at}
            onChange={(event) => setBack(last - Number(event.target.value))}
          />
        )}
      </div>
      <p>{said}</p>
      {block.note && <p className="quiet">{block.note}</p>}
      <Numbers
        of={block.label}
        heads={["Day", block.names.so_far, block.names.usual]}
        rows={[
          ...block.usual.map((usual, step) => [usual.label, block.so_far[step]?.value ?? "none yet", usual.value]),
          ...block.ends.map((end) => [`${block.names.ends}, ${end.label}`, end.value, ""]),
        ]}
      />
      <SeeRows question={block.question} wide />
    </section>
  );
}

/** What the pack found worth a second look, each with the button that settles it. */
export function Looks({
  block,
  owner,
  asked,
  onReview,
}: {
  block: Of<"notices">;
  owner: boolean;
  asked: ReadonlySet<string>;
  onReview: () => void;
}) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  const meant = useMeant(block.items.map(({ form, values }) => pressed(form, values)).join(" "));
  return (
    <section>
      <Heading>{block.label}</Heading>
      <Message note={note} />
      <ul className="lines">
        {block.items.map((item) => {
          const key = pressed(item.form, item.values);
          return (
            <li key={key}>
              <div>
                <strong>{item.label}</strong>
                <p className="quiet">{item.detail}</p>
              </div>
              <div className="both">
                <SeeRows question={item.question} of={item.label} />
                {asked.has(key) ? (
                  <Button className="small" onClick={onReview}>
                    Waiting in To do
                  </Button>
                ) : owner && (
                  <Button className="small" busy={busy} onClick={() => meant() && void act(() => ask(item.form, item.values))}>
                    {item.action}
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <p className="quiet">{block.note}</p>
      {!owner && <p className="quiet">Only an owner can settle these.</p>}
    </section>
  );
}

/** Something only the person knows. The answers say all that they do, so pressing one approves it. */
export function OneQuestion({
  block,
  owner,
  onAnswered,
}: {
  block: Of<"asking">;
  owner: boolean;
  onAnswered: () => void;
}) {
  const { busy, note, act } = useAction();
  const meant = useMeant(block.question);
  const answer = (values: Record<string, string>) =>
    void act(async () => {
      const { proposal } = await post<{ proposal: string }>(`/api/forms/${block.form}`, { values });
      await post<Outcome>(`/api/proposals/${proposal}/approve`); // a refusal throws, with its reason
      onAnswered();
    });
  return (
    <section>
      <Heading>{block.label}</Heading>
      <Message note={note} />
      {block.detail.map((line) => (
        <p key={line}>{line}</p>
      ))}
      <div className="row">
        {owner && block.answers.map((one) => (
          <Button key={one.label} busy={busy} onClick={() => meant() && answer(one.values)}>
            {one.label}
          </Button>
        ))}
        <SeeRows question={block.question} />
      </div>
      <p className="quiet">{block.note}</p>
      {!owner && <p className="quiet">Only an owner can answer.</p>}
    </section>
  );
}

/** Lets every button in what a screen drew open its rows where it stands. */
export function Unfolding({
  pick,
  shown,
  around,
  children,
}: {
  pick: string | null;
  shown: ScreenShown;
  around: Pick<Around, "name" | "pack" | "owner" | "asked" | "onReview" | "onSteps" | "onGo">;
  children: ReactNode;
}) {
  const { name, pack, owner, asked, onReview, onSteps, onGo } = around;
  const rows = (id: string, onClose: () => void) => {
    const question = shown.questions.find((one) => one.id === id);
    const to = question?.opens;
    const title = pack.screens.find((one) => one.name === to?.screen)?.title;
    return question ? (
      <Rows
        key={`${id} ${shown.run_id}`}
        address={address(name, pick, id)}
        question={question}
        owner={owner}
        asked={asked}
        elsewhere={to && title && onGo ? { title, go: () => onGo(to, id) } : null}
        onClose={onClose}
        onReview={onReview}
        onSteps={() => onSteps({ id: shown.run_id })}
      />
    ) : null;
  };
  return <Unfolds.Provider value={rows}>{children}</Unfolds.Provider>;
}

const FEW = 7; // rows shown at first, so that what was pressed stays in view
const cents = (text: string) => Math.round(Number(text) * 100);

const WHOLE = 16; // characters: a date, an amount or a short name stays on one line

/** What a number was made from: the rows, how it was asked, and the query. */
export function Rows({
  address,
  question,
  owner,
  asked,
  elsewhere,
  onClose,
  onReview,
  onSteps,
}: {
  address: string;
  question: ScreenQuestion;
  owner: boolean;
  asked: ReadonlySet<string>;
  elsewhere: { title: string; go: () => void } | null; // a page with the same rows, to change them there
  onClose: () => void;
  onReview: () => void;
  onSteps: () => void;
}) {
  const [found, setFound] = useState<ScreenRows | null>(null);
  const [all, setAll] = useState(false);
  // By keyboard it is there at once. By mouse it unfolds.
  const [quick] = useState(() => document.activeElement?.matches(":focus-visible") ?? false);
  const heading = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const { busy, note, act } = useAction();
  useEffect(() => {
    heading.current?.focus();
    void act(async () => {
      setFound(await get<ScreenRows>(address));
    });
    // Once: a new question, or new figures, makes a new one of these.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const names = useContext(Named);
  // What a row's button sends is not for reading, so its column is not shown.
  const action = found?.action ?? null;
  const offered = action !== null && owner;
  const sent = action && found?.table ? found.table.columns.indexOf(action.column) : -1;
  const columns = (found?.table?.columns ?? []).map((name, at) => ({ name, at })).filter(({ at }) => at !== sent);
  const wanted = (row: unknown[]) => ({ ...action?.values, [action?.column ?? ""]: asText(row[sent]) });
  const keyOf = (row: unknown[]) => pressed(action?.form, wanted(row));
  const ask = useAsk();
  const every = found?.table?.rows ?? [];
  const some = all || every.length <= FEW + 1 ? every : every.slice(0, FEW);
  const hidden = every.length - some.length;
  const total = found?.total ?? null;
  const at = columns.findIndex(({ name }) => name === total?.column);
  const extra = columns.length - at - 1 + (offered && sent >= 0 ? 1 : 0); // cells after the amounts
  const rest = total && some.reduce((left, row) => left - cents(asText(row[columns[at]?.at ?? 0])), cents(total.value));
  const sum = (label: string, value: string) => (
    <tr role="row">
      <th role="rowheader" scope="row" colSpan={Math.max(1, at)}>
        {label}
      </th>
      <td role="cell" className="sum">{written(names, total?.column ?? "", value)}</td>
      {extra > 0 && <td role="cell" colSpan={extra} />}
    </tr>
  );
  return (
    <section className={quick ? "card behind" : "card behind unfolds"} aria-label="Behind this number">
      <div ref={heading} tabIndex={-1}>
        <Heading>{question.label}</Heading>
      </div>
      <Button className="small" onClick={onClose}>
        Close
      </Button>
      <Message note={note} />
      {question.error && <p className="note bad">There is no answer: {question.error}</p>}
      {busy && <Loading />}
      {found?.error && <p className="note bad">{found.error}</p>}
      {found?.table && found.table.rows.length === 0 && <p className="quiet">No rows count for this.</p>}
      {found?.table && found.table.rows.length > 0 && (
        <div ref={list} className="scroll" tabIndex={0} role="group" aria-label="Rows">
          {/* The roles are said again, because a phone's rows are no longer laid out as a table. */}
          <table role="table" className={at >= 0 ? "summing" : undefined}>
            <thead role="rowgroup">
              <tr role="row">
                {columns.map(({ name }) => (
                  <th key={name} role="columnheader">{headed(names, name)}</th>
                ))}
                {offered && sent >= 0 && <th role="columnheader">Change</th>}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {some.map((row, index) => (
                <tr key={index} role="row">
                  {columns.map(({ name, at }) => (
                    <td key={at} role="cell" className={name === total?.column ? "sum" : asText(row[at]).length > WHOLE ? "long" : ""}>
                      {written(names, name, asText(row[at]))}
                    </td>
                  ))}
                  {offered && sent >= 0 && (
                    <td role="cell">
                      {asked.has(keyOf(row)) ? (
                        <Button className="small" onClick={onReview}>
                          Waiting in To do
                        </Button>
                      ) : (
                        <Button className="small" busy={busy} onClick={() => void act(() => ask(action.form, wanted(row)))}>
                          {action.label}
                        </Button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
            {total !== null && at > 0 && (
              <tfoot role="rowgroup">
                {(hidden > 0 || found.truncated) &&
                  sum(found.truncated ? "All the others" : `${hidden} more`, ((rest ?? 0) / 100).toFixed(2))}
                {sum("Together", total.value)}
              </tfoot>
            )}
          </table>
        </div>
      )}
      {found?.truncated && all && (
        <p className="note">Only the first {every.length} rows are shown. The total counts all of them.</p>
      )}
      {(hidden > 0 || (elsewhere && every.length > 0)) && (
        <div className="row">
          {hidden > 0 && (
            <Button
              className="small"
              onClick={() => {
                setAll(true);
                list.current?.focus({ preventScroll: true }); // the button goes, and Escape is still for here
              }}
            >
              Show {found?.truncated ? `the first ${every.length}` : `all ${every.length}`}
            </Button>
          )}
          {elsewhere && every.length > 0 && (
            <Button className="link" onClick={elsewhere.go}>
              Open in {elsewhere.title}
            </Button>
          )}
        </div>
      )}
      <details>
        <summary>How it was asked</summary>
        <dl>
          {question.fields.map((field) => (
            <div key={field.name}>
              <dt>{field.name}</dt>
              <dd>{field.value}</dd>
            </div>
          ))}
        </dl>
        {question.sql && <pre>{question.sql}</pre>}
      </details>
      <Button className="go" onClick={onSteps}>
        See the steps
      </Button>
    </section>
  );
}
