import { useCallback, useEffect, useRef, useState, type Ref } from "react";
import { get, type FileAdded, type Pack, type Queue } from "./api";
import { without } from "./asked";
import { guessing } from "./guessing";
import { unseen } from "./signing";
import { said, tally, why, type Match } from "./matches";
import { CantTell, Loading, Message } from "./messages";
import { Button } from "./parts";
import { Info, plural, sentence } from "./shared";
import { Confirm } from "./Confirm";
import { useSaving } from "./saving";
import { useSigning } from "./useSigning";

/** One choice, how many match it, and all of them once its number is pressed. */
function Matched({ match, busy, onPull }: { match: Match; busy: boolean; onPull: (group: string) => void }) {
  const [open, setOpen] = useState(false);
  const { choice, groups, count } = match;
  return (
    <>
      <tr>
        <th scope="row">{choice}</th>
        <td className="now">
          <Button className="link" aria-expanded={open} aria-label={`${choice}: ${count}, look at them`} onClick={() => setOpen(!open)}>
            {count}
          </Button>
        </td>
      </tr>
      {open && (
        <tr className="under">
          <td colSpan={2}>
            <ul className="lines">
              {groups.map((group) => {
                const others = unseen(group);
                return (
                  <li key={group.name}>
                    <div>
                      <strong className="label">{group.name}</strong>
                      {group.items.map((item) => (
                        <p key={item.id} className="quiet">
                          {item.detail}
                        </p>
                      ))}
                      {others.length > 0 && <p className="quiet">Written a new way: {others.join(", ")}</p>}
                    </div>
                    <Button
                      className="link"
                      busy={busy}
                      aria-label={`Ask me about ${group.name} instead`}
                      onClick={() => onPull(group.name)}
                    >
                      Ask me instead
                    </Button>
                  </li>
                );
              })}
            </ul>
          </td>
        </tr>
      )}
    </>
  );
}

/** The end of adding a file: what is done, and what needs the person. The matches with earlier
 * choices take one signature. A guess is never among them. */
