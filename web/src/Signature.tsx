import { useEffect, useRef, useState } from "react";
import { get, type LastSigned, type Pack, type Queue } from "./api";
import { agreed } from "./groups";
import { CantTell, Mark, Message } from "./messages";
import { Button } from "./parts";
import { Info, plural, when } from "./shared";
import { toSign, unseen } from "./signing";
import { useSigning } from "./useSigning";

/** One signature for what matches an earlier choice, and the way to take the newest one back. A guess
 * can't be in it: the page leaves it out, and the server refuses it. */
export function Signature({
  pack,
  queue,
  pulled,
  onPull,
  mended,
  onSigned,
  onChanged,
}: {
  pack: Pack;
  queue: Queue;
  pulled: ReadonlySet<string>;
  onPull: (name: string) => void; // it is asked about instead
  mended: number; // times everything was read again after trouble
  onSigned: (ids: ReadonlySet<string>) => void;
  onChanged: () => void;
}) {
  const { item } = pack.wording;
  const heading = useRef<HTMLHeadingElement>(null);
  const [last, setLast] = useState<LastSigned | null | "lost">(null); // what could be taken back
  const reread = () =>
    get<{ last: LastSigned | null }>("/api/queue/signed").then(
      ({ last: newest }) => setLast(newest),
      () => setLast("lost"),
    );
  useEffect(() => {
    void reread();
  }, [queue, mended]);

  const groups = toSign(queue, pulled);
  const { busy, note, doubt, sign, takeBack } = useSigning({
    item,
    mended,
    onSigned,
    onChanged,
    onLand: () => heading.current?.focus(),
  });

  if (groups.length === 0 && last === null && note === null) return null;
  return (
    <section className="band signing">
      <div className="heading">
        <h2 ref={heading} tabIndex={-1}>
          {groups.length === 0 ? "Your last signature" : `${groups.length} ${groups.length === 1 ? "matches" : "match"} what you chose before`}
        </h2>
        <Info about="signature" />
      </div>
      <Message note={note} />
      {groups.length > 0 && (
        <>
          {/* All of them. Nothing that would be signed is ever folded away. */}
          <ul className="lines">
            {groups.map((group) => {
              const others = unseen(group);
              const about = queue.first.find((one) => one.group === group.name)?.about;
              return (
                <li key={group.name}>
                  <div>
                    <strong className="label">{group.name}</strong>
                    <p className="quiet">{about}</p>
                    {others.length > 0 && <p className="quiet">Written a new way: {others.join(", ")}</p>}
                  </div>
                  <Mark name={agreed(group.items) ?? ""} what="as before, to sign" guess={false} />
                  <Button className="link" busy={busy} aria-label={`Ask me about ${group.name} instead`} onClick={() => onPull(group.name)}>
                    Ask me instead
                  </Button>
                </li>
              );
            })}
          </ul>
          {doubt ? (
            <p>I don’t know if your signature was saved. I’ll check the record before you can sign again.</p>
          ) : (
            <Button busy={busy} onClick={() => void sign(groups)}>
              Sign for {groups.length === 1 ? "this one" : `these ${groups.length}`}
            </Button>
          )}
          <p className="quiet">
            Only what matches your own earlier choice or a rule can be signed together. A guess is always confirmed alone.
          </p>
        </>
      )}
      {last === "lost" && <CantTell><p>The last signature could not be read.</p></CantTell>}
      {last !== null && last !== "lost" && (
        <p>
          Last signed on {when(last.at)} by {last.by}: {plural(last.changes, "change")}.{" "}
          <Button className="link" busy={busy} off={doubt && "The record is checked first."} onClick={() => void takeBack(last)}>
            Take it back
          </Button>
        </p>
      )}
    </section>
  );
}
