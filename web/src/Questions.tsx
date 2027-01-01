// One question at a time: what is this group? Each answer is saved on the press, with Undo, and the
// next question has the keyboard. There is no button for more than one guess, on purpose.

import { useEffect, useId, useRef, useState } from "react";
import { Failed, post, type NextTime, type Outcome, type Pack, type Queue } from "./api";
import { useAsk, useTell } from "./AtOnce";
import { chosen, suggestion, type Choice } from "./groups";
import { CantTell, Failure, Mark, Message } from "./messages";
import { Button, choices, List, Tick } from "./parts";
import { questions, returned, without, type Question } from "./asked";
import { plural, sentence, useAction, useMeant } from "./shared";

const AFTER = 4; // groups listed after this one, until asked for the rest

/** What could go with an answer that is saved already. */
type Offer = { group: string; choice: string; change: string; ids: ReadonlySet<string>; sent: Choice[]; next: NextTime };

export function Questions({
  pack,
  queue,
  off,
  setOff,
  pulled,
  locked,
  lost,
  onAnswered,
  onChanged,
}: {
  pack: Pack;
  queue: Queue;
  off: ReadonlySet<string>; // rows that were unticked
  setOff: (off: ReadonlySet<string>) => void;
  pulled: ReadonlySet<string>; // known groups to ask about too
  locked: boolean; // something else on the page is saving
  lost: boolean; // what is stored could not be read again, so this may be out of date
  onAnswered: (left: Queue) => void; // shown until what is stored has been read again
  onChanged: () => void;
}) {
  const { item, group: kind, choice: thing } = pack.wording;
  const [front, setFront] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  // `again` gets the question as it is then: its rows may have changed, and that may be why it failed.
  const [failed, setFailed] = useState<{ group: string; why: string; again: (now: Question) => void } | null>(null);
  const [offer, setOffer] = useState<Offer | null>(null);
  const { busy: saving, note, act } = useAction();
  const ask = useAsk();
  const tell = useTell();
  // A save whose reply never came. All of this starts again once the records were read again, so until
  // then nothing here can be pressed a second time.
  const [doubt, setDoubt] = useState(false);
  const wait = (doubt || lost) && ""; // the page says why
  const busy = saving || locked;
  const all = questions(queue, off, front, pulled);
  const now = all[0];
  const said = useId();
  const meant = useMeant(`${now?.group.name} ${now?.suggested}`);

  // The keyboard goes to the next answer once there is one, or to the end of the line.
  const first = useRef<HTMLButtonElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const [turn, setTurn] = useState(0); // times that the page moved it
  const last = useRef<ReadonlySet<string>>(new Set()); // what was answered last
  useEffect(() => {
    if (turn > 0) (first.current ?? end.current)?.focus();
  }, [turn]);
  const newest = [...pulled].at(-1);
  useEffect(() => {
    if (newest === undefined) return;
    setFront(newest);
    setTurn((n) => n + 1);
  }, [newest]);
  useEffect(() => {
    const back = returned(queue, last.current);
    if (back === null) return;
    // It was undone: it asks again, before the others.
    last.current = new Set();
    setOffer(null);
    setFront(back);
    setTurn((n) => n + 1);
  }, [queue]);

  const done = (question: Question) => {
    const ids = new Set(question.items.map(({ id }) => id));
    last.current = ids;
    // What was unticked is asked about next, and so it is ticked again.
    const rest = new Set(question.group.items.map(({ id }) => id));
    if (question.items.length < rest.size) setOff(new Set([...off].filter((id) => !rest.has(id))));
    setFront(question.items.length < rest.size ? question.group.name : null);
    setFailed(null);
    onAnswered(without(queue, ids));
    setTurn((n) => n + 1);
    return ids;
  };
  /** Saves it. If that fails, the question stays, and says so. */
  const save = (question: Question, work: () => Promise<void>, again: (now: Question) => void) =>
    void act(async () => {
      try {
        await work();
      } catch (error) {
        if (error instanceof Failed && error.unsure) return setDoubt(true);
        const why = error instanceof Error ? error.message : String(error);
        setFailed({ group: question.group.name, why, again });
      } finally {
        onChanged();
      }
    });
  const answer = (question: Question, choice: string) =>
    save(question, async () => {
      const { items, suggested, group } = question;
      const sent = chosen(items, choice);
      const { change } = await post<Outcome>("/api/queue/decide", { items: sent }); // a refusal throws
      const ids = done(question);
      setOffer(null);
      const text = `${plural(items.length, item)} at ${group.name} ${items.length === 1 ? "is" : "are"} in ${choice}.`;
      tell(text, change && queue.undo ? { form: queue.undo, values: { change }, mendable: queue.mendable } : null);
      if (choice === suggested || !change) return;
      // A choice made by hand has something to add for next time. The next question doesn't wait for it.
      void post<{ next: NextTime | null }>("/api/queue/next", { items: sent })
        .then(({ next }) => next && setOffer({ group: group.name, choice, change, ids, sent, next }))
        .catch(() => undefined); // it is only an offer
    }, (now) => answer(now, choice));
  const aside = (question: Question) =>
    save(question, async () => {
      if (!queue.aside) return;
      const rows = question.items.map(({ id }) => id).join("\n");
      await ask(queue.aside.form, { ...queue.aside.values, rows }, true);
      done(question);
      setOffer(null);
    }, aside);
  const always = (one: Offer) =>
    void act(async () => {
      const { change: also } = await post<Outcome>("/api/queue/add-next", { items: one.sent, values: one.next.values });
      setOffer(null);
      first.current?.focus(); // its button is gone
      const text = `The next one like ${one.group} is suggested as ${one.choice}.`;
      tell(text, also && queue.undo ? { form: queue.undo, values: { change: one.change, also }, mendable: queue.mendable } : null);
      onChanged();
    });

  const tick = (id: string, on: boolean) => {
    const next = new Set(off);
    if (on) next.delete(id);
    else next.add(id);
    setOff(next);
  };
  const offered = offer && (
    <div className="offer">
      <strong>Always file {offer.group} there?</strong>
      <dl>
        {offer.next.lines.map(([line, value], index) => (
          <div key={index}>
            <dt>{line}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Button className="small" busy={busy} off={wait} onClick={() => always(offer)}>
        Always file it there
      </Button>
    </div>
  );
  // It was settled somewhere else meanwhile, so there is no question any more to say it at.
  const gone = !doubt && !lost && failed && !all.some((one) => one.group.name === failed.group) && (
    <div role="alert">
      <Failure title={`Your answer for ${failed.group} didn’t save.`} why={`Somebody has settled it since. ${sentence(failed.why)}`} />
    </div>
  );
  if (!now) {
    return (
      <div ref={end} tabIndex={-1}>
        <Message note={note} />
        {gone}
        {offered}
      </div>
    );
  }
  const { group, items, suggested, asks, about, held } = now;
  const whole = items.length === group.items.length;
  const later = all.slice(1);
  return (
    <>
      <Message note={note} />
      {gone}
      <section className={now.counts ? "needs asked" : "asked extra"} aria-labelledby={said} aria-busy={saving}>
        <p className="quiet">
          {now.counts ? `Next, 1 of ${plural(all.filter(({ counts }) => counts).length, kind)}` : "Not in the count"}
        </p>
        <h2 id={said}>
          {suggested === null ? `What is ${group.name}?` : `Is ${group.name} ${suggested}?`}
        </h2>
        <p>{whole ? about : `${items.length} of its ${plural(group.items.length, item)}.`}</p>
        {doubt && (
          <div role="alert">
            <CantTell>
              <p>The connection went while I was saving this. Press “Look again” at the top, and I’ll show what is there.</p>
            </CantTell>
          </div>
        )}
        {!doubt && !lost && failed?.group === group.name && (
          <div role="alert">
            <Failure title="That didn’t save." why={`${group.name} still has no ${thing}. ${sentence(failed.why)}`} onAgain={() => failed.again(now)} />
          </div>
        )}
        <div className="row">
          {suggested !== null && (
            <Button key={group.name} ref={first} className="main" aria-describedby={said} busy={busy} off={wait} onClick={() => meant() && answer(now, suggested)}>
              Yes, {suggested}
            </Button>
          )}
          <List
            key={`${group.name} ${suggested === null}`}
            ref={suggested === null ? first : undefined}
            name={`${suggested === null ? "Choose a" : "Another"} ${thing} for ${group.name}`}
            value=""
            busy={busy || wait !== false || items.length === 0 || queue.choices.length === 0}
            options={[
              { value: "", label: suggested === null ? `Choose a ${thing}` : `Another ${thing}` },
              ...choices(queue.choices, queue.sections),
            ]}
            onChoose={(choice) => choice !== "" && answer(now, choice)}
          />
          {queue.aside && (
            <Button busy={busy} off={wait === false ? held !== "" && held : wait} onClick={() => meant() && aside(now)}>
              {queue.aside.label}
            </Button>
          )}
        </div>
        <p className="quiet">
          {items.length === 0
            ? `Tick a row to answer for it.`
            : asks === "guess"
              ? "The model on this computer guessed this. Nothing is saved until you answer."
              : asks === "before"
                ? "This is what was chosen before for others like it. Nothing is saved until you answer."
              : asks === "unlike"
                ? "The suggestions for these are not the same. Open the rows, and untick what needs another answer."
                : `Redoubt can’t tell. No ${item} like it has a ${thing}.`}
        </p>
        <details>
          <summary>
            {group.items.length === 1 ? `See the ${item}` : `See the ${plural(group.items.length, item)}`}
          </summary>
          {group.items.length > 1 && (
            <p className="quiet">Untick a row that is not this {kind}, or needs another answer. It is asked about next.</p>
          )}
          <ul className="details">
            {group.items.map((one) => {
              const detail = `${one.detail}${asks === "unlike" ? ` · ${suggestion(one)}` : ""}`;
              return (
                <li key={one.id}>
                  {group.items.length > 1 ? (
                    <Tick label={one.label} detail={detail} on={!off.has(one.id)} busy={busy} onTick={(on) => tick(one.id, on)} />
                  ) : (
                    <>
                      <span className="label">{one.label}</span> <span className="quiet">{detail}</span>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        </details>
      </section>
      {offered}
      {later.length > 0 && (
        <section>
          <h3>After that</h3>
          <ul className="lines">
            {later.slice(0, more ? later.length : AFTER).map((one) => (
              <li key={one.group.name}>
                <div>
                  <Button
                    className="link"
                    aria-label={`Answer ${one.group.name} first`}
                    onClick={() => {
                      setFront(one.group.name);
                      setTurn((n) => n + 1);
                    }}
                  >
                    {one.group.name}
                  </Button>
                  <p className="quiet">{one.about}</p>
                </div>
                {one.suggested === null ? (
                  <span className="quiet">{one.asks === "unlike" ? "they differ" : "no idea yet"}</span>
                ) : (
                  <Mark name={`${one.suggested}?`} what="a guess" guess />
                )}
              </li>
            ))}
          </ul>
          {!more && later.length > AFTER && (
            <Button className="small" onClick={() => setMore(true)}>
              Show the other {plural(later.length - AFTER, kind)}
            </Button>
          )}
        </section>
      )}
    </>
  );
}
