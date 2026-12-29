import { useEffect, useRef, useState } from "react";
import { getQuietly, type Needs } from "./api";
import { CantTell } from "./messages";
import { when } from "./dates";
import { Button } from "./parts";

const GIVE_UP = 15_000; // ms

/** What waits for a person: null until it is known, and "lost" when it can't be told. */
export type Waits = Needs | "lost" | null;

/** Asked once for the whole page, so that every place that shows the number shows the same one.
 * `again` changes when it may be another. `who` is null for a person who can't settle anything. */
export function useNeeds(who: string | null, again: string): Waits {
  const [needs, setNeeds] = useState<Waits>(null);
  const newest = useRef(0);
  const seen = useRef(0); // the newest one that was answered
  useEffect(() => {
    setNeeds(null); // it was the last person's
    seen.current = newest.current; // and so is what is still to come
  }, [who]);
  useEffect(() => {
    const mine = ++newest.current;
    if (who === null) return;
    getQuietly("/api/needs", AbortSignal.timeout(GIVE_UP)).then(
      (reply) => {
        const now = reply as Needs;
        // Each one that is newer than what is shown, so that the number moves while answers follow
        // each other quickly.
        if (mine <= seen.current) return;
        seen.current = mine;
        setNeeds(now.count === null ? "lost" : now);
      },
      () => mine === newest.current && setNeeds("lost"),
    );
  }, [who, again]);
  return needs;
}

/** The number, or null when there is none to show. It is never 0 because something failed. */
export const counted = (needs: Waits) => (needs === null || needs === "lost" ? null : needs.count);

/** The same, for a person who can't settle any of it: what it is, and who can. */
export function Theirs({ needs, who }: { needs: Waits; who: string[] }) {
  if (needs === null || needs === "lost" || needs.said.length === 0 || needs.count === 0) return null;
  return (
    <p className="quiet">
      {needs.said.join(" ")} {who.join(" or ")} can settle this.
    </p>
  );
}

const things = (count: number) => (count === 0 ? "Nothing needs you." : count === 1 ? "1 thing needs you." : `${count} things need you.`);

/** The number in a sentence, and what it is made of. */
export function Needed({ needs, onOpen, plain = false }: { needs: Waits; onOpen?: () => void; plain?: boolean }) {
  if (needs === null) return null;
  const count = counted(needs);
  if (needs === "lost" || count === null) {
    return (
      <CantTell>
        <p>What needs you could not be counted, so there may be something.</p>
        {onOpen && <Button onClick={onOpen}>Open To do</Button>}
      </CantTell>
    );
  }
  return (
    <section className={count > 0 && !plain ? "needs" : "needs none"} aria-label="What needs you">
      <h2>{things(count)}</h2>
      {needs.said.length > 0 && <p>{needs.said.join(" ")}</p>}
      {needs.last && (
        <p>
          Settled by {needs.last.by}, {when(needs.last.at)}.
        </p>
      )}
      {onOpen && count > 0 && (
        <Button className="main" onClick={onOpen}>
          Open To do
        </Button>
      )}
    </section>
  );
}
