import { useCallback, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Agent } from "./Agent";
import type { Given } from "./Typed";
import {
  get,
  postQuietly,
  type Block,
  type ListedRow,
  type Opens,
  type Pack,
  type Proposal,
  type Run,
  type ScreenShown,
  type Since,
  type Way,
} from "./api";
import { Together } from "./Beside";
import { AtOnce, pressed, useAsk } from "./AtOnce";
import { address, Changed, explains, Figures, Growing, NoFigures, OLD, OneQuestion, share, Small, Unfolding, type Left } from "./Figures";
import { thisMonth } from "./dates";
import { Unfolds, useUnfold } from "./SeeRows";
import { decided, none, unsaved } from "./drafts";
import { Looking, Offer } from "./Inquiry";
import { Needed, Theirs, type Waits } from "./Needs";
import { AddingUp, Failure, Message, useStandIn } from "./messages";
import { Models } from "./Models";
import { Button, Pressable } from "./parts";
import { Ending, useAction } from "./shared";
import { Review } from "./Review";
import { Taught } from "./Taught";
import { Ask, type Target, type Wanted } from "./Ask";
import { FILES, LIMITS, looksAt, MODEL, REVIEW, spots, STEPS, TAUGHT, viewOf } from "./views";

type Around = {
  pack: Pack;
  name: string; // the letter's own screen
  owner: boolean;
  mended: number;
  onChanged: () => void;
  onAnswered: () => void; // something the letter asked, so its words are now different
  onReview: () => void;
  onSteps: (open: Target) => void;
  asked: ReadonlySet<string>; // changes asked for here, that now wait in To do
  onAsked: (key: string, proposal: string) => void;
  onLook: (pick: string) => Promise<void>;
  onGo: (to: Opens, question: string) => void; // to the screen that lists the same rows
};

/** The pack's page of sentences, and the views beside it, one at a time. The page knows how to set
 * a sentence and open what is behind it, and not what any of it is about. */
