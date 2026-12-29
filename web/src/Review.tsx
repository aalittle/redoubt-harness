import { useCallback, useEffect, useRef, useState } from "react";
import { get, post, type Outcome, type Pack, type Proposal, type Queue, type ScreenShown } from "./api";
import { Checks } from "./Checks";
import { collapse } from "./collapse";
import { address } from "./Figures";
import { guessing } from "./guessing";
import { lands } from "./handback";
import { CantTell, Empty, Loading, Message } from "./messages";
import { counted, Needed, type Waits } from "./Needs";
import { Button } from "./parts";
import { ModelProgress } from "./Progress";
import { Questions } from "./Questions";
import { Reminders } from "./Reminders";
import { Signature } from "./Signature";
import { without } from "./asked";
import { asText, done, Ending, Heading, NoModel, plural, sentence, useAction, useMeant, when } from "./shared";
import type { Target } from "./Ask";

const stay = async () => undefined; // while the model suggests, no row closes
const NO_QUEUE: Queue = { items: [], choices: [], sections: [], first: [], aside: null, undo: "" };

const stored = (payload: Proposal["payload"]): [string, string][] =>
  Object.entries(payload).map(([name, value]) => [sentence(name), asText(value)]);

/** Where a change was asked for, in words: the server says "web form: people". */
const from = (source: string) =>
  source.startsWith("web form: ") ? "on this page"
  : source.startsWith("command: ") ? "in the terminal"
  : source === "memory" ? "to be remembered"
  : sentence(source);

/** A payload with lists inside it reads badly, so if the pack describes it, that goes first. */
const folded = (proposal: Proposal) =>
  proposal.summary.length > 0 &&
  Object.values(proposal.payload).some((value) => typeof value === "object" && value !== null);

/** What a card's buttons are called to a screen reader, or a list of cards would be a list of
 * buttons with one name. */
const named = (proposal: Proposal, at: number, all: number) => {
  const words = Object.values(proposal.payload).filter((value) => typeof value === "string");
  return [sentence(proposal.kind), ...(words.length > 0 ? words : [`${at + 1} of ${all}`])].join(", ");
};

