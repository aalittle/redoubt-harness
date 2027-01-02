import { useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import {
  Failed,
  get,
  type Block,
  type Opens,
  type Pack,
  type Said as Sentences,
  type ScreenQuestion,
  type ScreenRows,
  type ScreenShown,
  type Since,
} from "./api";
import { pressed, useAsk } from "./AtOnce";
import { AddingUp, Failure, Loading, Message } from "./messages";
import { asText, Ending, Heading, plural, useAction, useMeant, when } from "./shared";
import { Offer } from "./Inquiry";
import { Choices } from "./Choices";
import { Finding } from "./Finding";
import { Add } from "./Taught";
import { Bars } from "./Bars";
import { Flow } from "./Flow";
import { Past } from "./Past";
import { headed, written } from "./cells";
import { Amount, Named, SeeRows, Unfolds, useUnfold } from "./SeeRows";
import type { Target } from "./Ask";
import { holding, useTold, Told } from "./Told";
import { Ways } from "./Ways";
import { Grids } from "./Grids";
import { Button } from "./parts";
import { Why } from "./Why";

export const OLD = 60_000; // ms. Coming back to the window sooner than this shows what is already here.

/** Where a screen is, or the closer look at one of its options, or the rows behind a question. */
export const address = (screen: string, pick: string | null = null, question: string | null = null) =>
  `/api/screens/${encodeURIComponent(screen)}` +
  (question === null ? "" : `/${encodeURIComponent(question)}`) +
  (pick === null ? "" : `?pick=${encodeURIComponent(pick)}`);

/** What everything that draws a screen's figures needs to know. */
type Around = {
  name: string; // the screen
  pack: Pack;
  owner: boolean;
  asked: ReadonlySet<string>; // changes that now wait in Review
  onReview: () => void;
  onSteps: (open: Target) => void;
  onLook?: (pick: string) => Promise<void>;
  onGo?: (to: Opens, question: string) => void; // to the screen that lists the rows of a question
};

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
  onReview,
  onSteps,
  start,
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
  onReview: () => void;
  onSteps: (open: Target) => void;
  start: string | null; // what the filters are set to at first
  onPick: (pick: string | null) => void; // what they are set to now, for a reload and Back
  left: Left | null; // the place to go back to, for a person who comes back
  back: { title: string; to: string } | null; // the screen that opened this one, and its address
  onGo: (to: Opens, from: Left) => void;
  onLook: (pick: string) => Promise<void>; // has the agent look into it, and opens that
  onFile?: { title: string; open: () => void } | null; // to the view that adds a file
}) {
  const [shown, setShown] = useState<ScreenShown | null>(null);
  const [pick, setPick] = useState<string | null>(start); // what the filters are set to
  // The filters as they were just set. If that can't be shown, they go back to what is.
  const [wanted, setWanted] = useState<string[] | null>(null);
  const loaded = useRef({ at: 0, changes: -1 });
  const newest = useRef(0);
  const seen = useRef(false); // something was shown
  const { busy, note, act } = useAction();

  const load = useCallback(
    (next: string | null) =>
      act(async () => {
        const mine = ++newest.current;
        try {
          const reply = await get<ScreenShown>(address(name, next)).catch((error: unknown) => {
            // The address can name something that was renamed or merged since. Then it starts afresh.
            const gone = !seen.current && next !== null && error instanceof Failed && error.status === 404;
            if (!gone) throw error;
            next = null;
            return get<ScreenShown>(address(name));
          });
          if (mine !== newest.current) return;
          seen.current = true;
          setShown(reply);
          setPick(next);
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
  const stepped = useRef(false); // to a closer look, which is read from its top
  const leftAt = useRef(left);
  const sent = useRef(back !== null); // by another screen, to the rows and not to what stands above them
  const way = useRef<HTMLParagraphElement>(null);
  const all = useRef<HTMLDivElement>(null);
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
      top.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      return;
    }
    if (!answered.current) return;
    answered.current = false;
    top.current?.focus();
  }, [shown]);
  const view = shown?.view ?? null;
  const around = {
    name, pack, owner, asked, onReview, onSteps, onLook,
    onGo: (to: Opens, question: string) => {
      const now = filters?.words.map((word) => word.chosen).join(".") ?? null;
      onGo(to, { pick: pick ?? now, question, scroll: window.scrollY });
    },
  };
  const filters = view?.blocks.find((block): block is Of<"filters"> => block.type === "filters");
  const lead = view?.blocks[0];
  const led = filters && lead?.type === "paragraph" ? lead : undefined; // what the filters are about comes first
  useEffect(() => {
    if (shown) onPick(pick);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shown, pick]);
  const picks = wanted ?? filters?.words.map((word) => word.chosen) ?? [];
  const change = (at: number, to: string) => {
    const next = picks.map((old, index) => (index === at ? to : old));
    setWanted(next);
    void load(next.join("."));
  };
  return (
    <div ref={all} className="figures" aria-busy={busy}>
      <Message note={note} />
      <AddingUp waiting={!shown && busy} />
      {shown?.error && <NoFigures error={shown.error} onAgain={() => void load(pick)} />}
      {shown && view && (
        <>
          {back && (
            <p ref={way} className="back">
              <a href={back.to}>Back to {back.title}</a>
            </p>
          )}
          <div ref={top} tabIndex={-1}>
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
              <Heading>{view.headline}</Heading>
            )}
          </div>
          {view.summary && <p className="lead">{owner ? view.summary : view.viewer || view.summary}</p>}
          {view.starts && owner && onFile && (
            <Button className="main start" onClick={onFile.open}>
              {onFile.title}
            </Button>
          )}
          {led && (
            <Unfolding pick={pick} shown={shown} around={around}>
              <Passage key={`${pick} ${holding(led)}`} block={led} around={around} />
            </Unfolding>
          )}
          {filters && (
            <div className="finding">
              <div className={led ? "filters named" : "filters"}>
                {filters.words.map((word, at) =>
                  word.text !== null ? (
                    <div key={word.name} className="field">
                      {!led && <span aria-hidden="true">{word.name}</span>}
                      <Finding word={word} onFind={(to) => change(at, to)} />
                    </div>
                  ) : word.options.length === 0 ? null : (
                    <div key={word.name} className="field">
                      {!led && <span aria-hidden="true">{word.name}</span>}
                      <Choices word={word} chosen={picks[at] ?? word.chosen} named={led !== undefined} onChoose={(to) => change(at, to)} />
                    </div>
                  ),
                )}
              </div>
              <p role="status" className="heard">
                {wanted ? "Looking…" : `${view.headline.replace(/\.$/, "")}. ${view.summary}`}
              </p>
            </div>
          )}
          <Blocks
            shown={shown}
            view={view}
            pick={pick}
            led={led !== undefined}
            onCloser={(to) => {
              stepped.current = true;
              void load(to);
            }}
            around={around}
          />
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

const OF: Partial<Record<Block["type"], string>> = { notices: "notices", grid: "grid" };
/** What explains a screen: the kind of page, then its parts. */
export const explains = (blocks: Block[], page = "figures") => [
  ...new Set([page, "rows", ...blocks.flatMap(({ type }) => OF[type] ?? [])]),
];

/** A paragraph among a screen's blocks, and the buttons that settle what it says. */
function Passage({
  block,
  onPick,
  around: { owner, asked, onReview, onGo },
}: {
  block: Sentences;
  onPick?: (pick: string) => void;
  around: Around;
}) {
  return (
    <Told start={block.start} said={block.said} onPick={onPick} onGo={onGo}>
      {owner && block.ways.length > 0 && <Ways ways={block.ways} asked={asked} onReview={onReview} />}
    </Told>
  );
}

/** A screen's blocks, the rows behind the one that was pressed, and what is left out. */
function Blocks({
  shown,
  view,
  pick,
  led = false,
  onCloser,
  around,
}: {
  shown: ScreenShown;
  view: NonNullable<ScreenShown["view"]>;
  pick: string | null;
  led?: boolean; // its first paragraph stands above the filters already
  onCloser?: (pick: string) => void; // opens a closer look, in place of all this
  around: Around;
}) {
  const { owner, asked, onReview } = around;
  const grids = view.blocks.filter((block): block is Of<"grid"> => block.type === "grid");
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
        block.type === "paragraph" && led && index === 0 ? null : block.type === "paragraph" ? (
          <Passage key={`${pick} ${index} ${holding(block)}`} block={block} onPick={onCloser} around={around} />
        ) : block.type === "past" ? (
          <Past key={index} block={block} onGo={around.onGo && ((to) => around.onGo?.(to, block.question))} />
        ) : block.type === "flow" ? (
          <Flow key={index} block={block} />
        ) : block.type === "bars" ? (
          <Bars key={index} block={block} />
        ) : block.type === "inquiry" && around.onLook && block.here ? (
          <Why
            key={block.pick}
            block={block}
            model={around.pack.no_model === null}
            onLook={around.onLook}
            onSteps={around.onSteps}
          >
            <Passage block={block.about} around={around} />
          </Why>
        ) : block.type === "inquiry" && around.onLook ? (
          <Offer key={index} block={block} model={around.pack.no_model === null} onLook={around.onLook}>
            <Passage block={block.about} around={around} />
          </Offer>
        ) : block.type === "listing" ? (
          <Parts
            key={index}
            block={block}
            onCloser={around.onGo && ((to, place) => around.onGo?.({ screen: around.name, pick: to }, place))}
          />
        ) : block.type === "notices" ? (
          <Looks
            key={index}
            block={block}
            owner={owner}
            asked={asked}
            onReview={onReview}
          />
        ) : block.type === "adding" ? (
          owner && <Adding key={index} block={block} />
        ) : block.type === "grid" && block === grids[0] ? (
          <Grids key={index} grids={grids} owner={owner} onGo={around.onGo} />
        ) : null,
      )}
      <Ending limits={view.limits} about={explains(view.blocks)} />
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

type Closer = (pick: string, place: string) => void;

/** The button of a row with a closer look. It opens as another screen does, with a way back to the row. */
function Look({ of, list, pick, onCloser }: { of: string; list: string; pick: string; onCloser: Closer }) {
  // Not the question: rows can share it, and the way back leads to this one.
  const place = `${list}: ${pick}`;
  return (
    <Button className="small" data-question={place} onClick={() => onCloser(pick, place)}>
      Look closer<span className="heard"> at {of}</span>
    </Button>
  );
}

function Parts({ block, onCloser }: { block: Of<"listing">; onCloser?: Closer }) {
  const most = Math.max(0, ...block.rows.map((row) => row.high ?? row.size));
  if (block.rows.some((row) => row.details.length > 0 || row.pick !== null)) {
    return (
      <section>
        <h3>{block.label}</h3>
        <Described
          list={block.label}
          items={block.rows.map((row) => ({ ...row, question: row.question ?? block.question }))}
          top={most}
          onCloser={onCloser}
        />
        <p className="quiet">{block.note}</p>
        {onCloser && block.rows.some((row) => row.pick !== null) && <SeeRows question={block.question} wide />}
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
  list,
  items,
  top,
  onCloser,
}: {
  list: string;
  items: (Of<"listing">["rows"][number] & { question: string })[];
  top: number;
  onCloser?: Closer;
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
              {item.high !== null && (
                <span className="maybe" style={{ width: `${share(item.high, top) - share(item.size, top)}%` }} />
              )}
            </span>
            {item.details.map((detail, index) => (
              <p key={index} className="quiet">
                {detail}
              </p>
            ))}
          </div>
          {item.pick !== null && onCloser ? (
            <Look of={item.label} list={list} pick={item.pick} onCloser={onCloser} />
          ) : (
            <SeeRows of={item.label} question={item.question} />
          )}
        </li>
      ))}
    </ul>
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
  const { busy, note, act, clear } = useAction();
  // Once one of them is decided, also right below, it is no longer true that nothing has changed.
  const waits = block.items.filter(({ form, values }) => asked.has(pressed(form, values))).length;
  const waited = useRef(waits);
  useEffect(() => {
    if (waits < waited.current) clear();
    waited.current = waits;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [waits]);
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
                    Waiting in Review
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
                          Waiting in Review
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