export function Letter({
  pack,
  owner,
  looks,
  changes,
  open,
  onOpen,
  needs,
  theirs,
  settlers,
  onWaiting,
  asked,
  onAsk,
  onChanged,
  onReview,
  onSteps,
  onLook,
  askedOn,
  given,
  onTaken,
  onElsewhere,
  mended,
  files,
  newFiles,
  wanted,
  to,
  proofs,
  pick,
  parts,
  turns,
  onPick,
  leftAt,
  back,
  onGo,
}: {
  pack: Pack;
  owner: boolean;
  looks: number;
  changes: number;
  open: string | null; // the view that is open, by name. null: the letter
  onOpen: (view: string | null) => void;
  needs: Waits; // what waits for this person, the same everywhere
  theirs: Waits; // what waits, also for a person who can't settle it
  settlers: string[]; // who can
  onWaiting: () => void; // other changes wait for approval than before
  asked: string | null; // the sentence that is answered under Ask
  onAsk: (sentence: string | null, run: string | null) => void;
  onChanged: () => void;
  onReview: () => void;
  onSteps: (open: Target) => void;
  onLook: (pick: string) => Promise<void>; // has the agent look into it, and opens that
  askedOn: string | null; // the view it was asked on
  given: Given | null; // words typed on one screen that belong on another
  onTaken: () => void;
  onElsewhere: ((screen: string, text: string) => void) | null; // null: only an owner can change anything
  mended: number; // times everything was read again after trouble
  newFiles: number; // in the person's folder, not added yet
  files: ReactNode; // the view that adds a file, or null where the pack takes none
  wanted: Wanted | null; // which steps to show under Ask
  to: (run: Run) => string; // the address of something that was asked before
  proofs: ReactNode; // the three promises, for the page that has them
  pick: string | null; // what the lists of the open view are set to at first
  parts: string[]; // the steps of it that belong in this place. None: all of them
  turns: number; // times that the address was changed by a link or by Back. The open view starts again
  onPick: (pick: string | null) => void; // what they are set to now
  leftAt: Left | null; // where on the open view the person was when they left it
  back: { title: string; to: string } | null; // the view they came from, and its address
  onGo: (to: Opens, from: Left) => void;
}) {
  const name = pack.letter?.name ?? null; // a pack without one has only the other views
  const [shown, setShown] = useState<ScreenShown | null>(null);
  const loaded = useRef({ at: 0, changes: -1 });
  const newest = useRef(0);
  const { busy, note, act } = useAction();
  const load = useCallback(
    () =>
      act(async () => {
        if (name === null) return;
        const mine = ++newest.current;
        const reply = await get<ScreenShown>(address(name));
        if (mine !== newest.current) return;
        // The same words again: keep them, so that what the person has open stays open.
        setShown((old) => (old && same(old, reply) ? old : reply));
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [name],
  );
  useEffect(() => {
    const { at, changes: then } = loaded.current;
    if (then === changes && Date.now() - at < OLD) return;
    loaded.current = { at: Date.now(), changes };
    void load();
  }, [load, looks, changes]);

  // The button that was pressed is gone by then, so the keyboard goes to the new words.
  const words = useRef<HTMLDivElement>(null);
  const answered = useRef(false);
  useEffect(() => {
    if (!answered.current) return;
    answered.current = false;
    words.current?.focus();
  }, [shown]);
  const onAnswered = () => {
    answered.current = true;
    onChanged();
  };

  // What this member had not seen yet. Reading the letter is what counts as looking.
  const [news, setNews] = useState<Since | "lost" | null>(null);
  const [waiting, setWaiting] = useState<ReadonlySet<string> | null>(null); // null: can't tell
  const look = useCallback(async () => {
    const [since, proposals] = await Promise.allSettled([
      postQuietly<Since>("/api/visit"),
      get<{ proposals: Proposal[] }>("/api/proposals"),
    ]);
    setNews(since.status === "fulfilled" ? since.value : "lost");
    setWaiting(proposals.status === "fulfilled" ? new Set(proposals.value.proposals.map(({ id }) => id)) : null);
  }, []);
  useEffect(() => {
    void look();
  }, [look, looks, changes, mended]);
  // What was asked for here, and as which proposal. Once that is decided, its button works again.
  const [sent, setSent] = useState<ReadonlyMap<string, string>>(new Map());
  const asks = new Set([...sent].filter(([, id]) => waiting === null || waiting.has(id)).map(([key]) => key));
  const [askedFor, setAskedFor] = useState(0); // times, so that an open Review looks again
  const onAsked = (key: string, proposal: string) => {
    setAskedFor((n) => n + 1);
    setWaiting((before) => before && new Set(before).add(proposal));
    setSent((before) => new Map(before).set(key, proposal));
  };

  // Kept here, so that new figures don't bring them back. Nothing is saved.
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const onHide = (id: string | null) => setHidden((before) => (id === null ? new Set() : new Set(before).add(id)));

  // What was typed on a screen and not saved. It is kept here, because a screen is gone while another
  // view is open. A switch of profile starts this page again, so nobody finds what another one typed.
  const [drafts, setDrafts] = useState(none);
  const loose = owner && unsaved(drafts); // nobody else can save it, so there is nothing to lose
  useEffect(() => {
    if (!loose) return;
    const ask = (event: BeforeUnloadEvent) => event.preventDefault(); // the browser asks, in its own words
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [loose]);

  const count = waiting === null ? null : waiting.size;
  useEffect(() => {
    if (count !== null) onWaiting();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [count]);

  // The letter is long. Whoever comes back to it is where they left it, and the keyboard is on it.
  const home = open === null;
  const looking = looksAt(open);
  const items = spots(pack, owner).find(({ id }) => id === "items")?.views[0];
  const left = useRef(0);
  const went = useRef(false);
  useLayoutEffect(() => {
    if (!home) {
      went.current = true;
      return;
    }
    if (went.current) {
      words.current?.focus({ preventScroll: true });
      window.scrollTo(0, left.current);
    }
    const scrolled = () => {
      left.current = window.scrollY;
    };
    window.addEventListener("scroll", scrolled);
    return () => window.removeEventListener("scroll", scrolled);
  }, [home]);
  const view = shown?.view ?? null;
  // It opens with the sentences, and what needs the person beside them. What a chart shows, and what
  // can be looked into, stand beside the rest.
  const all = (view?.blocks ?? []).map((block, index) => ({ block, index }));
  const ends = all.find(({ block }) => block.type !== "paragraph")?.index ?? all.length;
  const isSide = ({ block }: { block: Block }) => block.type === "buildup" || block.type === "inquiry";
  const rest = all.slice(ends);
  const side = rest.filter(isSide);
  const broken = shown?.questions.filter(({ error }) => error !== null) ?? [];
  const around: Around = {
    pack, name: name ?? "", owner, mended, onChanged, onAnswered, onReview, onSteps, asked: asks, onAsked, onLook,
    onGo: (to, question) => onGo(to, { pick: null, question, scroll: window.scrollY }),
  };
  const part = ({ block, index }: { block: Block; index: number }) =>
    shown && (
      <Part
        // What is open under a sentence that still says the same things outlives new figures. The
        // rest starts again.
        key={block.type === "paragraph" ? holding(block, index) : `${shown.run_id} ${index}`}
        block={block}
        shown={shown}
        around={around}
      />
    );
  return (
    <div className="letter">
      <AtOnce view={open} onAsked={onAsked} onChanged={onChanged}>
      <Message note={note} />
      {name !== null && <article className="sheet" hidden={!home}>
        <div ref={words} className="words" tabIndex={-1}>
          <Coming waiting={!shown && busy} />
          {shown?.error && <NoFigures error={shown.error} />}
          {shown && view && (
            <Unfolding pick={null} shown={shown} around={around}>
              {all.slice(0, Math.min(1, ends)).map(part)}
              <div className="pair">
                {ends > 1 && <div className="column lead">{all.slice(1, ends).map(part)}</div>}
                {owner ? <Needed needs={needs} onOpen={onReview} /> : <Theirs needs={theirs} who={settlers} />}
              </div>
              {view.starts && owner && files !== null && (
                <Button className="main start" onClick={() => onOpen(FILES)}>
                  {viewOf(pack, FILES, null, owner).title}
                </Button>
              )}
              {rest.length > 0 && (
                <div className="pair">
                  <div className="column">{rest.filter((one) => !isSide(one)).map(part)}</div>
                  <div className="column aside">
                    {side.map(part)}
                    {broken.length > 0 && (
                      <Failure
                        title="Part of this page couldn’t be added up."
                        why={`Missing: ${broken.map(({ label }) => label).join(", ")}. The amounts that are shown are right.`}
                        onAgain={() => void load()}
                      />
                    )}
                    <p className="quiet made">
                      Added up by code. No model was used.{" "}
                      <Button className="link" onClick={() => onSteps({ id: shown.run_id })}>
                        See every step
                      </Button>
                    </p>
                  </div>
                </div>
              )}
              {news && <Changed news={news} />}
              <Ending limits={view.limits} about={[...explains(view.blocks, "letter"), "since"]} />
            </Unfolding>
          )}
        </div>
      </article>}
      {!home && (
        <Paper
          // Ask reads the address itself, so that what is typed in it outlives the next answer.
          key={open === STEPS ? STEPS : `${open} ${pick ?? ""} ${turns}`}
          title={viewOf(pack, open, pick, owner).title}
          wide={open === STEPS}
        >
          {looking !== null ? (
            <Looking
              pick={looking}
              onLook={onLook}
              from={viewOf(pack, askedOn, null, owner).title}
              onBack={() => onOpen(askedOn)}
              onSteps={onSteps}
              onFound={look}
              onAsk={(run) => onAsk(null, run)}
            />
          ) : open === REVIEW ? (
            <Review
              key={mended}
              pack={pack}
              owner={owner}
              needs={needs}
              news={changes + askedFor}
              onChanged={onChanged}
              onSteps={onSteps}
              onTeach={() => onOpen(TAUGHT)}
              onItems={items ? { title: items.title, open: () => onOpen(items.name) } : null}
              onDecided={(id, approved) => setDrafts((all) => decided(all, id, approved))}
              mended={mended}
              asked={asks}
              hidden={hidden}
              onHide={onHide}
              onOpen={onOpen}
              newFiles={newFiles}
            />
          ) : open === STEPS ? (
            <Ask
              pack={pack}
              owner={owner}
              changes={changes}
              asked={asked}
              run={pick}
              wanted={wanted}
              given={given?.screen === "" ? given : null}
              waiting={asks}
              to={to}
              onOpen={onAsk}
              onTaken={onTaken}
              onWaiting={onAsked}
              onChanged={onChanged}
              onReview={onReview}
              onSteps={onSteps}
              onLook={onLook}
              onElsewhere={onElsewhere}
            />
          ) : open === FILES ? (
            files
          ) : open === TAUGHT ? (
            <Taught key={mended} pack={pack} owner={owner} changes={changes} asked={asks} onChanged={onChanged} onReview={onReview} />
          ) : open === MODEL ? (
            <Models key={mended} owner={owner} looks={looks} changes={changes} onChanged={onChanged} />
          ) : open === LIMITS ? (
            <Agent key={mended} pack={pack} owner={owner} changes={changes} proofs={proofs} onChanged={onChanged} />
          ) : (
            <Figures
              name={open}
              pack={pack}
              owner={owner}
              looks={looks}
              changes={changes}
              asked={asks}
              onAsked={onAsked}
              drafts={drafts}
              onDrafts={setDrafts}
              onChanged={onChanged}
              onReview={onReview}
              onSteps={onSteps}
              given={given?.screen === open ? given : null}
              onTaken={onTaken}
              onElsewhere={onElsewhere}
              start={pick}
              parts={parts}
              onPick={onPick}
              left={leftAt}
              back={back}
              onGo={onGo}
              onLook={onLook}
              onFile={files === null ? null : { title: viewOf(pack, FILES, null, owner).title, open: () => onOpen(FILES) }}
            />
          )}
        </Paper>
      )}
      </AtOnce>
    </div>
  );
}

/** Before the first figures are here: words first, then the shape of the page. */
function Coming({ waiting }: { waiting: boolean }) {
  const standIn = useStandIn(waiting);
  if (standIn === null) return null;
  return (
    <div className={`coming loading ${standIn}`} aria-hidden={standIn === "going" || undefined}>
      <h1 role="status">Adding up {thisMonth()}.</h1>
      <div className="pair" aria-hidden="true">
        <span className="shape" />
        <span className="shape" />
      </div>
      <div className="pair" aria-hidden="true">
        <span className="shape tall" />
        <span className="shape tall" />
      </div>
    </div>
  );
}

/** A sentence is the same one while its numbers come from the same questions. */
const holding = ({ said }: Extract<Block, { type: "paragraph" }>, index: number) =>
  `${index} ${said.map((piece) => (typeof piece === "string" ? "" : piece.question)).join(" ")}`;

const same = (a: ScreenShown, b: ScreenShown) =>
  JSON.stringify([a.view, a.error, a.questions]) === JSON.stringify([b.view, b.error, b.questions]);

/** A view that was opened. The keyboard goes to it, also after a reload or Back. */
function Paper({
  title,
  wide = false,
  children,
}: {
  title: string;
  wide?: boolean; // for two things side by side
  children: ReactNode;
}) {
  const paper = useRef<HTMLElement>(null);
  useEffect(() => {
    paper.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, []);
  return (
    <section ref={paper} className={`sheet paper ${wide ? "wide" : ""}`} tabIndex={-1} aria-label={title}>
      {children}
    </section>
  );
}

/** One block of the letter. Sentences, a question and the way to the queue have a place in it. */
function Part({ block, shown, around }: { block: Block; shown: ScreenShown; around: Around }) {
  const [open, setOpen] = useState<number | null>(null); // which of its facts is pressed
  const pressed = useRef<HTMLElement | null>(null); // where the keyboard goes when it closes
  const unfold = useContext(Unfolds);
  if (block.type === "queue_link") {
    if (!around.owner) return null; // only an owner can decide there
    return (
      <p>
        <Button className="link" onClick={around.onReview}>
          {block.label}
        </Button>
      </p>
    );
  }
  if (block.type === "asking") {
    return (
      <div className="opened">
        <OneQuestion block={block} owner={around.owner} onAnswered={around.onAnswered} />
      </div>
    );
  }
  if (block.type === "inquiry") {
    return (
      <Offer block={block} model={around.pack.no_model === null} onLook={around.onLook}>
        <Part block={{ type: "paragraph", ...block.about }} shown={shown} around={around} />
      </Offer>
    );
  }
  if (block.type === "buildup" || block.type === "lines") {
    return <div className="chart">{block.type === "buildup" ? <Growing block={block} /> : <Small block={block} />}</div>;
  }
  if (block.type === "beside") return <Together block={block} />;
  if (block.type === "listing") {
    return (
      <div className="opened">
        <Parts label={block.label} rows={block.rows} note={block.note} busy={false} onPick={() => undefined} />
      </div>
    );
  }
  if (block.type !== "paragraph") return null;
  const said = (
    <>
      {block.start && (
        <>
          <strong>{block.start}</strong>{" "}
        </>
      )}
      {block.said.map((piece, index) =>
        typeof piece === "string" ? (
          piece
        ) : piece.pick !== null || piece.rows ? (
          <Pressable
            key={index}
            open={open === index}
            onPress={(element) => {
              pressed.current = element;
              setOpen(open === index ? null : index);
            }}
          >
            {piece.text}
          </Pressable>
        ) : (
          <span key={index}>{piece.text}</span>
        ),
      )}
    </>
  );
  const fact = open === null ? undefined : block.said[open];
  const close = () => {
    setOpen(null);
    pressed.current?.focus();
  };
  return (
    <>
      {block.title ? <h1>{said}</h1> : <p>{said}</p>}
      {around.owner && block.ways.length > 0 && <Ways ways={block.ways} around={around} />}
      {fact !== undefined && typeof fact !== "string" && (
        <div
          className={fact.pick === null ? "opened" : undefined}
          onKeyDown={(event) => {
            if (event.key === "Escape") close();
          }}
        >
          {fact.pick === null ? (
            unfold(fact.question, close)
          ) : (
            <Behind key={`${shown.run_id} ${open}`} pick={fact.pick} around={around} onClose={close} />
          )}
        </div>
      )}
    </>
  );
}

/** The buttons that settle what a paragraph says. */
function Ways({ ways, around }: { ways: Way[]; around: Around }) {
  const ask = useAsk();
  const { busy, note, act } = useAction();
  return (
    <div>
      <Message note={note} />
      <div className="settles">
      {ways.map((way) => {
        const key = pressed(way.form, way.values);
        return around.asked.has(key) ? (
          <Button key={key} className="small" onClick={around.onReview}>
            Waiting in To do
          </Button>
        ) : (
          <Button key={key} className="small" busy={busy} onClick={() => void act(() => ask(way.form, way.values))}>
            {way.label}
          </Button>
        );
      })}
      </div>
    </div>
  );
}

/** What a number is made of, when that is not rows: its parts, and then theirs. */
function Behind({ pick, around, onClose }: { pick: string; around: Around; onClose: () => void }) {
  const [trail, setTrail] = useState<{ pick: string; shown: ScreenShown }[]>([]); // the last is seen
  const heading = useRef<HTMLHeadingElement>(null);
  const newest = useRef(0);
  const { busy, note, act } = useAction();
  const here = trail[trail.length - 1];
  const look = (next: string) =>
    act(async () => {
      const mine = ++newest.current;
      const found = await get<ScreenShown>(address(around.name, next));
      if (mine === newest.current) setTrail((before) => [...before, { pick: next, shown: found }]);
    });
  useEffect(() => {
    void look(pick);
    // Once: another fact makes another one of these.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    heading.current?.focus();
  }, [trail.length]);

  const view = here?.shown.view ?? null;
  const back = trail[trail.length - 2];
  return (
    <section className="opened" aria-label="Behind this number">
      <Message note={note} />
      <p role="status" className="quiet">
        <AddingUp small waiting={busy} />
      </p>
      {here && (
        <Unfolding key={here.shown.run_id} pick={here.pick} shown={here.shown} around={around}>
          <h2 ref={heading} tabIndex={-1}>
            {view?.headline ?? "No figures"}
          </h2>
          {here.shown.error && <NoFigures error={here.shown.error} />}
          {view?.summary && <p>{view.summary}</p>}
          {view?.blocks.map((block, index) =>
            block.type === "listing" ? (
              <Parts
                key={index}
                label={block.label === view.headline ? null : block.label}
                rows={block.rows}
                note={block.note}
                busy={busy}
                onPick={(next) => void look(next)}
              />
            ) : block.type === "lines" ? (
              <Small key={index} block={block} />
            ) : null,
          )}
        </Unfolding>
      )}
      <div className="ways">
        {back && (
          <Button className="link" onClick={() => setTrail((before) => before.slice(0, -1))}>
            Back to {back.shown.view?.headline ?? "the last one"}
          </Button>
        )}
        <Button className="link" onClick={onClose}>
          Close
        </Button>
      </div>
    </section>
  );
}

function Parts({
  label,
  rows,
  note,
  busy,
  onPick,
}: {
  label: string | null;
  rows: ListedRow[];
  note: string;
  busy: boolean;
  onPick: (pick: string) => void;
}) {
  const most = Math.max(0, ...rows.map((row) => row.high ?? row.size));
  return (
    <>
      {label && <h3>{label}</h3>}
      <ul>
        {rows.map((row, at) => (
          <Portion key={`${at} ${row.label}`} row={row} most={most} busy={busy} onPick={onPick} />
        ))}
      </ul>
      <p className="quiet">{note}</p>
    </>
  );
}

/** One part. It opens its own parts, or its rows under it. */
function Portion({
  row,
  most,
  busy,
  onPick,
}: {
  row: ListedRow;
  most: number;
  busy: boolean;
  onPick: (pick: string) => void;
}) {
  const { pick, question } = row;
  const { open, button, toggle, rows } = useUnfold(question ?? "");
  const inside = (
    <>
      <span className="what">
        {row.label}
        {row.details.map((detail) => (
          <small key={detail}>{detail}</small>
        ))}
      </span>
      {most > 0 && (
        <span className="bar" aria-hidden="true">
          <span style={{ width: `${share(row.size, most)}%` }} />
          {row.high !== null && (
            <span className="maybe" style={{ width: `${share(row.high, most) - share(row.size, most)}%` }} />
          )}
        </span>
      )}
      <strong>{row.value}</strong>
    </>
  );
  if (pick === null && question === null) {
    return (
      <li>
        <div className="part">{inside}</div>
      </li>
    );
  }
  return (
    <li>
      <Button
        ref={button}
        className="part"
        busy={busy}
        aria-expanded={pick === null ? open : undefined}
        onClick={() => (pick !== null ? onPick(pick) : toggle())}
      >
        {inside}
      </Button>
      {rows}
    </li>
  );
}