export function Review({
  pack,
  owner,
  needs,
  news,
  onChanged,
  onSteps,
  onTeach,
  onItems,
  onDecided,
  mended,
  asked,
  hidden,
  onHide,
  onOpen,
  newFiles,
}: {
  pack: Pack;
  owner: boolean;
  needs: Waits; // the same number as in the places and on the first page
  news: number; // grows each time something may wait here that didn't before
  onChanged: () => void;
  onSteps: (open: Target) => void;
  onTeach: () => void; // to the forms, which are in a view of their own
  onItems: { title: string; open: () => void } | null; // where the pack lists all of them
  onDecided: (id: string, approved: boolean) => void; // a view may still have what was typed for it
  mended: number; // times everything was read again after trouble
  asked: ReadonlySet<string>; // changes asked for on this page that now wait here
  hidden: ReadonlySet<string>; // reminders that the person put away
  onHide: (id: string | null) => void;
  onOpen: (view: string) => void;
  newFiles: number; // in the person's folder, not added yet
}) {
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [queue, setQueue] = useState<Queue>(NO_QUEUE);
  const [read, setRead] = useState(false); // the last look worked, so an empty list is really empty
  // Any look worked. What was asked stays on the page after one that failed, and can't be answered.
  const [ever, setEver] = useState(false);
  const [beside, setBeside] = useState<ScreenShown | "lost" | null>(null); // the pack's checks and reminders
  const [pulled, setPulled] = useState<ReadonlySet<string>>(new Set()); // groups to ask about, not to sign for
  // The ids of unticked rows. Here and not in each group, because the button for all of them counts.
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const { busy, note, act } = useAction();

  const hasQueue = pack.queue !== null; // not the object: that is new after every reload
  const toDo = pack.to_do;
  const latest = useRef(0); // the newest read. An older one that comes in later is not shown
  /** What was read last stays on the page meanwhile, so that nothing moves. `before` gets what was
   * read before it is shown. */
  const load = useCallback(async (before?: (proposals: Proposal[], queue: Queue) => Promise<void>) => {
    const turn = ++latest.current;
    try {
      const [p, q] = await Promise.all([
        get<{ proposals: Proposal[] }>("/api/proposals"),
        hasQueue ? get<Queue>("/api/queue") : Promise.resolve(NO_QUEUE),
      ]);
      if (turn !== latest.current) return;
      await before?.(p.proposals, q);
      if (turn !== latest.current) return;
      setProposals(p.proposals);
      setQueue(q);
      setRead(true);
      setEver(true);
    } catch (error) {
      if (turn === latest.current) setRead(false);
      throw error;
    }
  }, [hasQueue]);
  // By itself, so that a question never waits for it.
  const asking = useRef(0);
  useEffect(() => {
    if (!owner || toDo === null) return;
    const turn = ++asking.current;
    get<ScreenShown>(address(toDo)).then(
      (found) => turn === asking.current && setBeside(found),
      () => turn === asking.current && setBeside("lost"),
    );
  }, [owner, toDo, news, mended]);

  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      void act(() => load());
      return;
    }
    // Again when something else on the page asked for a change, or made one. Often that was this
    // view itself, so it is silent: the message about what was just done has to stay.
    void load().catch((error: unknown) => act(() => Promise.reject(error)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, news]);

  const meant = useMeant(proposals.map(({ id }) => id).join(" "));
  const cards = useRef(new Map<string, HTMLElement>()); // by a proposal's id
  const keep = (id: string) => (element: HTMLElement | null) => {
    if (element) cards.current.set(id, element);
    else cards.current.delete(id);
  };
  /** Close what was decided, going by what is stored now, so nothing closes that was not saved. */
  const close = (next: Proposal[]) => {
    const waiting = new Set(next.map((proposal) => proposal.id));
    const gone = proposals.filter((proposal) => !waiting.has(proposal.id));
    return collapse(gone.map((proposal) => cards.current.get(proposal.id)).filter((element) => element !== undefined));
  };

  /** Do something, then show the stored state again, whether or not it worked. */
  const change = (work: () => Promise<string>, before: typeof close = close) =>
    act(async () => {
      latest.current += 1; // a read that began before this doesn't know of it
      try {
        return await work();
      } finally {
        await load(before);
        onChanged();
      }
    });

  // What the model has read so far, while it is at work.
  const [work, setWork] = useState<{ asked: number; of: number } | null>(null);
  const [stopping, setStopping] = useState(false);
  const stop = useRef(false);
  /** First what is known without a model, then the model, a few groups at a time. Each round is saved
   * and shown as it comes, so stopping keeps what there is. */
  async function suggest(): Promise<string> {
    const { message } = await post<{ message: string }>("/api/queue/refresh");
    if (queue.choices.length === 0) return `${message}.`;
    stop.current = false;
    setStopping(false);
    setWork({ asked: 0, of: 0 });
    const came = await guessing(
      () => stop.current,
      async (asked, of, last) => {
        setWork({ asked, of });
        if (!last) await load();
      },
    );
    const { suggested, unsure, failures, early, why } = came;
    if (came.asked === 0) return `${message}. The model had no ${pack.wording.group} to look at.`;
    const none = unsure === 0 ? "" : ` It had no answer for ${plural(unsure, pack.wording.group)}.`;
    const stopped = early ? "It stopped early" : "One round had no answer";
    const failed = failures === 0 ? "" : ` ${stopped}: ${why}.`;
    return `${message}. The model suggested ${suggested} more.${none}${failed} Check each one: it guesses.`;
  }

  // The last thing was settled while the page was open. It plays once, and not again after a reload.
  const count = counted(needs);
  const before = useRef<number | null>(null);
  const [closed, setClosed] = useState(false);
  useEffect(() => {
    if (count === null) return;
    if (before.current !== null) setClosed(before.current > 0 && count === 0);
    before.current = count;
  }, [count]);
  const answered = (left: Queue) => {
    latest.current += 1; // a read that began before this still has them
    setQueue(left);
  };
  const shown = beside === "lost" ? null : beside;
  const reminders = shown?.view?.blocks.find((block) => block.type === "suggestions");
  // What stands lowest waits for what stands above it, or it would be pushed down the page.
  const settled = (ever || note !== null) && (!owner || toDo === null || beside !== null);
  const unknown = queue.items.some((item) => item.suggested === null);

  return (
    <>
      {owner && (
        <section {...lands()} className={closed ? "band closed" : "band"}>
          {needs === null && <Loading what="Looking for what needs you." />}
          <Needed needs={needs} plain />
          {pack.no_model !== null && pack.queue && <NoModel why={pack.no_model} fix={pack.model_fix} />}
          {pack.queue && read && queue.items.length > 0 && queue.choices.length === 0 && (
            <p className="quiet">There is nothing to choose from yet. Add some and approve them.</p>
          )}
          {pack.queue && ever && (
            <Questions
              pack={pack}
              queue={queue}
              off={off}
              setOff={setOff}
              pulled={pulled}
              locked={busy}
              lost={!read}
              onAnswered={answered}
              onChanged={onChanged}
            />
          )}
        </section>
      )}
      {owner && toDo !== null && shown && (
        <Checks name={toDo} pack={pack} shown={shown} asked={asked} onReview={() => window.scrollTo(0, 0)} onSteps={onSteps} />
      )}
      {owner && (beside === "lost" || shown?.error) && (
        <section {...lands()} className="band">
          <CantTell>
            <p>What else is worth a look could not be read. {shown?.error}</p>
          </CantTell>
        </section>
      )}
      {!settled && (
        <div className="unsettled">
          <Loading what="Looking for what else is here." />
        </div>
      )}
      {settled && pack.queue && owner && read && (
        <Signature
          pack={pack}
          queue={queue}
          pulled={pulled}
          onPull={(name) => setPulled(new Set(pulled).add(name))}
          mended={mended}
          onSigned={(ids) => answered(without(queue, ids))}
          onChanged={onChanged}
        />
      )}
      {settled && <section {...lands()} className="band">
        <Heading>Waiting for approval</Heading>
        {!owner && <p>You are a viewer. Only an owner can approve or change household data. Your own notes are yours to decide.</p>}
        {proposals.length === 0 && read && <Empty title="Nothing is waiting." />}
        {!read && !busy && <CantTell><p>What is waiting could not be read, so there may be something.</p></CantTell>}
        {proposals.map((proposal, at) => (
          <article key={proposal.id} ref={keep(proposal.id)} {...lands(proposal.id)} className="card">
            <h3>{sentence(proposal.kind)}</h3>
            <dl>
              {/* First exactly what would be written, then what the pack says about it. One with
                  lists inside is folded below what the pack says. */}
              {[...(folded(proposal) ? [] : stored(proposal.payload)), ...proposal.summary].map(
                ([name, value], index) => (
                  <div key={index}>
                    <dt>{name}</dt>
                    <dd>{value}</dd>
                  </div>
                ),
              )}
              <div>
                <dt>Rows it changes</dt>
                <dd>{proposal.affected_rows ?? "not stated"}</dd>
              </div>
              <div>
                <dt>Why</dt>
                <dd>
                  {proposal.reason}
                  {proposal.by_model && <strong> (written by a model)</strong>}
                </dd>
              </div>
              <div>
                <dt>Asked by</dt>
                <dd>
                  {proposal.proposed_by}, {from(proposal.source)}
                </dd>
              </div>
              <div>
                <dt>Expires</dt>
                <dd>{when(proposal.expires_at)}</dd>
              </div>
            </dl>
            {folded(proposal) && (
              <details>
                <summary>Exactly what is stored</summary>
                <pre>{asText(proposal.payload)}</pre>
              </details>
            )}
            <div className="row">
              {(owner || proposal.personal) && (["approve", "reject"] as const).map((action) => (
                <Button
                  key={action}
                  className={action === "approve" && at === 0 ? "main" : undefined}
                  aria-label={`${action === "approve" ? "Approve" : "Reject"}: ${named(proposal, at, proposals.length)}`}
                  busy={busy}
                  onClick={() =>
                    meant() && change(async () => {
                      const outcome = await post<Outcome>(`/api/proposals/${proposal.id}/${action}`);
                      if (outcome.status !== "already") onDecided(proposal.id, action === "approve");
                      return action === "approve" || outcome.status === "already" ? done(outcome) : "Rejected. Nothing was changed.";
                    })
                  }
                >
                  {action === "approve" ? "Approve" : "Reject"}
                </Button>
              ))}
              <Button
                aria-label={`Show the steps: ${named(proposal, at, proposals.length)}`}
                onClick={() => onSteps({ id: proposal.id, change: sentence(proposal.kind) })}
              >
                Show the steps
              </Button>
            </div>
          </article>
        ))}
        {owner && pack.no_app === null && (
          <Button className="link" onClick={onTeach}>
            Propose a change yourself
          </Button>
        )}
      </section>}
      {pack.queue && !owner && (
        <section {...lands()} className="band">
          <p>Only an owner can answer for {pack.wording.item}s.</p>
          {onItems && (
            <>
              <p>You can see them in {onItems.title}.</p>
              <Button onClick={onItems.open}>Open {onItems.title}</Button>
            </>
          )}
        </section>
      )}
      {pack.queue && owner && (unknown || work !== null) && (
        <section {...lands()} className="band">
          <Heading about="queue">Look for suggestions</Heading>
          <p>
            Your rules and earlier choices are looked at first
            {pack.no_model === null ? `, and then the model on this computer reads each ${pack.wording.group} that is left. It only guesses.` : "."}
          </p>
          <Button
            busy={busy}
            // The full bar stays while the list is read again.
            onClick={() => void change(suggest, stay).then(() => setWork(null))}
          >
            Look for suggestions
          </Button>
          {work !== null && (
            <ModelProgress
              step={`Read the ${pack.wording.group}s`}
              doing={`Reading the first ${pack.wording.group}s.`}
              asked={work.asked}
              of={work.of}
              thing={pack.wording.group}
              stopping={stopping ? "Stopping after this round. What it has found is kept." : null}
            >
              <Button
                onClick={() => {
                  stop.current = true;
                  setStopping(true);
                }}
              >
                Stop
              </Button>
            </ModelProgress>
          )}
        </section>
      )}
      {owner && reminders && (
        <Reminders block={reminders} hidden={hidden} onHide={onHide} onOpen={onOpen} newFiles={newFiles} />
      )}
      <Ending limits={owner && reminders ? shown?.view?.limits : []} about={owner && reminders ? ["proposal", "today"] : ["proposal"]} />
      {/* Last, so that it moves nothing when it comes or goes. It stands at the window's bottom. */}
      <Message note={note} low />
    </>
  );
}