export function Added({
  pack,
  added,
  known,
  mended,
  changes,
  heading,
  onChanged,
  onReview,
  onAnother,
  onOut,
}: {
  pack: Pack;
  added: FileAdded;
  known: boolean; // whether the page knows who is here. After a first file it takes a moment
  mended: number; // times everything was read again after trouble
  changes: number; // times something may have changed what is stored
  heading: Ref<HTMLHeadingElement>;
  onChanged: () => void;
  onReview: () => void;
  onAnother: () => void;
  onOut: (rows: string) => void; // they are out again: "all 214 are"
}) {
  const { item, group: kind, choice: thing } = pack.wording;
  const rows = added.rows.length;
  const all = rows === 1 ? "it" : `all ${rows.toLocaleString("en-US")}`;
  const wrong = useRef<HTMLDivElement>(null); // where the way back out is asked for
  const out = useSaving(
    added.undo,
    wrong,
    () => undefined, // To do counts it by itself
    () => {
      onChanged();
      onOut(rows === 1 ? "it is" : `${all} are`);
    },
    () => undefined,
    onChanged,
    { kept: "Nothing was taken out.", saved: "" },
  );
  const [queue, setQueue] = useState<Queue | null>(null);
  const [lost, setLost] = useState(false);
  const [pulled, setPulled] = useState<ReadonlySet<string>>(new Set());
  const [last, setLast] = useState<{ id: string; changes: number } | null>(null); // signed here
  const [work, setWork] = useState<{ asked: number; of: number } | null>(null); // the model is looking
  const [failed, setFailed] = useState("");
  const looked = useRef(false); // the model was asked once, or there was nothing to ask it
  const gone = useRef(false);
  const matched = useRef<HTMLHeadingElement>(null);
  const reads = useRef(0); // the newest one. An older one that comes in later is not shown

  const load = useCallback(async () => {
    if (!pack.queue || !known) return null;
    const turn = ++reads.current;
    try {
      const now = await get<Queue>("/api/queue");
      if (turn !== reads.current) return null;
      setQueue(now);
      setLost(false);
      return now;
    } catch {
      if (turn === reads.current) setLost(true);
      return null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pack.queue !== null, known]);

  const model = pack.no_model === null;
  useEffect(() => {
    void load().then(async (now) => {
      if (!now || looked.current) return;
      looked.current = true;
      // With nothing to choose from yet, the first list comes first.
      if (!model || now.choices.length === 0 || tally(now, added.rows, new Set()).none === 0) return;
      setWork({ asked: 0, of: 0 });
      try {
        const came = await guessing(
          () => gone.current,
          async (asked, of) => {
            setWork({ asked, of });
            await load();
          },
        );
        if (came.failures > 0) setFailed(came.why);
      } catch (error) {
        setFailed(error instanceof Error ? error.message : String(error));
      } finally {
        setWork(null);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, changes, mended]);
  // It stops after the round it is in when this is left. To do has a button to go on.
  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
    };
  }, []);

  const { busy, note, doubt, sign, takeBack } = useSigning({
    item,
    mended,
    onSigned: (ids, one) => {
      setQueue((now) => now && without(now, ids));
      setLast(one);
    },
    onChanged,
    onLand: () => matched.current?.focus(),
  });
  const found = queue && tally(queue, added.rows, pulled);
  const choosing = queue !== null && queue.choices.length > 0;
  const some = found && (found.match > 0 || last !== null || note !== null);
  return (
    <>
      <div className="asks">
        <h2 ref={heading} tabIndex={-1}>
          {added.title}
        </h2>
        <p>
          {found && choosing && `${said(found)} `}
          {added.said}
        </p>
      </div>
      {out.asked && (
        <Confirm
          title={`Take ${all} out again?`}
          proposal={out.asked}
          action={`Take ${all} out`}
          busy={out.busy}
          onDecide={out.decide}
        />
      )}
      {pack.queue && !lost && !queue && added.rows.length > 0 && <Loading what="Looking for what they match." />}
      {lost && (
        <CantTell>
          <p>What they match could not be read. They are in all the same, and To do has what is open.</p>
        </CantTell>
      )}
      {found && choosing && !out.asked && (some || found.need > 0) && (
        <div className="went-in">
          {some && (
            <section className="matched beside">
              <div className="heading">
                <h3 ref={matched} tabIndex={-1}>
                  {found.match > 0 ? `${found.match} ${found.match === 1 ? "matches" : "match"} your earlier choices` : "Your signature"}
                </h3>
                <Info about="signature" />
              </div>
              <Message note={note} />
              {found.match > 0 && (
                <>
                  <table aria-label={`Matches by ${thing}`}>
                    <thead>
                      <tr>
                        <th scope="col">{sentence(thing)}</th>
                        <th scope="col" className="now">
                          {sentence(item)}s
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {found.matches.map((match) => (
                        <Matched
                          key={match.choice}
                          match={match}
                          busy={busy}
                          onPull={(name) => setPulled(new Set(pulled).add(name))}
                        />
                      ))}
                    </tbody>
                    <tfoot>
                      <tr>
                        <th scope="row">Together</th>
                        <td className="now">{found.match}</td>
                      </tr>
                    </tfoot>
                  </table>
                  {doubt ? (
                    <p>I don’t know if your signature was saved. I’ll check the record before you can sign again.</p>
                  ) : (
                    <Button className="main" busy={busy} onClick={() => void sign(found.groups)}>
                      Sign for {plural(found.match, item)}
                    </Button>
                  )}
                  <p className="quiet">Open any number to look first.</p>
                </>
              )}
              {last !== null && (
                <Button
                  className="link"
                  busy={busy}
                  onClick={() => void takeBack(last).then(() => setLast(null))}
                >
                  Take the signature back
                </Button>
              )}
            </section>
          )}
          {found.need > 0 && (
            <section className="needs">
              <h3>
                {found.need} {found.need === 1 ? "needs" : "need"} you
              </h3>
              <p>
                {why(found)} Each guess is confirmed alone.
                {!model && " There is no model to ask on this computer, so there are no new guesses."}
              </p>
              {work && (
                <p className="quiet" role="status">
                  {work.asked === 0
                    ? "The model on this computer is looking at them."
                    : `The model on this computer has looked at ${work.asked} of ${plural(work.of, kind)}.`}
                </p>
              )}
              {failed && <p className="quiet">The model had no answer: {failed}.</p>}
              <Button onClick={onReview}>{found.need === 1 ? "Go to it" : `Go through the ${found.need}`}</Button>
            </section>
          )}
        </div>
      )}
      {added.lines.length > 0 && (
        <details>
          <summary>What else it did</summary>
          <ul>
            {added.lines.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        </details>
      )}
      {!out.asked && (
        <div className="row">
          <Button onClick={onAnother}>Add another file</Button>
        </div>
      )}
      <div ref={wrong} tabIndex={-1}>
        <Message note={out.note && { ...out.note, text: sentence(out.note.text) }} />
        {added.undo !== "" && rows > 0 && !out.asked && (
          <p>
            Added the wrong file?{" "}
            <Button className="link" busy={out.busy} onClick={() => out.save({ file: added.id })}>
              Take {all} out again
            </Button>
          </p>
        )}
      </div>
    </>
  );
}
